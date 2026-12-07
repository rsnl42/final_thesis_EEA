"""
Coverage report: how complete is the school layer, how much has Ookla
connectivity proxy data, and which countries have UIS 4.a.1 school
infrastructure indicators?

Inputs
  - data/schools/schools_connectivity.csv  (from schools_ookla_join.py)
  - data/reference/official_school_counts.csv  (fill in by hand)
        columns: country, year, level, schools, source_url
        (country accepts ISO2 like KE or ISO3 like KEN)
  - data/uis/uis_timeseries.csv  (from fetch_uis_ssa.py, optional)

Outputs
  - data/schools/coverage_report.csv
  - data/uis/uis_availability_matrix.csv  (when --uis exists)
"""
import argparse
from pathlib import Path

import pandas as pd

TEMPLATE = "country,year,level,schools,source_url\n"
REPORT_COLUMNS = [
    "country",
    "iso3",
    "osm_schools",
    "ookla_matched_pct",
    "ookla_fixed_matched_pct",
    "ookla_mobile_matched_pct",
    "isced_level_pct",
    "internet_access_pct",
    "reference_year",
    "reference_level",
    "official_schools",
    "osm_coverage_pct",
    "source_url",
    "uis_infra_count",
    "uis_infra_latest_year",
    "notes",
]

ISO2_TO_ISO3 = {
    "GH": "GHA",
    "KE": "KEN",
    "MU": "MUS",
    "NG": "NGA",
    "RW": "RWA",
    "TZ": "TZA",
    "ZM": "ZMB",
}
ISO3_TO_ISO2 = {v: k for k, v in ISO2_TO_ISO3.items()}

UIS_INFRA_INDICATORS = [
    "SCHBSP.1.WELEC",
    "SCHBSP.1.WINTERN",
    "SCHBSP.1.WCOMPUT",
]


def normalize_to_iso2(code: object) -> str:
    """Normalize ISO2 or known ISO3 country code to uppercase ISO2."""
    if pd.isna(code):
        return ""
    s = str(code).strip().upper()
    return ISO3_TO_ISO2.get(s, s)


def summarize_schools(schools: pd.DataFrame) -> pd.DataFrame:
    """Aggregate OSM school counts, Ookla match rates, and key OSM tag completeness."""
    df = schools.copy()
    df["country"] = df["country"].map(normalize_to_iso2)
    df["_ookla"] = df["ookla_matched"].astype(bool)
    df["_fixed"] = df["fixed_avg_d_mbps"].notna() if "fixed_avg_d_mbps" in df else False
    df["_mobile"] = df["mobile_avg_d_mbps"].notna() if "mobile_avg_d_mbps" in df else False
    df["_isced"] = df["isced_level"].notna() if "isced_level" in df else False
    df["_internet"] = df["internet_access"].notna() if "internet_access" in df else False

    osm = (
        df.groupby("country", as_index=False)
        .agg(
            osm_schools=("osm_id", "size"),
            ookla_matched_pct=("_ookla", "mean"),
            ookla_fixed_matched_pct=("_fixed", "mean"),
            ookla_mobile_matched_pct=("_mobile", "mean"),
            isced_level_pct=("_isced", "mean"),
            internet_access_pct=("_internet", "mean"),
        )
    )
    for col in (
        "ookla_matched_pct",
        "ookla_fixed_matched_pct",
        "ookla_mobile_matched_pct",
        "isced_level_pct",
        "internet_access_pct",
    ):
        osm[col] = (osm[col] * 100).round(1)
    osm["iso3"] = osm["country"].map(lambda c: ISO2_TO_ISO3.get(c, ""))
    return osm


def load_reference(ref_path: Path) -> pd.DataFrame:
    """Load official school counts, creating an empty template if missing."""
    empty = pd.DataFrame(
        columns=["country", "reference_year", "reference_level", "official_schools", "source_url"]
    )
    if not ref_path.exists():
        ref_path.parent.mkdir(parents=True, exist_ok=True)
        ref_path.write_text(TEMPLATE, encoding="utf-8")
        print(f"Created empty template at {ref_path}. Fill it in, then rerun.")
        return empty

    ref = pd.read_csv(ref_path)
    if ref.empty:
        return empty

    ref = ref.copy()
    ref["country"] = ref["country"].map(normalize_to_iso2)
    ref["year"] = pd.to_numeric(ref["year"], errors="coerce")
    ref["schools"] = pd.to_numeric(ref["schools"], errors="coerce")
    ref = ref.dropna(subset=["country"]).sort_values("year", na_position="first")
    ref = ref.groupby("country", as_index=False).tail(1)
    return ref.rename(
        columns={
            "schools": "official_schools",
            "year": "reference_year",
            "level": "reference_level",
        }
    )[["country", "reference_year", "reference_level", "official_schools", "source_url"]]


