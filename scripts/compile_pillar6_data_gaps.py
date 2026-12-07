#!/usr/bin/env python3
"""
Compile Pillar 6 (Data & Evidence): Access vs. Completion vs. Learning
and Education Data-Architecture Gap Matrix across Sub-Saharan Africa.

Reads:
  - data/uis/uis_latest.csv
  - data/unicef/unicef_EDUCATION_FLS_ssa.csv
  - data/processed/academic_learning_benchmarks.json
  - data/processed/latest_country_profiles_6pillars.csv

Outputs:
  - data/processed/pillar6_access_completion_learning_gaps.csv
  - data/processed/pillar6_access_completion_learning_gaps.json
  - data/processed/pillar6_data_gaps.js
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd

DEFAULT_FOCUS_COUNTRIES = ["KEN", "RWA", "TZA", "GHA", "NGA", "ZMB", "MUS"]


def _safe_float(val: Any) -> float | None:
    if val is None or pd.isna(val):
        return None
    return round(float(val), 2)


def _safe_int(val: Any) -> int | None:
    if val is None or pd.isna(val):
        return None
    return int(val)


def load_uis_latest(path: Path) -> dict[str, dict[str, dict[str, Any]]]:
    """Return {ISO3: {indicatorId: {value, year, qualifier}}}."""
    out: dict[str, dict[str, dict[str, Any]]] = {}
    if not path.exists():
        return out
    df = pd.read_csv(path)
    for _, row in df.iterrows():
        iso3 = str(row.get("ISO3", "")).strip()
        ind = str(row.get("indicatorId", "")).strip()
        if not iso3 or not ind:
            continue
        out.setdefault(iso3, {})[ind] = {
            "value": _safe_float(row.get("value")),
            "year": _safe_int(row.get("year")),
            "qualifier": "" if pd.isna(row.get("qualifier")) else str(row.get("qualifier")),
        }
    return out


def load_unicef_fls(path: Path) -> dict[str, dict[str, Any]]:
    """Return latest total (_T) MICS FLS reading/numeracy per ISO3."""
    out: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return out
    df = pd.read_csv(path)
    if "SEX" in df.columns:
        df = df[df["SEX"] == "_T"]
    df = df.dropna(subset=["REF_AREA", "INDICATOR", "TIME_PERIOD", "OBS_VALUE"])
    df["TIME_PERIOD"] = df["TIME_PERIOD"].astype(int)
    df = df.sort_values("TIME_PERIOD")
    for _, row in df.iterrows():
        iso3 = str(row["REF_AREA"]).strip()
        ind = str(row["INDICATOR"]).strip()
        entry = out.setdefault(iso3, {})
        if ind == "ED_FLS_READ":
            entry["mics_fls_read_pct"] = _safe_float(row["OBS_VALUE"])
            entry["mics_fls_year"] = int(row["TIME_PERIOD"])
        elif ind == "ED_FLS_NUM":
            entry["mics_fls_num_pct"] = _safe_float(row["OBS_VALUE"])
            entry["mics_fls_year"] = int(row["TIME_PERIOD"])
    return out


def load_academic_benchmarks(path: Path) -> dict[str, dict[str, Any]]:
    """Load HLO, LAYS, SACMEQ, Uwezo, SDI sidecar if present."""
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def load_country_meta(path: Path) -> dict[str, dict[str, Any]]:
    """Load country names, region, and generic WB SPI score."""
    out: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return out
    df = pd.read_csv(path)
    for _, row in df.iterrows():
        iso3 = str(row.get("iso3", "")).strip()
        if not iso3:
            continue
        out[iso3] = {
            "country": "" if pd.isna(row.get("country")) else str(row.get("country")),
            "region": "" if pd.isna(row.get("region")) else str(row.get("region")),
            "wb_spi_overall": _safe_float(row.get("IQ.SPI.OVRL")),
        }
    return out


def _pick_best_learning(
    uis_c: dict[str, dict[str, Any]],
    mics_c: dict[str, Any],
    acad_c: dict[str, Any],
) -> tuple[float | None, int | None, str | None]:
    """Pick the most recent primary/foundational reading metric with provenance."""
    candidates: list[tuple[int, float, str]] = []
    read_uis = uis_c.get("READ.PRIMARY", {})
    if read_uis.get("value") is not None and read_uis.get("year") is not None:
        candidates.append((read_uis["year"], read_uis["value"], "UIS READ.PRIMARY"))
    if mics_c.get("mics_fls_read_pct") is not None and mics_c.get("mics_fls_year") is not None:
        candidates.append((mics_c["mics_fls_year"], mics_c["mics_fls_read_pct"], "UNICEF MICS FLS"))
    uwezo = acad_c.get("uwezo_foundational", {})
    if isinstance(uwezo, dict) and uwezo.get("literacy_national") is not None and uwezo.get("year") is not None:
        candidates.append((int(uwezo["year"]), float(uwezo["literacy_national"]), "Uwezo CLA"))
    if not candidates:
        return None, None, None
    candidates.sort(key=lambda x: x[0], reverse=True)
    yr, val, src = candidates[0]
    return round(val, 2), yr, src


def _classify_tier(
    has_infra: bool,
    has_completion: bool,
    has_recent_learning: bool,
) -> str:
    if has_infra and has_completion and has_recent_learning:
        return "Complete (Infra + Completion + Recent Learning)"
    if has_completion and not has_recent_learning:
        return "Completion Without Recent Learning (Blind Spot)"
    if has_infra and not has_completion and not has_recent_learning:
        return "Access/Infra Only"
    if has_recent_learning:
        return "Learning Without Full Infra/Completion"
    return "Severe Telemetry Gap"


def compile_pillar6_gaps(
    uis_path: Path,
    unicef_path: Path,
    academic_path: Path,
    profiles_path: Path,
    reference_year: int = 2026,
    recent_learning_cutoff: int = 2020,
    focus_countries: list[str] | None = None,
) -> dict[str, Any]:
    """Compile country-level Pillar 6 coverage, recency, and Access-Completion-Learning gaps."""
    focus_list = [c.strip().upper() for c in (focus_countries if focus_countries is not None else DEFAULT_FOCUS_COUNTRIES) if c.strip()]
    focus_set = set(focus_list)
    uis = load_uis_latest(uis_path)
    mics = load_unicef_fls(unicef_path)
    acad = load_academic_benchmarks(academic_path)
    meta = load_country_meta(profiles_path)

    all_iso3 = sorted(set(uis.keys()) | focus_set)
    rows: list[dict[str, Any]] = []

    for iso3 in all_iso3:
        uis_c = uis.get(iso3, {})
        mics_c = mics.get(iso3, {})
        acad_c = acad.get(iso3, {})
        meta_c = meta.get(iso3, {})

        # Access / Infrastructure
        elec = uis_c.get("SCHBSP.1.WELEC", {})
        inet = uis_c.get("SCHBSP.1.WINTERN", {})
        comp = uis_c.get("SCHBSP.1.WCOMPUT", {})
        infra_years = [y for y in (elec.get("year"), inet.get("year"), comp.get("year")) if y is not None]
        latest_infra_year = max(infra_years) if infra_years else None

        # Completion & Out-of-School
        cr1 = uis_c.get("CR.1", {})
        cr1_rur = uis_c.get("CR.1.RUR", {})
        cr1_urb = uis_c.get("CR.1.URB", {})
        cr2 = uis_c.get("CR.2", {})
        cr3 = uis_c.get("CR.3", {})
        cr_mod1 = uis_c.get("CR.MOD.1", {})
        rofst = uis_c.get("ROFST.1.CP", {})

        cr1_val = cr1.get("value")
        cr_mod1_val = cr_mod1.get("value")
        survey_vs_model_gap = (
            round(cr1_val - cr_mod1_val, 2)
            if cr1_val is not None and cr_mod1_val is not None
            else None
        )

        # Learning
        read_uis = uis_c.get("READ.PRIMARY", {})
        hlo = acad_c.get("harmonized_learning_outcomes", {})
        if not isinstance(hlo, dict):
            hlo = {}
        uwezo = acad_c.get("uwezo_foundational", {})
        if not isinstance(uwezo, dict):
            uwezo = {}
        best_read_val, best_read_yr, best_read_src = _pick_best_learning(uis_c, mics_c, acad_c)

        has_infra = latest_infra_year is not None
        has_completion = cr1_val is not None
        has_recent_learning = best_read_yr is not None and best_read_yr >= recent_learning_cutoff

        completion_vs_learning_gap = (
            round(cr1_val - best_read_val, 2)
            if cr1_val is not None and best_read_val is not None
            else None
        )

        rows.append({
            "iso3": iso3,
            "country": meta_c.get("country") or iso3,
            "is_focus_country": iso3 in focus_set,
            "wb_spi_overall": meta_c.get("wb_spi_overall"),
            "school_elec_pct": elec.get("value"),
            "school_elec_year": elec.get("year"),
            "school_internet_pct": inet.get("value"),
            "school_internet_year": inet.get("year"),
            "out_of_school_pct": rofst.get("value"),
            "out_of_school_year": rofst.get("year"),
            "out_of_school_qualifier": rofst.get("qualifier", ""),
            "cr1_primary_pct": cr1_val,
            "cr1_year": cr1.get("year"),
            "cr1_rural_pct": cr1_rur.get("value"),
            "cr1_urban_pct": cr1_urb.get("value"),
            "cr1_modelled_pct": cr_mod1_val,
            "cr1_survey_vs_model_gap_pp": survey_vs_model_gap,
            "cr2_lower_sec_pct": cr2.get("value"),
            "cr2_year": cr2.get("year"),
            "cr3_upper_sec_pct": cr3.get("value"),
            "cr3_year": cr3.get("year"),
            "uis_read_primary_pct": read_uis.get("value"),
            "uis_read_primary_year": read_uis.get("year"),
            "mics_fls_read_pct": mics_c.get("mics_fls_read_pct"),
            "mics_fls_num_pct": mics_c.get("mics_fls_num_pct"),
            "mics_fls_year": mics_c.get("mics_fls_year"),
            "uwezo_literacy_pct": uwezo.get("literacy_national"),
            "uwezo_year": uwezo.get("year"),
            "wb_hlo_score": hlo.get("hlo_score_300_625"),
            "wb_hlo_year": hlo.get("hlo_year"),
            "best_reading_pct": best_read_val,
            "best_reading_year": best_read_yr,
            "best_reading_source": best_read_src,
            "completion_vs_learning_gap_pp": completion_vs_learning_gap,
            "infra_age_years": (reference_year - latest_infra_year) if latest_infra_year else None,
            "completion_age_years": (reference_year - cr1["year"]) if cr1.get("year") else None,
            "learning_age_years": (reference_year - best_read_yr) if best_read_yr else None,
            "has_infra_data": has_infra,
            "has_completion_data": has_completion,
            "has_recent_learning_data": has_recent_learning,
            "data_architecture_tier": _classify_tier(has_infra, has_completion, has_recent_learning),
        })

    n_total = len(rows)
    summary = {
        "reference_year": reference_year,
        "recent_learning_cutoff": recent_learning_cutoff,
        "total_countries": n_total,
        "countries_with_school_infra": sum(1 for r in rows if r["has_infra_data"]),
        "countries_with_survey_completion": sum(1 for r in rows if r["has_completion_data"]),
        "countries_with_uis_read_primary": sum(1 for r in rows if r["uis_read_primary_pct"] is not None),
        "countries_with_mics_fls": sum(1 for r in rows if r["mics_fls_read_pct"] is not None),
        "countries_with_recent_learning": sum(1 for r in rows if r["has_recent_learning_data"]),
        "countries_completion_without_recent_learning": sum(
            1 for r in rows if r["has_completion_data"] and not r["has_recent_learning_data"]
        ),
    }

    return {
        "summary": summary,
        "focus_countries": [r for r in rows if r["is_focus_country"]],
        "countries": rows,
    }


def write_outputs(bundle: dict[str, Any], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(bundle["countries"])
    df.to_csv(out_dir / "pillar6_access_completion_learning_gaps.csv", index=False)
    (out_dir / "pillar6_access_completion_learning_gaps.json").write_text(
        json.dumps(bundle, indent=2), encoding="utf-8"
    )
    js_payload = f"window.PILLAR6_DATA_GAPS = {json.dumps(bundle, indent=2)};\n"
    (out_dir / "pillar6_data_gaps.js").write_text(js_payload, encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="Compile Pillar 6 Access vs. Completion vs. Learning gap bundle.")
    ap.add_argument("--uis", default="data/uis/uis_latest.csv")
    ap.add_argument("--unicef", default="data/unicef/unicef_EDUCATION_FLS_ssa.csv")
    ap.add_argument("--academic", default="data/processed/academic_learning_benchmarks.json")
    ap.add_argument("--profiles", default="data/processed/latest_country_profiles_6pillars.csv")
    ap.add_argument("--outdir", default="data/processed")
    ap.add_argument("--ref-year", type=int, default=2026)
    ap.add_argument("--focus", default=",".join(DEFAULT_FOCUS_COUNTRIES), help="Comma-separated ISO3 focus countries")
    args = ap.parse_args()

    bundle = compile_pillar6_gaps(
        uis_path=Path(args.uis),
        unicef_path=Path(args.unicef),
        academic_path=Path(args.academic),
        profiles_path=Path(args.profiles),
        reference_year=args.ref_year,
        focus_countries=args.focus.split(","),
    )
    write_outputs(bundle, Path(args.outdir))
    print("Pillar 6 Data Gap Summary:", json.dumps(bundle["summary"], indent=2))


if __name__ == "__main__":
    main()
