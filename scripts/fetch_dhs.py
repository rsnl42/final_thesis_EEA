"""
Fetch household access indicators (electricity, mobile phone, radio, TV) from the
DHS Program REST API for focus countries or all Sub-Saharan African countries.

Usage:
    python scripts/fetch_dhs.py                      # 7 focus economies -> data/dhs/
    python scripts/fetch_dhs.py --countries KE       # override DHS/ISO2/ISO3 list
    python scripts/fetch_dhs.py --ssa                # all SSA countries in DHS

Notes:
- DHS uses its own 2-letter country codes (e.g. BU=BDI, BT=BWA, NI=NER).
  This script queries /rest/dhs/countries to map DHS_CountryCode <-> ISO3.
- Mauritius (MUS/MU) has not run a DHS survey, so no rows are expected for MU.
- breakdown="background" returns Urban/Rural (Residence) but omits Total, so this
  script fetches both breakdown="national" (Total) and breakdown="background"
  (Residence) and merges them cleanly.
- Docs: https://api.dhsprogram.com  (field list: /rest/dhs/data/fields)
"""
import argparse
import json
import time
from pathlib import Path

import pandas as pd
import requests

BASE_URL = "https://api.dhsprogram.com/rest/dhs/data"
COUNTRIES_URL = "https://api.dhsprogram.com/rest/dhs/countries"

INDICATORS = {
    "HC_ELEC_H_ELC": "electricity",
    "HC_HEFF_H_MPH": "mobile_phone",
    "HC_HEFF_H_RDO": "radio",
    "HC_HEFF_H_TLV": "television",
}

# DHS country codes for the 7 proof-of-concept economies
DEFAULT_COUNTRIES = ["GH", "KE", "MU", "NG", "RW", "TZ", "ZM"]

PER_PAGE = 1000
TIMEOUT = 30
MAX_RETRIES = 3


def get_json(url: str, params: dict) -> dict:
    """GET with simple exponential retry/backoff."""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            r = requests.get(url, params=params, timeout=TIMEOUT)
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as exc:
            if attempt == MAX_RETRIES:
                raise
            wait = 2 ** attempt
            print(f"  retry {attempt}/{MAX_RETRIES} after error: {exc} (sleep {wait}s)")
            time.sleep(wait)


def fetch_country_metadata() -> pd.DataFrame:
    """Fetch DHS country table to map DHS_CountryCode <-> ISO3_CountryCode."""
    payload = get_json(COUNTRIES_URL, {"f": "json"})
    return pd.DataFrame(payload.get("Data", []))


def fetch_breakdown(countries: list[str], breakdown: str) -> pd.DataFrame:
    """Page through DHS /data results for a given breakdown ('national' or 'background')."""
    params = {
        "countryIds": ",".join(countries),
        "indicatorIds": ",".join(INDICATORS),
        "breakdown": breakdown,
        "perPage": PER_PAGE,
        "page": 1,
        "f": "json",
    }
    rows = []
    while True:
        payload = get_json(BASE_URL, params)
        rows.extend(payload.get("Data", []))
        total_pages = payload.get("TotalPages", 1)
        print(f"  [{breakdown}] page {params['page']}/{total_pages} ({len(rows)} rows)")
        if params["page"] >= total_pages:
            break
        params["page"] += 1
        time.sleep(0.25)
    return pd.DataFrame(rows)


def fetch_all(countries: list[str]) -> pd.DataFrame:
    """Fetch national totals and Residence (Urban/Rural) breakdowns."""
    nat = fetch_breakdown(countries, "national")
    bg = fetch_breakdown(countries, "background")
    if not bg.empty and "CharacteristicCategory" in bg.columns:
        bg = bg[bg["CharacteristicCategory"] == "Residence"].copy()
    frames = [df for df in (nat, bg) if not df.empty]
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def tidy(df: pd.DataFrame, country_meta: pd.DataFrame) -> pd.DataFrame:
    """Keep dashboard-relevant columns, attach ISO3, and coerce numeric types."""
    keep = [
        "DHS_CountryCode", "CountryName", "SurveyId", "SurveyYear", "SurveyType",
        "IndicatorId", "Indicator", "CharacteristicCategory",
        "CharacteristicLabel", "Value", "IsPreferred",
    ]
    keep = [c for c in keep if c in df.columns]
    out = df[keep].copy()
    out["Value"] = pd.to_numeric(out["Value"], errors="coerce")
    out["SurveyYear"] = pd.to_numeric(out["SurveyYear"], errors="coerce")
    out["measure"] = out["IndicatorId"].map(INDICATORS)

    if not country_meta.empty and "ISO3_CountryCode" in country_meta.columns:
        iso_map = dict(
            zip(country_meta["DHS_CountryCode"], country_meta["ISO3_CountryCode"])
        )
        out["ISO3"] = out["DHS_CountryCode"].map(iso_map)
    return out


