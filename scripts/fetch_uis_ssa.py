"""
Fetch UNESCO UIS SDG 4 / education indicators directly from the UIS Public API
(no key required) for all Sub-Saharan African countries (or focus countries),
preserving 10+ years of historical data (2015-present) and supporting incremental
updates.

Usage:
    python scripts/fetch_uis_ssa.py --ssa --start 2015       # full SSA 2015-present -> data/uis/
    python scripts/fetch_uis_ssa.py --ssa --incremental      # cheap incremental update
    python scripts/fetch_uis_ssa.py --countries KEN,RWA      # specific ISO3 list

Outputs (in --outdir, default data/uis/):
    uis_timeseries.csv   Long-format historical series (ISO3, indicatorId, year, value, ...)
    uis_latest.csv       Latest non-null observation per country x indicator
    uis_latest.json      JSON version of uis_latest for dashboard/map ingestion
    uis_meta.json        Provenance + UIS API version tag for incremental no-op checks
"""
import argparse
import json
import time
from pathlib import Path

import pandas as pd
import requests

BASE_URL = "https://api.uis.unesco.org/api/public"
VERSION_URL = f"{BASE_URL}/versions/default"
DATA_URL = f"{BASE_URL}/data/indicators"

INDICATORS = {
    "PTRHC.1": "pupil_teacher_ratio_primary",
    "TRTP.1": "trained_teachers_primary_pct",
    "SCHBSP.1.WELEC": "school_electricity_primary_pct",
    "SCHBSP.1.WINTERN": "school_internet_primary_pct",
    "SCHBSP.1.WCOMPUT": "school_computers_primary_pct",
    "XGOVEXP.IMF": "edu_exp_pct_gov_budget",
    "XGDP.FSGOV": "edu_exp_pct_gdp",
    "XSPENDP.FDPUB.FNCUR": "current_exp_pct_public_edu",
    "XSPENDP.FDPUB.FNS": "staff_comp_pct_public_edu",
    "READ.PRIMARY": "reading_proficiency_primary_pct",
    "ROFST.1.CP": "out_of_school_rate_primary_pct",
    "CR.1": "completion_rate_primary_pct",
    "CR.1.RUR": "completion_rate_primary_rural_pct",
    "CR.1.URB": "completion_rate_primary_urban_pct",
    "CR.2": "completion_rate_lower_sec_pct",
    "CR.3": "completion_rate_upper_sec_pct",
    "CR.MOD.1": "completion_rate_primary_modelled_pct",
    "CR.MOD.2": "completion_rate_lower_sec_modelled_pct",
    "CR.MOD.3": "completion_rate_upper_sec_modelled_pct",
}

FOCUS_COUNTRIES = ["KEN", "RWA", "TZA", "GHA", "NGA", "ZMB", "MUS"]
TIMEOUT = 45
MAX_RETRIES = 3


def get_json(url: str, params=None):
    """GET JSON with exponential backoff."""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            r = requests.get(url, params=params, timeout=TIMEOUT)
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as exc:
            if attempt == MAX_RETRIES:
                raise
            wait = 2 ** attempt
            print(f"  retry {attempt}/{MAX_RETRIES} after {exc} (sleep {wait}s)")
            time.sleep(wait)


def load_ssa_iso3() -> list[str]:
    """Load SSA ISO3 country codes from data/maps/africa_ssa.geojson (fallback: focus list)."""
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
    return FOCUS_COUNTRIES


def fetch_indicator_batch(indicator: str, countries: list[str], start_year: int) -> list[dict]:
    """Fetch one indicator for a batch of countries (chunked to avoid URL/data limits)."""
    rows = []
    chunk_size = 16
    for i in range(0, len(countries), chunk_size):
        chunk = countries[i:i + chunk_size]
        params = [("indicator", indicator), ("start", str(start_year))]
        params.extend(("geoUnit", c) for c in chunk)
        payload = get_json(DATA_URL, params=params)
        recs = payload.get("records", []) if isinstance(payload, dict) else []
        for rec in recs:
            val = rec.get("value")
            if val is None:
                continue
            rows.append({
                "ISO3": rec.get("geoUnit"),
                "indicatorId": rec.get("indicatorId", indicator),
                "measure": INDICATORS.get(indicator, indicator),
                "year": rec.get("year"),
                "value": val,
                "magnitude": rec.get("magnitude"),
                "qualifier": rec.get("qualifier"),
            })
        time.sleep(0.15)
    return rows