def build_uis_availability(uis_path: Path, iso3_list: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute UIS 4.a.1 infrastructure availability matrix and per-country summary."""
    empty_summary = pd.DataFrame(
        {"iso3": iso3_list, "uis_infra_count": pd.NA, "uis_infra_latest_year": pd.NA}
    )
    if not uis_path.exists():
        return pd.DataFrame(), empty_summary

    ts = pd.read_csv(uis_path)
    ts = ts[ts["ISO3"].isin(iso3_list) & ts["indicatorId"].isin(UIS_INFRA_INDICATORS)].copy()
    ts["year"] = pd.to_numeric(ts["year"], errors="coerce")
    ts["value"] = pd.to_numeric(ts["value"], errors="coerce")
    ts = ts.dropna(subset=["year", "value"])

    grid = pd.MultiIndex.from_product([iso3_list, UIS_INFRA_INDICATORS], names=["iso3", "indicator"])
    agg = ts.groupby(["ISO3", "indicatorId"]).agg(
        latest_year=("year", "max"),
        n_obs=("value", "size"),
    )
    matrix = agg.reindex(grid).reset_index()
    matrix["n_obs"] = matrix["n_obs"].fillna(0).astype(int)
    matrix["has_data"] = matrix["n_obs"] > 0

    summary = (
        matrix.groupby("iso3", as_index=False)
        .agg(
            uis_infra_count=("has_data", "sum"),
            uis_infra_latest_year=("latest_year", "max"),
        )
    )
    summary["uis_infra_count"] = summary["uis_infra_count"].astype(int)
    return matrix, summary


def build_note(row: pd.Series) -> str:
    """Generate diagnostic coverage note for a country row."""
    official = row.get("official_schools")
    if pd.isna(official):
        return "no reference count"
    if official <= 0:
        return "invalid official_schools (<= 0)"
    pct = row.get("osm_coverage_pct")
    if pd.notna(pct) and pct > 100:
        return "OSM > official: level/definition mismatch or duplicates; check"
    if pd.notna(pct) and pct < 25:
        return "low OSM completeness; treat map as a sample"
    return ""


def generate_report(
    schools_path: Path,
    ref_path: Path,
    out_path: Path,
    uis_path: Path | None = None,
    uis_out_path: Path | None = None,
) -> pd.DataFrame:
    """Build and write the coverage report (and optional UIS availability matrix)."""
    schools = pd.read_csv(schools_path)
    osm = summarize_schools(schools)
    ref = load_reference(ref_path)

    report = osm.merge(ref, on="country", how="left")
    valid_official = report["official_schools"].where(report["official_schools"] > 0)
    report["osm_coverage_pct"] = (report["osm_schools"] / valid_official * 100).round(1)

    iso3_list = [c for c in report["iso3"].tolist() if c]
    if uis_path is not None:
        matrix, uis_summary = build_uis_availability(uis_path, iso3_list)
        if not matrix.empty and uis_out_path is not None:
            uis_out_path.parent.mkdir(parents=True, exist_ok=True)
            matrix.to_csv(uis_out_path, index=False)
        report = report.merge(uis_summary, on="iso3", how="left")
    else:
        report["uis_infra_count"] = pd.NA
        report["uis_infra_latest_year"] = pd.NA

    report["notes"] = report.apply(build_note, axis=1)
    report = report[REPORT_COLUMNS]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    report.to_csv(out_path, index=False)
    return report


def main():
    ap = argparse.ArgumentParser(description="School, Ookla, and UIS infrastructure coverage report.")
    ap.add_argument("--schools", default="data/schools/schools_connectivity.csv")
    ap.add_argument("--reference", default="data/reference/official_school_counts.csv")
    ap.add_argument("--uis", default="data/uis/uis_timeseries.csv")
    ap.add_argument("--out", default="data/schools/coverage_report.csv")
    ap.add_argument("--uis-out", default="data/uis/uis_availability_matrix.csv")
    args = ap.parse_args()

    report = generate_report(
        schools_path=Path(args.schools),
        ref_path=Path(args.reference),
        out_path=Path(args.out),
        uis_path=Path(args.uis) if args.uis else None,
        uis_out_path=Path(args.uis_out) if args.uis_out else None,
    )
    print(report.to_string(index=False))


if __name__ == "__main__":
    main()