def latest_urban_rural(df: pd.DataFrame) -> pd.DataFrame:
    """Latest preferred survey per country and indicator, pivoted to Total/Urban/Rural."""
    sub = df[
        df["CharacteristicCategory"].isin(["Residence", "Total"])
        | df["CharacteristicLabel"].isin(["Urban", "Rural", "Total"])
    ].copy()

    if "IsPreferred" in sub.columns:
        # Prefer IsPreferred == 1 when multiple surveys exist in the same year
        sub = sub.sort_values(
            ["DHS_CountryCode", "IndicatorId", "SurveyYear", "IsPreferred"],
            ascending=[True, True, False, False],
        )

    max_year = sub.groupby(["DHS_CountryCode", "IndicatorId"])["SurveyYear"].transform("max")
    sub = sub[sub["SurveyYear"] == max_year].copy()

    # If multiple surveys in the same max year, keep the top-sorted SurveyId per group
    if "SurveyId" in sub.columns:
        top_survey = (
            sub.groupby(["DHS_CountryCode", "IndicatorId"])["SurveyId"]
            .transform("first")
        )
        sub = sub[sub["SurveyId"] == top_survey].copy()

    index_cols = [
        c for c in ["ISO3", "DHS_CountryCode", "CountryName", "SurveyId", "SurveyType", "SurveyYear", "measure"]
        if c in sub.columns
    ]
    pivoted = sub.pivot_table(
        index=index_cols,
        columns="CharacteristicLabel",
        values="Value",
        aggfunc="first",
    ).reset_index()
    pivoted.columns.name = None
    return pivoted


def resolve_countries(arg_countries: str, use_ssa: bool, country_meta: pd.DataFrame) -> list[str]:
    """Resolve CLI country selection (DHS 2-letter, ISO3, or --ssa) to DHS codes."""
    if use_ssa:
        ssa = country_meta[country_meta["RegionName"] == "Sub-Saharan Africa"]
        return sorted(ssa["DHS_CountryCode"].dropna().unique().tolist())

    requested = [c.strip().upper() for c in arg_countries.split(",") if c.strip()]
    iso3_to_dhs = dict(
        zip(country_meta["ISO3_CountryCode"].fillna("").str.upper(), country_meta["DHS_CountryCode"])
    )
    resolved = []
    for code in requested:
        resolved.append(iso3_to_dhs.get(code, code))
    return resolved


def main():
    ap = argparse.ArgumentParser(description="Fetch DHS household access indicators.")
    ap.add_argument("--countries", default=",".join(DEFAULT_COUNTRIES),
                    help="Comma-separated DHS 2-letter or ISO3 codes.")
    ap.add_argument("--ssa", action="store_true",
                    help="Fetch all Sub-Saharan African countries in DHS.")
    ap.add_argument("--outdir", default="data/dhs",
                    help="Output directory (default: data/dhs).")
    args = ap.parse_args()

    country_meta = fetch_country_metadata()
    countries = resolve_countries(args.countries, args.ssa, country_meta)

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    print(f"Fetching {len(INDICATORS)} DHS indicators for {len(countries)} countries: {countries}")
    raw = fetch_all(countries)
    if raw.empty:
        raise SystemExit("No data returned. Check indicator IDs and country codes.")

    df = tidy(raw, country_meta)
    missing = sorted(set(countries) - set(df["DHS_CountryCode"].dropna().unique()))
    if missing:
        print(f"WARNING: no DHS data returned for: {missing}")

    df.to_csv(outdir / "dhs_access_long.csv", index=False)
    latest = latest_urban_rural(df)
    latest.to_csv(outdir / "dhs_access_latest_urban_rural.csv", index=False)
    latest.to_json(outdir / "dhs_access_latest_urban_rural.json", orient="records", indent=2)

    meta = {
        "source": "DHS Program API",
        "endpoint": BASE_URL,
        "retrieved_utc": pd.Timestamp.now("UTC").isoformat(),
        "countries_requested": countries,
        "countries_with_data": sorted(df["DHS_CountryCode"].dropna().unique().tolist()),
        "countries_missing": missing,
        "indicators": INDICATORS,
        "status": "real (survey-based, nationally representative)",
    }
    (outdir / "dhs_access_meta.json").write_text(json.dumps(meta, indent=2))
    print(f"Done: {len(df)} long rows, {len(latest)} latest-pivot rows written to {outdir}/")


if __name__ == "__main__":
    main()
