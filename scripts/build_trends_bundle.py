"""
Build a compact browser-ready historical trends bundle (data/processed/trends_data.js)
from DHS (data/dhs/dhs_access_long.csv), UNESCO UIS (data/uis/uis_timeseries.csv),
UNICEF MICS (data/unicef/unicef_EDUCATION_FLS_ssa.csv), WDI 6-Pillars
(data/processed/indicators_timeseries.csv), M-Lab national monthly downloads
(data/processed/connectivity/mlab/downloads_by_country.csv), and Ookla school-tile
quarterly history (data/schools/{ISO3}_ookla_history.json + country CSVs).

Powers inline micro-sparklines, click-to-expand trend drawers, and dynamic
date-range labels in index.html.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics

import pandas as pd

ISO2_TO_ISO3 = {
    "GH": "GHA",
    "KE": "KEN",
    "MU": "MUS",
    "NG": "NGA",
    "RW": "RWA",
    "TZ": "TZA",
    "ZM": "ZMB",
}

WDI_TREND_CODES = (
    "EG.ELC.ACCS.ZS",
    "EG.ELC.ACCS.RU.ZS",
    "EG.ELC.ACCS.UR.ZS",
    "IT.NET.USER.ZS",
    "IT.CEL.SETS.P2",
    "IT.NET.BBND.P2",
    "NY.GDP.PCAP.CD",
    "SE.XPD.TOTL.GD.ZS",
    "SE.XPD.TOTL.GB.ZS",
    "IQ.SPI.OVRL",
    "TM.VAL.ICTG.ZS.UN",
)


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


def build_wdi_trends(wdi_path: Path) -> dict:
    """Return {ISO3: {indicator_code: {latest_year, latest_value, series: [{y, v}]}}}."""
    out = {}
    if not wdi_path.exists():
        return out
    df = pd.read_csv(wdi_path)
    df = df[df["indicator_code"].isin(WDI_TREND_CODES)].dropna(subset=["iso3", "indicator_code", "year", "value"])
    df["year"] = df["year"].astype(int)
    df["value"] = df["value"].astype(float).round(2)
    # Deduplicate same (iso3, indicator_code, year) keeping last
    df = df.sort_values(["iso3", "indicator_code", "year"]).drop_duplicates(subset=["iso3", "indicator_code", "year"], keep="last")
    for (iso3, ind), grp in df.groupby(["iso3", "indicator_code"]):
        series = [{"y": int(r["year"]), "v": float(r["value"])} for _, r in grp.iterrows()]
        if not series:
            continue
        out.setdefault(str(iso3), {})[str(ind)] = {
            "latest_year": series[-1]["y"],
            "latest_value": series[-1]["v"],
            "series": series,
        }
    return out


def build_mlab_trends(mlab_csv: Path) -> dict:
    """Return {ISO3: {download_p50: {latest_period, latest_value, series: [{y, v, samples}]}}}."""
    out = {}
    if not mlab_csv.exists():
        return out
    df = pd.read_csv(mlab_csv)
    df = df.dropna(subset=["country_code", "period", "download_p50"])
    for cc, grp in df.groupby("country_code"):
        iso3 = ISO2_TO_ISO3.get(str(cc).strip().upper())
        if not iso3:
            continue
        grp = grp.sort_values("period")
        series = []
        for _, r in grp.iterrows():
            entry = {"y": str(r["period"]), "v": round(float(r["download_p50"]), 2)}
            if pd.notna(r.get("sample_count")):
                entry["samples"] = int(r["sample_count"])
            series.append(entry)
        if not series:
            continue
        out[iso3] = {
            "download_p50": {
                "latest_period": series[-1]["y"],
                "latest_value": series[-1]["v"],
                "series": series,
            }
        }
    return out


def build_ookla_school_trends(schools_dir: Path) -> dict:
    """Aggregate per-country school-tile Ookla history JSONs to national quarterly series."""
    out = {}
    if not schools_dir.exists():
        return out
    for p in sorted(schools_dir.glob("*_ookla_history.json")):
        iso3 = p.name.split("_")[0].upper()
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        quarters = raw.get("quarters") or []
        tiles = raw.get("tiles") or {}
        if not quarters or not tiles:
            continue
        country_metrics = {}
        for field_key, metric_name in (("m", "school_mobile_dl"), ("f", "school_fixed_dl")):
            series = []
            for qi, qtr in enumerate(quarters):
                dls = []
                w_num = 0.0
                w_den = 0.0
                l_num = 0.0
                for tdata in tiles.values():
                    arr = tdata.get(field_key)
                    if not arr or qi >= len(arr) or not arr[qi]:
                        continue
                    dl, lat, tests = arr[qi][0], arr[qi][1], arr[qi][2]
                    if dl is None:
                        continue
                    t_w = float(tests) if (tests is not None and tests > 0) else 1.0
                    dls.append(float(dl))
                    w_num += float(dl) * t_w
                    w_den += t_w
                    if lat is not None:
                        l_num += float(lat) * t_w
                if not dls:
                    continue
                series.append({
                    "y": str(qtr),
                    "v": round(w_num / w_den, 2) if w_den > 0 else round(statistics.median(dls), 2),
                    "median": round(statistics.median(dls), 2),
                    "latency": round(l_num / w_den, 1) if w_den > 0 else None,
                    "tiles": len(dls),
                })
            if series:
                country_metrics[metric_name] = {
                    "latest_quarter": series[-1]["y"],
                    "latest_value": series[-1]["v"],
                    "series": series,
                }
        if country_metrics:
            out[iso3] = country_metrics
    return out


def _range_of_source(data: dict, field: str = "y"):
    vals = []
    for cdata in data.values():
        for metric in cdata.values():
            for pt in metric.get("series", []):
                if pt.get(field) is not None:
                    vals.append(pt[field])
    if not vals:
        return None
    s = sorted(set(vals), key=lambda x: str(x))
    return {"min": s[0], "max": s[-1], "count": len(s)}


def main():
    uis = build_uis_trends(Path("data/uis/uis_timeseries.csv"))
    dhs = build_dhs_trends(Path("data/dhs/dhs_access_long.csv"))
    unicef = build_unicef_fls(Path("data/unicef/unicef_EDUCATION_FLS_ssa.csv"))
    wdi = build_wdi_trends(Path("data/processed/indicators_timeseries.csv"))
    mlab = build_mlab_trends(Path("data/processed/connectivity/mlab/downloads_by_country.csv"))
    ookla = build_ookla_trends(Path("data/processed/connectivity"))
    ookla_school = build_ookla_school_trends(Path("data/schools"))
    for iso, sm in ookla_school.items():
        ookla.setdefault(iso, {}).update(sm)

    all_iso = sorted(set(uis) | set(dhs) | set(unicef) | set(wdi) | set(mlab) | set(ookla))
    countries = {}
    for iso in all_iso:
        countries[iso] = {
            "uis": uis.get(iso, {}),
            "dhs": dhs.get(iso, {}),
            "unicef": unicef.get(iso, {}),
            "wdi": wdi.get(iso, {}),
            "mlab": mlab.get(iso, {}),
            "ookla": ookla.get(iso, {}),
        }

    metadata = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "ranges": {
            "uis": _range_of_source(uis),
            "dhs": _range_of_source(dhs),
            "wdi": _range_of_source(wdi),
            "mlab": _range_of_source(mlab),
            "ookla": _range_of_source(ookla),
        },
    }
    payload = {"metadata": metadata, "countries": countries}

    out_json = Path("data/processed/trends_data.json")
    out_js = Path("data/processed/trends_data.js")
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    out_js.write_text(
        "// Auto-generated historical trends bundle (run scripts/build_trends_bundle.py to refresh)\n"
        f"window.TRENDS_DATA = {json.dumps(payload)};\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(countries)} countries to {out_js} ({out_js.stat().st_size // 1024} KB)")
    print("Ranges:", json.dumps(metadata["ranges"]))


if __name__ == "__main__":
    main()