def main():
    ap = argparse.ArgumentParser(description="Fetch UNESCO UIS indicators for SSA.")
    ap.add_argument("--countries", default=",".join(FOCUS_COUNTRIES),
                    help="Comma-separated ISO3 codes (ignored if --ssa is set).")
    ap.add_argument("--ssa", action="store_true",
                    help="Fetch all SSA countries from data/maps/africa_ssa.geojson.")
    ap.add_argument("--start", type=int, default=2015,
                    help="Start year (default: 2015 for 10+ years of history).")
    ap.add_argument("--incremental", action="store_true",
                    help="Skip if UIS version unchanged, or fetch only recent years and merge.")
    ap.add_argument("--force", action="store_true",
                    help="Force fetch even if UIS API version matches uis_meta.json.")
    ap.add_argument("--outdir", default="data/uis",
                    help="Output directory (default: data/uis).")
    args = ap.parse_args()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    ts_path = outdir / "uis_timeseries.csv"
    meta_path = outdir / "uis_meta.json"

    version_info = get_json(VERSION_URL)
    uis_version = version_info.get("version") if isinstance(version_info, dict) else str(version_info)

    existing_df = pd.DataFrame()
    start_year = args.start
    if args.incremental and ts_path.exists():
        existing_df = pd.read_csv(ts_path)
        if not args.force and meta_path.exists():
            prev_meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if prev_meta.get("uis_version") == uis_version:
                print(f"UIS version unchanged ({uis_version}); incremental fetch skipped.")
                return
        if not existing_df.empty and "year" in existing_df.columns:
            max_yr = int(existing_df["year"].max())
            start_year = max(args.start, max_yr - 1)
            print(f"Incremental mode: UIS version {uis_version}; fetching from {start_year}...")

    countries = load_ssa_iso3() if args.ssa else [
        c.strip().upper() for c in args.countries.split(",") if c.strip()
    ]
    print(f"Fetching {len(INDICATORS)} UIS indicators for {len(countries)} countries (start={start_year})...")

    all_rows = []
    for ind in INDICATORS:
        rows = fetch_indicator_batch(ind, countries, start_year)
        print(f"  {ind:18s}: {len(rows)} observations")
        all_rows.extend(rows)

    new_df = pd.DataFrame(all_rows)
    if not existing_df.empty and not new_df.empty:
        df = pd.concat([existing_df, new_df], ignore_index=True)
    elif not new_df.empty:
        df = new_df
    else:
        df = existing_df

    if df.empty:
        raise SystemExit("No UIS observations returned.")

    df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["ISO3", "indicatorId", "year", "value"])
    df = df.drop_duplicates(subset=["ISO3", "indicatorId", "year"], keep="last")
    df = df.sort_values(["ISO3", "indicatorId", "year"]).reset_index(drop=True)

    df.to_csv(ts_path, index=False)

    latest = (
        df.sort_values(["ISO3", "indicatorId", "year"])
        .groupby(["ISO3", "indicatorId"], as_index=False)
        .last()
    )
    latest.to_csv(outdir / "uis_latest.csv", index=False)
    latest.to_json(outdir / "uis_latest.json", orient="records", indent=2)

    meta = {
        "source": "UNESCO UIS Public API",
        "endpoint": DATA_URL,
        "uis_version": uis_version,
        "retrieved_utc": pd.Timestamp.now("UTC").isoformat(),
        "countries_requested": len(countries),
        "countries_with_data": int(df["ISO3"].nunique()),
        "year_min": int(df["year"].min()),
        "year_max": int(df["year"].max()),
        "total_rows": len(df),
        "indicators": INDICATORS,
    }
    meta_path.write_text(json.dumps(meta, indent=2))
    print(f"Done: {len(df)} long rows, {len(latest)} latest rows across {df['ISO3'].nunique()} countries -> {outdir}/")


if __name__ == "__main__":
    main()
