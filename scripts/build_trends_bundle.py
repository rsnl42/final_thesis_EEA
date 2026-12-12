"""
Build a compact browser-ready 10-year trends bundle (data/processed/trends_data.js)
from DHS (data/dhs/dhs_access_long.csv), UNESCO UIS (data/uis/uis_timeseries.csv),
and UNICEF MICS (data/unicef/unicef_EDUCATION_FLS_ssa.csv).

Powers Option A inline micro-sparklines and click-to-expand trend drawers in index.html.
"""
import json
from pathlib import Path

import pandas as pd


def build_uis_trends(uis_path: Path) -> dict:
    """Return {ISO3: {indicatorId: {latest_year, latest_value, series: [{y, v}]}}}."""
    out = {}
    if not uis_path.exists():
        return out
    df = pd.read_csv(uis_path)
    df = df.dropna(subset=["ISO3", "indicatorId", "year", "value"])
    df["year"] = df["year"].astype(int)
    df["value"] = df["value"].astype(float).round(2)
    for (iso3, ind), grp in df.groupby(["ISO3", "indicatorId"]):
        grp = grp.sort_values("year")
        series = [{"y": int(r["year"]), "v": float(r["value"])} for _, r in grp.iterrows()]
        if not series:
            continue
        out.setdefault(iso3, {})[ind] = {
            "latest_year": series[-1]["y"],
            "latest_value": series[-1]["v"],
            "series": series,
        }
    return out


def build_dhs_trends(dhs_path: Path) -> dict:
    """Return {ISO3: {measure: {latest_year, survey_id, total, urban, rural, series: [{y, total, urban, rural}]}}}."""
    out = {}
    if not dhs_path.exists():
        return out
    df = pd.read_csv(dhs_path)
    df = df.dropna(subset=["ISO3", "measure", "SurveyYear", "Value"])
    df["SurveyYear"] = df["SurveyYear"].astype(int)
    df["Value"] = df["Value"].astype(float).round(1)
    if "IsPreferred" in df.columns:
        df = df.sort_values(["ISO3", "measure", "SurveyYear", "IsPreferred"], ascending=[True, True, True, False])

    for (iso3, measure), grp in df.groupby(["ISO3", "measure"]):
        # Pivot by SurveyYear -> Total / Urban / Rural
        by_year = {}
        for _, r in grp.iterrows():
            yr = int(r["SurveyYear"])
            lbl = str(r.get("CharacteristicLabel", "")).strip()
            if lbl not in ("Total", "Urban", "Rural"):
                continue
            slot = by_year.setdefault(yr, {"y": yr, "survey": r.get("SurveyId")})
            key = lbl.lower()
            if key not in slot:
                slot[key] = float(r["Value"])
        series = [by_year[y] for y in sorted(by_year)]
        if not series:
            continue
        last = series[-1]
        out.setdefault(iso3, {})[measure] = {
            "latest_year": last["y"],
            "survey_id": last.get("survey"),
            "total": last.get("total"),
            "urban": last.get("urban"),
            "rural": last.get("rural"),
            "series": series,
        }
    return out


def build_unicef_fls(fls_path: Path) -> dict:
    """Return {ISO3: {indicator: {year, value}}} for total (_T) sex."""
    out = {}
    if not fls_path.exists():
        return out
    df = pd.read_csv(fls_path)
    if "SEX" in df.columns:
        df = df[df["SEX"].astype(str).str.startswith("_T")]
    for _, r in df.iterrows():
        iso3 = str(r.get("REF_AREA", "")).split(":")[0].strip()
        ind = str(r.get("INDICATOR", "")).split(":")[0].strip()
        yr = r.get("TIME_PERIOD")
        val = r.get("OBS_VALUE")
        if not iso3 or pd.isna(val) or pd.isna(yr):
            continue
        out.setdefault(iso3, {})[ind] = {
            "year": int(float(yr)),
            "value": round(float(val), 1),
        }
    return out


def build_ookla_trends(conn_dir: Path) -> dict:
    """Return {ISO3: {mobile_dl: {latest_quarter, latest_value, series: [{y, v, median, latency}]}}}."""
    import re
    out = {}
    if not conn_dir.exists():
        return out
    pattern = re.compile(r"^ookla_country_([A-Z]{3})_mobile_(\d{4}Q[1-4])\.csv$")
    by_iso = {}
    for p in sorted(conn_dir.glob("ookla_country_*_mobile_*.csv")):
        m = pattern.match(p.name)
        if not m:
            continue
        iso3, qtr = m.group(1), m.group(2)
        try:
            df = pd.read_csv(p)
        except Exception:
            continue
        if df.empty:
            continue
        row = df.iloc[0]
        dl = row.get("download_mbps_testweighted")
        if pd.isna(dl):
            continue
        med = row.get("download_mbps_median_tile")
        lat = row.get("latency_ms_testweighted")
        by_iso.setdefault(iso3, {})[qtr] = {
            "y": qtr,
            "v": round(float(dl), 2),
            "median": round(float(med), 2) if pd.notna(med) else None,
            "latency": round(float(lat), 1) if pd.notna(lat) else None,
        }
    for iso3, qmap in by_iso.items():
        series = [qmap[q] for q in sorted(qmap)]
        if not series:
            continue
        out[iso3] = {
            "mobile_dl": {
                "latest_quarter": series[-1]["y"],
                "latest_value": series[-1]["v"],
                "series": series,
            }
        }
    return out


def main():
    uis = build_uis_trends(Path("data/uis/uis_timeseries.csv"))
    dhs = build_dhs_trends(Path("data/dhs/dhs_access_long.csv"))
    unicef = build_unicef_fls(Path("data/unicef/unicef_EDUCATION_FLS_ssa.csv"))
    ookla = build_ookla_trends(Path("data/processed/connectivity"))

    all_iso = sorted(set(uis) | set(dhs) | set(unicef) | set(ookla))
    countries = {}
    for iso in all_iso:
        countries[iso] = {
            "uis": uis.get(iso, {}),
            "dhs": dhs.get(iso, {}),
            "unicef": unicef.get(iso, {}),
            "ookla": ookla.get(iso, {}),
        }

    out_json = Path("data/processed/trends_data.json")
    out_js = Path("data/processed/trends_data.js")
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps({"countries": countries}, indent=2), encoding="utf-8")
    out_js.write_text(
        "// Auto-generated 10-year historical trends (UIS 2015-2026 + DHS 1991-2025 + UNICEF FLS)\n"
        f"window.TRENDS_DATA = {json.dumps({'countries': countries})};\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(countries)} countries to {out_js} ({out_js.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
