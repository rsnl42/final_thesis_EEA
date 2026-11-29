"""
Fetch MICS Foundational Learning Skills (FLS) and Learning Gradient (Urban/Rural)
data from the UNICEF Data Warehouse SDMX API.

Usage:
  1) python scripts/fetch_unicef_fls.py --list-flows edu
  2) python scripts/fetch_unicef_fls.py --flow EDUCATION_FLS --show-codes
  3) python scripts/fetch_unicef_fls.py --flow EDUCATION_FLS --ssa
  4) python scripts/fetch_unicef_fls.py --flow EDUCATION_LG --ssa --indicators ED_LG_READ_GRD_WTD,ED_LG_NUM_GRD_WTD

Docs: https://data.unicef.org/sdmx-api-documentation/
"""
import argparse
import io
import json
from pathlib import Path

import pandas as pd
import requests

BASE = "https://sdmx.data.unicef.org/ws/public/sdmxapi/rest"
AGENCY = "UNICEF"
TIMEOUT = 120

DEFAULT_COUNTRIES = ["GHA", "KEN", "MUS", "NGA", "RWA", "TZA", "ZMB"]


def load_ssa_iso3() -> list[str]:
    """Load SSA ISO3 codes from data/maps/africa_ssa.geojson (fallback: 7 focus countries)."""
    geojson_path = Path("data/maps/africa_ssa.geojson")
    if geojson_path.exists():
        gj = json.loads(geojson_path.read_text(encoding="utf-8"))
        codes = sorted({
            feat["properties"]["iso3"]
            for feat in gj.get("features", [])
            if feat.get("properties", {}).get("iso3")
        })
        if codes:
            return codes
    return DEFAULT_COUNTRIES


def list_flows(keyword: str | None = None):
    """Print dataflow IDs and names, optionally filtered by keyword."""
    r = requests.get(
        f"{BASE}/dataflow/all/all/latest/",
        params={"format": "sdmx-json", "detail": "full", "references": "none"},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    payload = r.json()
    flows = payload.get("data", {}).get("dataflows") or payload.get("dataflows") or []
    for f in flows:
        name = (f.get("names") or {}).get("en") or f.get("name") or ""
        line = f"{f.get('id')}  (v{f.get('version')})  {name}"
        if not keyword or keyword.lower() in line.lower():
            print(line)
    if not flows:
        print("No dataflows parsed; inspect the raw JSON structure and adjust.")


def download_flow(flow: str, version: str = "latest") -> pd.DataFrame:
    """Download a whole dataflow as CSV (filter to SSA/indicators locally)."""
    url = f"{BASE}/data/{AGENCY},{flow},{version}/all"
    r = requests.get(url, params={"format": "csv"}, timeout=TIMEOUT)
    r.raise_for_status()
    return pd.read_csv(io.StringIO(r.text), low_memory=False)


def find_col(df: pd.DataFrame, prefix: str) -> str | None:
    """Columns may be 'REF_AREA' or 'REF_AREA:Geographic area' depending on labels."""
    for c in df.columns:
        if c.upper().startswith(prefix):
            return c
    return None


def code_of(series: pd.Series) -> pd.Series:
    """Strip an optional ':Label' suffix from code values."""
    return series.astype(str).str.split(":").str[0].str.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list-flows", nargs="?", const="", metavar="KEYWORD")
    ap.add_argument("--flow")
    ap.add_argument("--version", default="latest")
    ap.add_argument("--show-codes", action="store_true")
    ap.add_argument("--countries", default=",".join(DEFAULT_COUNTRIES))
    ap.add_argument("--ssa", action="store_true",
                    help="Filter to all SSA ISO3 countries from data/maps/africa_ssa.geojson.")
    ap.add_argument("--indicators", default="")
    ap.add_argument("--outdir", default="data/unicef")
    args = ap.parse_args()

    if args.list_flows is not None:
        list_flows(args.list_flows or None)
        return
    if not args.flow:
        raise SystemExit("Provide --list-flows or --flow")

    df = download_flow(args.flow, args.version)
    print(f"Downloaded {len(df)} rows; columns: {list(df.columns)}")

    area_col = find_col(df, "REF_AREA")
    ind_col = find_col(df, "INDICATOR")
    if not area_col or not ind_col:
        raise SystemExit("Could not find REF_AREA / INDICATOR columns; check the column list above.")

    df["_area"] = code_of(df[area_col])
    df["_ind"] = code_of(df[ind_col])

    if args.show_codes:
        print("\nIndicator codes in this dataflow:")
        print(df["_ind"].value_counts().to_string())
        for c in df.columns:
            if any(k in c.upper() for k in ("RESIDENCE", "WEALTH", "SEX", "AGE")):
                print(f"\n{c}: {sorted(df[c].dropna().astype(str).unique())[:15]}")
        return

    countries = load_ssa_iso3() if args.ssa else [
        c.strip().upper() for c in args.countries.split(",") if c.strip()
    ]
    out = df[df["_area"].isin(countries)].copy()
    if args.indicators:
        wanted = [i.strip() for i in args.indicators.split(",") if i.strip()]
        out = out[out["_ind"].isin(wanted)].copy()

    found_countries = sorted(out["_area"].unique().tolist())
    missing = sorted(set(countries) - set(found_countries))
    print(f"Matched {len(found_countries)}/{len(countries)} countries ({len(out)} rows).")
    if missing and not args.ssa:
        print(f"WARNING: no rows for {missing} (MICS FLS has not been fielded everywhere)")

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    suffix = "_ssa" if args.ssa else ""
    path = outdir / f"unicef_{args.flow}{suffix}.csv"
    out.drop(columns=["_area", "_ind"]).to_csv(path, index=False)
    print(f"Wrote {len(out)} rows to {path}")


if __name__ == "__main__":
    main()
