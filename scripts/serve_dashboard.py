#!/usr/bin/env python3
"""
Local Observatory Dev Server & On-Demand SSA Country Pipeline Runner.

Serves static files from the project root on port 8000 and exposes JSON API
endpoints for fetching data for additional Sub-Saharan African countries:
  - GET  /api/health
  - GET  /api/downloaded-countries
  - GET  /api/custom-countries
  - GET  /api/update-options
  - POST /api/update-data          {"scope": "pilot", "source": "uis"}
  - GET  /api/preflight?iso3=UGA
  - POST /api/fetch-country        {"iso3": "UGA", "name": "Uganda"}
  - GET  /api/fetch-status?job_id=<id>
"""
from __future__ import annotations

import argparse
import csv
import concurrent.futures
import datetime as dt
import http.server
import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.parse
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = ROOT / "data" / "downloaded_countries.json"
SOURCE_FETCH_MANIFEST_PATH = ROOT / "data" / "source_fetch_manifest.json"
DEFAULT_ALLOWED_ORIGINS = {"https://rsnl42.github.io"}
ALLOWED_ORIGINS = set(DEFAULT_ALLOWED_ORIGINS)
UPDATE_SOURCES = {
    "wb": {"name": "World Bank WDI"},
    "uis": {"name": "UNESCO UIS"},
    "dhs": {"name": "DHS Program"},
    "unicef": {"name": "UNICEF MICS"},
    "imf": {"name": "IMF GFS COFOG"},
    "iati": {"name": "IATI Aid Datastore"},
    "mlab": {"name": "M-Lab NDT"},
}
MLAB_MANIFEST_URL = "https://raw.githubusercontent.com/m-lab/iqb/main/data/state/ghremote/manifest.json"
MLAB_PATH_RE = re.compile(r"cache/v\d+/(\d{8}T\d{6}Z)/(\d{8}T\d{6}Z)/([^/]+)/data\.parquet$")
PREFLIGHT_TIMEOUT = 8
DOWNLOAD_SIZE_WARNING_BYTES = 100 * 1024 * 1024

JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()
MANIFEST_LOCK = threading.Lock()


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_manifest() -> dict:
    with MANIFEST_LOCK:
        if MANIFEST_PATH.exists():
            try:
                return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"countries": {}}


def _read_custom_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _custom_number(value) -> float | None:
    if value in ("", None):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _latest_country_fetch(entry: dict) -> str | None:
    source_fetches = entry.get("source_fetches", {})
    dates = [
        record.get("fetched_at")
        for record in source_fetches.values()
        if isinstance(record, dict) and record.get("fetched_at")
    ] if isinstance(source_fetches, dict) else []
    if entry.get("status") in {"done", "partial"} and entry.get("downloaded_at"):
        dates.append(entry["downloaded_at"])
    return max(dates) if dates else None


def build_custom_country_profiles() -> dict[str, dict]:
    """Read local per-country outputs for the dashboard without rebuilding shared bundles."""
    data_root = ROOT / "data" / "custom_countries"
    manifest = load_manifest().get("countries", {})
    if not isinstance(manifest, dict):
        manifest = {}
    country_codes = set(manifest)
    if data_root.exists():
        country_codes.update(
            path.name for path in data_root.iterdir()
            if path.is_dir() and re.fullmatch(r"[A-Z]{3}", path.name)
        )

    wb_labels = {
        "EG.ELC.ACCS.RU.ZS": "Rural electricity access",
        "EG.ELC.ACCS.ZS": "Electricity access",
        "IT.NET.USER.ZS": "Internet users",
        "IT.CEL.SETS.P2": "Mobile cellular subscriptions",
        "SE.LPV.PRIM": "Learning poverty",
        "SE.PRM.ENRL.TC.ZS": "Primary pupil-teacher ratio",
        "SE.PRM.TCAQ.ZS": "Qualified primary teachers",
        "SE.PRM.UNER": "Out-of-school primary-age children",
        "SE.XPD.TOTL.GD.ZS": "Education expenditure",
        "SP.RUR.TOTL.ZS": "Rural population",
        "NY.GDP.PCAP.CD": "GDP per capita",
    }
    uis_labels = {
        "PTRHC.1": ("Primary pupil-teacher ratio", "pupils per teacher"),
        "READ.PRIMARY": ("Primary reading proficiency", "%"),
        "ROFST.1.CP": ("Primary out-of-school rate", "%"),
        "SCHBSP.1.WCOMPUT": ("Primary schools with computers", "%"),
        "SCHBSP.1.WELEC": ("Primary schools with electricity", "%"),
        "SCHBSP.1.WINTERN": ("Primary schools with internet", "%"),
        "TRTP.1": ("Trained primary teachers", "%"),
        "XGDP.FSGOV": ("Education expenditure", "% of GDP"),
        "XGOVEXP.IMF": ("Education expenditure", "% of government budget"),
    }
    source_files = {
        "wb": ("World Bank WDI", "wb/wb_latest.csv"),
        "uis": ("UNESCO UIS", "uis/uis_latest.csv"),
        "dhs": ("DHS Program", "dhs/dhs_access_latest_urban_rural.json"),
        "unicef": ("UNICEF MICS", "unicef/unicef_EDUCATION_FLS.csv"),
        "imf": ("IMF GFS COFOG", "imf/imf_cofog_shares.csv"),
        "iati": ("IATI Aid Datastore", "iati/iati_funding_by_year.csv"),
        "mlab": ("M-Lab NDT", "mlab/mlab/downloads_by_country.csv"),
    }
    profiles = {}

    for iso3 in sorted(country_codes):
        if not re.fullmatch(r"[A-Z]{3}", iso3):
            continue
        country_dir = data_root / iso3
        entry = manifest.get(iso3, {})
        if not isinstance(entry, dict):
            entry = {}
        values = []
        metrics = {}
        source_row_counts = {}
        inferred_name = entry.get("name") or iso3

        def add_value(source, label, value, unit="", year=None, period=None, indicator=None):
            nonlocal inferred_name
            if value is None:
                return
            item = {
                "source": source,
                "label": label,
                "value": value,
                "unit": unit,
            }
            if year not in ("", None):
                item["year"] = str(year)
            if period not in ("", None):
                item["period"] = str(period)
            if indicator:
                item["indicator"] = indicator
            values.append(item)

        def set_latest_metric(key, value, year):
            if value is None:
                return
            current = metrics.get(key)
            if current and str(current.get("year") or "") > str(year or ""):
                return
            metrics[key] = {"value": value, "year": year}

        wb_rows = _read_custom_csv(country_dir / "wb" / "wb_latest.csv")
        source_row_counts["wb"] = len(wb_rows)
        for row in wb_rows:
            indicator = row.get("indicator", "")
            value = _custom_number(row.get("value"))
            label = wb_labels.get(indicator, indicator or "World Bank indicator")
            add_value("World Bank WDI", label, value, "%" if indicator in {
                "EG.ELC.ACCS.RU.ZS", "EG.ELC.ACCS.ZS", "IT.NET.USER.ZS",
                "SE.LPV.PRIM", "SE.PRM.TCAQ.ZS", "SE.XPD.TOTL.GD.ZS",
                "SP.RUR.TOTL.ZS",
            } else "", row.get("year"), indicator=indicator)
            if value is not None:
                metrics[indicator] = {"value": value, "year": row.get("year")}
            inferred_name = row.get("country") or inferred_name

        uis_rows = _read_custom_csv(country_dir / "uis" / "uis_latest.csv")
        source_row_counts["uis"] = len(uis_rows)
        for row in uis_rows:
            indicator = row.get("indicatorId", "")
            value = _custom_number(row.get("value"))
            label, unit = uis_labels.get(indicator, (indicator or "UNESCO UIS indicator", ""))
            add_value("UNESCO UIS", label, value, unit, row.get("year"), indicator=indicator)
            if value is not None:
                metrics[indicator] = {"value": value, "year": row.get("year")}

        dhs_path = country_dir / "dhs" / "dhs_access_latest_urban_rural.json"
        dhs_rows = json.loads(dhs_path.read_text(encoding="utf-8")) if dhs_path.exists() else []
        source_row_counts["dhs"] = len(dhs_rows)
        dhs_labels = {
            "electricity": "Households with electricity",
            "mobile_phone": "Households with a mobile phone",
            "radio": "Households with a radio",
            "television": "Households with a television",
        }
        for row in dhs_rows:
            inferred_name = row.get("CountryName") or inferred_name
            measure = row.get("measure", "")
            for segment in ("Total", "Urban", "Rural"):
                value = _custom_number(row.get(segment))
                add_value(
                    "DHS Program",
                    f"{dhs_labels.get(measure, measure)} — {segment.lower()}",
                    value,
                    "%",
                    row.get("SurveyYear"),
                )
                if measure == "electricity" and segment == "Total" and value is not None:
                    metrics["dhs_household_electricity_pct"] = {
                        "value": value,
                        "year": row.get("SurveyYear"),
                    }

        unicef_rows = _read_custom_csv(country_dir / "unicef" / "unicef_EDUCATION_FLS.csv")
        source_row_counts["unicef"] = len(unicef_rows)
        for row in unicef_rows:
            add_value(
                "UNICEF MICS",
                row.get("INDICATOR") or "Foundational learning",
                _custom_number(row.get("OBS_VALUE")),
                row.get("UNIT_MEASURE", ""),
                row.get("TIME_PERIOD"),
                indicator=row.get("INDICATOR"),
            )

        imf_rows = _read_custom_csv(country_dir / "imf" / "imf_cofog_shares.csv")
        source_row_counts["imf"] = len(imf_rows)
        for row in imf_rows:
            if row.get("level") != "aggregate":
                continue
            group = row.get("group", "")
            if group not in ("education", "communication"):
                continue
            transform = row.get("TYPE_OF_TRANSFORMATION", "")
            label_prefix = "Education" if group == "education" else "Communication"
            if transform == "POGDP_PT":
                value = _custom_number(row.get("value"))
                add_value(
                    "IMF GFS COFOG",
                    f"{label_prefix} expenditure (% of GDP)",
                    value,
                    "%",
                    row.get("year"),
                    indicator=transform,
                )
                budget_share = _custom_number(row.get("share_of_total_pct"))
                add_value(
                    "IMF GFS COFOG",
                    f"{label_prefix} share of government outlays",
                    budget_share,
                    "%",
                    row.get("year"),
                    indicator=transform,
                )
                set_latest_metric(f"imf_{group}_pct_gdp", value, row.get("year"))
                if group == "education":
                    set_latest_metric("imf_education_pct_budget", budget_share, row.get("year"))

        iati_rows = _read_custom_csv(country_dir / "iati" / "iati_funding_by_year.csv")
        source_row_counts["iati"] = len(iati_rows)
        iati_totals = {}
        for row in iati_rows:
            if row.get("tx_type") != "disbursement" or row.get("currency") != "USD":
                continue
            group = row.get("group", "")
            if group not in ("education", "ict_communications"):
                continue
            value = _custom_number(row.get("value"))
            year = row.get("year", "")
            if value is None or not year:
                continue
            key = (group, year)
            iati_totals[key] = iati_totals.get(key, 0) + value
        for group in ("education", "ict_communications"):
            years = sorted(year for item_group, year in iati_totals if item_group == group)
            for year in years[-5:]:
                label = "Education aid disbursement" if group == "education" else "ICT aid disbursement"
                add_value("IATI Aid Datastore", label, iati_totals[(group, year)], "USD", year)

        mlab_rows = _read_custom_csv(country_dir / "mlab" / "mlab" / "downloads_by_country.csv")
        source_row_counts["mlab"] = len(mlab_rows)
        if mlab_rows:
            latest_mlab = max(mlab_rows, key=lambda row: row.get("period", ""))
            add_value("M-Lab NDT", "Median download speed", _custom_number(latest_mlab.get("download_p50")), "Mbps", period=latest_mlab.get("period"))
            add_value("M-Lab NDT", "Median latency", _custom_number(latest_mlab.get("latency_p50")), "ms", period=latest_mlab.get("period"))
            add_value("M-Lab NDT", "Measurement count", _custom_number(latest_mlab.get("sample_count")), "tests", period=latest_mlab.get("period"))
            speed = _custom_number(latest_mlab.get("download_p50"))
            if speed is not None:
                metrics["mlab_download_median_mbps"] = {"value": speed, "period": latest_mlab.get("period")}

        boundary_files = list((ROOT / "data" / "maps" / "boundaries").glob(f"{iso3}*.geojson"))
        source_coverage = {}
        failure_entries = entry.get("failures", [])
        if not isinstance(failure_entries, list):
            failure_entries = []
        failures = {
            failure.get("id")
            for failure in failure_entries
            if isinstance(failure, dict)
        }
        for source_id, (source_name, relative_path) in source_files.items():
            path = country_dir / relative_path
            if source_row_counts.get(source_id, 0):
                status = "available"
            elif path.exists():
                status = "no_data"
            elif source_id in failures:
                status = "failed"
            else:
                status = "not_downloaded"
            source_coverage[source_id] = {"name": source_name, "status": status}
        source_coverage["boundaries"] = {
            "name": "geoBoundaries",
            "status": "available" if boundary_files else (
                "failed" if "boundaries" in failures else "not_downloaded"
            ),
        }

        has_local_data = bool(values or boundary_files)
        if not has_local_data:
            continue
        profiles[iso3] = {
            "iso3": iso3,
            "name": inferred_name,
            "downloaded_at": entry.get("downloaded_at"),
            "last_fetched_at": _latest_country_fetch(entry),
            "status": entry.get("status", "local"),
            "failures": entry.get("failures", []),
            "values": values,
            "metrics": metrics,
            "source_coverage": source_coverage,
        }
    return profiles


def save_manifest_entry(iso3: str, entry: dict) -> None:
    with MANIFEST_LOCK:
        MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
        data = {"countries": {}}
        if MANIFEST_PATH.exists():
            try:
                data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            except Exception:
                data = {"countries": {}}
        previous = data.setdefault("countries", {}).get(iso3, {})
        if isinstance(previous, dict) and "source_fetches" in previous and "source_fetches" not in entry:
            entry["source_fetches"] = previous["source_fetches"]
        data["countries"][iso3] = entry
        MANIFEST_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def build_update_options() -> dict:
    """Return refreshable sources and the last successful fetch recorded for each."""
    manifest = _read_json(SOURCE_FETCH_MANIFEST_PATH).get("sources", {})
    metadata_paths = {
        "uis": (ROOT / "data" / "uis" / "uis_meta.json", "retrieved_utc"),
        "dhs": (ROOT / "data" / "dhs" / "dhs_access_meta.json", "retrieved_utc"),
        "imf": (ROOT / "data" / "imf" / "imf_cofog_audit.json", "generated_utc"),
        "iati": (ROOT / "data" / "iati" / "iati_audit.json", "generated_utc"),
        "mlab": (
            ROOT / "data" / "processed" / "connectivity" / "mlab" / "downloads_by_country.state.json",
            "updated",
        ),
    }
    pilot = {}
    for source_id, source in UPDATE_SOURCES.items():
        if source_id == "wb":
            continue
        last_fetched = (manifest.get(source_id) or {}).get("fetched_at")
        if not last_fetched and source_id in metadata_paths:
            path, date_key = metadata_paths[source_id]
            last_fetched = _read_json(path).get(date_key)
        pilot[source_id] = {**source, "last_fetched": last_fetched}

    countries = {}
    for iso3, entry in load_manifest().get("countries", {}).items():
        if not re.fullmatch(r"[A-Z]{3}", iso3) or not isinstance(entry, dict):
            continue
        fetches = entry.get("source_fetches", {})
        countries[iso3] = {
            "name": entry.get("name", iso3),
            "last_fetched": _latest_country_fetch(entry),
            "last_run_at": entry.get("downloaded_at"),
            "status": entry.get("status", "unknown"),
            "sources": {
                source_id: (fetches.get(source_id) or {}).get("fetched_at")
                for source_id in UPDATE_SOURCES
            },
        }
    return {"pilot": pilot, "countries": countries}


def _country_update_steps(iso3: str, source_id: str) -> list[dict]:
    steps = build_country_pipeline_steps(iso3)
    step = next((item for item in steps if item["id"] == source_id), None)
    if not step or source_id not in UPDATE_SOURCES:
        raise ValueError(f"Unsupported country data source: {source_id}")
    return [step]


def _pilot_update_step(source_id: str) -> dict:
    if source_id not in UPDATE_SOURCES or source_id == "wb":
        raise ValueError(f"Unsupported pilot data source: {source_id}")

    data_dir = ROOT / "data"
    output_dirs = {
        "uis": data_dir / "uis",
        "dhs": data_dir / "dhs",
        "unicef": data_dir / "unicef",
        "imf": data_dir / "imf",
        "iati": data_dir / "iati",
        "mlab": data_dir / "processed" / "connectivity",
    }
    target = output_dirs[source_id]
    py = sys.executable
    if source_id == "uis":
        cmd = [py, "scripts/fetch_uis_ssa.py", "--ssa", "--start", "2015",
               "--incremental", "--force", "--outdir", str(target)]
    elif source_id == "dhs":
        cmd = [py, "scripts/fetch_dhs.py", "--ssa", "--outdir", str(target)]
    elif source_id == "unicef":
        cmd = [py, "scripts/fetch_unicef_fls.py", "--ssa", "--flow", "EDUCATION_FLS",
               "--version", "1.0", "--indicators", "ED_FLS_READ,ED_FLS_NUM",
               "--outdir", str(target)]
    elif source_id == "imf":
        cmd = [py, "scripts/fetch_imf_cofog.py", "--all-ssa", "--api", "--force-refresh",
               "--out", str(target)]
    elif source_id == "iati":
        cmd = [py, "scripts/fetch_iati_funding.py", "--all-ssa", "--force-refresh",
               "--out", str(target)]
    else:
        cmd = [py, "scripts/fetch_mlab.py", "update", "--out", str(target)]
    post_commands = []
    if source_id in {"uis", "dhs", "unicef"}:
        post_commands.append({
            "name": "Rebuild historical trends bundle",
            "cmd": [py, "scripts/build_trends_bundle.py"],
        })
    if source_id in {"uis", "imf", "iati"}:
        post_commands.append({
            "name": "Rebuild macro-fiscal bundle",
            "cmd": [py, "scripts/compile_macro_fiscal_indicators.py", "--force-refresh"],
        })
    return {
        "id": source_id,
        "name": UPDATE_SOURCES[source_id]["name"],
        "cmd": cmd,
        "target": target,
        "post_commands": post_commands,
    }


def _record_source_fetch(scope: str, source_id: str, iso3: str | None, success: bool) -> None:
    now = _utc_now()
    if scope == "pilot":
        with MANIFEST_LOCK:
            manifest = _read_json(SOURCE_FETCH_MANIFEST_PATH)
            sources = manifest.setdefault("sources", {})
            entry = sources.setdefault(source_id, {})
            entry["last_attempt_at"] = now
            entry["status"] = "completed" if success else "failed"
            if success:
                entry["fetched_at"] = now
            SOURCE_FETCH_MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
            SOURCE_FETCH_MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        return

    if not iso3:
        return
    with MANIFEST_LOCK:
        manifest = _read_json(MANIFEST_PATH)
        entry = manifest.get("countries", {}).get(iso3, {})
        if not isinstance(entry, dict):
            entry = {}
        fetches = entry.setdefault("source_fetches", {})
        record = fetches.setdefault(source_id, {})
        record["last_attempt_at"] = now
        record["status"] = "completed" if success else "failed"
        if success:
            record["fetched_at"] = now
        manifest.setdefault("countries", {})[iso3] = entry
        MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
        MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def _run_staged_step(step: dict, job_id: str) -> tuple[bool, str]:
    target = Path(step["target"])
    target.parent.mkdir(parents=True, exist_ok=True)
    stage = target.parent / f".{target.name}.update-{job_id}"
    backup = target.parent / f".{target.name}.backup-{job_id}"
    if stage.exists():
        shutil.rmtree(stage)
    if backup.exists():
        shutil.rmtree(backup)
    if target.exists():
        shutil.copytree(target, stage)
    else:
        stage.mkdir()

    command = [str(stage) if arg == str(target) else arg for arg in step["cmd"]]
    try:
        proc = subprocess.run(
            command, cwd=str(ROOT), capture_output=True, text=True, timeout=600,
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
        )
        if proc.returncode != 0:
            output = (proc.stderr or proc.stdout or f"Exit code {proc.returncode}").strip().splitlines()
            return False, (output[-1] if output else "Fetch failed")[:220]
        if not any(stage.iterdir()):
            return False, "Fetch completed without producing files; previous data was kept."

        if target.exists():
            os.replace(target, backup)
        try:
            os.replace(stage, target)
        except Exception:
            if backup.exists() and not target.exists():
                os.replace(backup, target)
            raise
        if backup.exists():
            shutil.rmtree(backup)
        return True, "Fetched and replaced the active dataset."
    except subprocess.TimeoutExpired:
        return False, "Timed out after 600 seconds; previous data was kept."
    except Exception as exc:
        return False, f"{exc}"[:220]
    finally:
        if stage.exists():
            shutil.rmtree(stage)
        if backup.exists() and target.exists():
            shutil.rmtree(backup)


def run_data_update_job(job_id: str, scope: str, source_id: str, iso3: str | None = None) -> None:
    try:
        if scope == "pilot":
            steps = [_pilot_update_step(source_id)]
        else:
            steps = _country_update_steps(iso3 or "", source_id)
            steps[0]["target"] = ROOT / "data" / "custom_countries" / (iso3 or "") / source_id

        source_step = steps[0]
        post_steps = source_step.get("post_commands", [])
        all_steps = [source_step, *post_steps]
        with JOBS_LOCK:
            job = JOBS[job_id]
            job["steps"] = [
                {"id": step.get("id", "rebuild"), "name": step["name"], "status": "pending", "detail": ""}
                for step in all_steps
            ]
            job["progress"] = 0
            job["current_step"] = source_step["name"]

        success, detail = _run_staged_step(source_step, job_id)
        _record_source_fetch(scope, source_id, iso3, success)
        failures = []
        with JOBS_LOCK:
            job = JOBS[job_id]
            job["steps"][0]["status"] = "ok" if success else "failed"
            job["steps"][0]["detail"] = detail
            job["progress"] = int(100 / len(all_steps)) if len(all_steps) > 1 and success else (100 if not success else 0)
        if not success:
            failures.append({"id": source_id, "name": source_step["name"], "error": detail})

        for index, build_step in enumerate(post_steps, start=1):
            if not success:
                break
            with JOBS_LOCK:
                job = JOBS[job_id]
                job["current_step"] = build_step["name"]
                job["steps"][index]["status"] = "running"
            try:
                proc = subprocess.run(
                    build_step["cmd"], cwd=str(ROOT), capture_output=True, text=True,
                    timeout=600, env={**os.environ, "PYTHONUNBUFFERED": "1"},
                )
                if proc.returncode == 0:
                    build_detail = "Completed"
                    build_status = "ok"
                else:
                    output = (proc.stderr or proc.stdout or f"Exit code {proc.returncode}").strip().splitlines()
                    build_detail = (output[-1] if output else "Bundle rebuild failed")[:220]
                    build_status = "failed"
                    failures.append({"id": "rebuild", "name": build_step["name"], "error": build_detail})
            except subprocess.TimeoutExpired:
                build_detail = "Timed out after 600 seconds"
                build_status = "failed"
                failures.append({"id": "rebuild", "name": build_step["name"], "error": build_detail})
            except Exception as exc:
                build_detail = str(exc)[:220]
                build_status = "failed"
                failures.append({"id": "rebuild", "name": build_step["name"], "error": build_detail})
            with JOBS_LOCK:
                job = JOBS[job_id]
                job["steps"][index]["status"] = build_status
                job["steps"][index]["detail"] = build_detail
                job["progress"] = int(((index + 1) / len(all_steps)) * 100)

        finished_at = _utc_now()
        with JOBS_LOCK:
            job = JOBS[job_id]
            build_failed = any(failure["id"] == "rebuild" for failure in failures)
            job["status"] = "error" if not success else ("partial" if build_failed else "done")
            job["progress"] = 100
            job["current_step"] = "Completed" if success and not build_failed else (
                "Source updated; dashboard rebuild needs attention" if build_failed
                else "Fetch failed; previous data was kept"
            )
            job["failures"] = failures
            job["succeeded"] = [source_step["name"]] if success else []
            job["finished_at"] = finished_at
    except Exception as exc:
        with JOBS_LOCK:
            job = JOBS[job_id]
            job["status"] = "error"
            job["progress"] = 100
            job["current_step"] = "Unable to start data refresh"
            job["failures"] = [{"id": source_id, "name": source_id, "error": str(exc)[:220]}]
            job["finished_at"] = _utc_now()


def build_country_pipeline_steps(iso3: str) -> list[dict]:
    """Return ordered pipeline steps for fetching all available data for iso3."""
    custom_dir = ROOT / "data" / "custom_countries" / iso3
    return [
        {
            "id": "wb",
            "name": "World Bank WDI Indicators",
            "cmd": [
                sys.executable,
                "scripts/fetch_wb_indicators.py",
                "fetch",
                "--countries",
                iso3,
                "--start",
                "2015",
                "--out",
                str(custom_dir / "wb"),
            ],
        },
        {
            "id": "uis",
            "name": "UNESCO UIS SDG 4 & Expenditure",
            "cmd": [
                sys.executable,
                "scripts/fetch_uis_ssa.py",
                "--countries",
                iso3,
                "--start",
                "2015",
                "--outdir",
                str(custom_dir / "uis"),
            ],
        },
        {
            "id": "dhs",
            "name": "DHS Program Household Access",
            "cmd": [
                sys.executable,
                "scripts/fetch_dhs.py",
                "--countries",
                iso3,
                "--outdir",
                str(custom_dir / "dhs"),
            ],
        },
        {
            "id": "unicef",
            "name": "UNICEF MICS Foundational Learning",
            "cmd": [
                sys.executable,
                "scripts/fetch_unicef_fls.py",
                "--flow",
                "EDUCATION_FLS",
                "--version",
                "1.0",
                "--countries",
                iso3,
                "--indicators",
                "ED_FLS_READ,ED_FLS_NUM",
                "--outdir",
                str(custom_dir / "unicef"),
            ],
        },
        {
            "id": "imf",
            "name": "IMF GFS COFOG Fiscal Shares",
            "cmd": [
                sys.executable,
                "scripts/fetch_imf_cofog.py",
                "--countries",
                iso3,
                "--api",
                "--force-refresh",
                "--out",
                str(custom_dir / "imf"),
            ],
        },
        {
            "id": "iati",
            "name": "IATI External Education & ICT Aid",
            "cmd": [
                sys.executable,
                "scripts/fetch_iati_funding.py",
                "--countries",
                iso3,
                "--force-refresh",
                "--out",
                str(custom_dir / "iati"),
            ],
        },
        {
            "id": "mlab",
            "name": "M-Lab Subnational Speed Telemetry",
            "cmd": [
                sys.executable,
                "scripts/fetch_mlab.py",
                "update",
                "--countries",
                iso3,
                "--out",
                str(custom_dir / "mlab"),
            ],
        },
        {
            "id": "boundaries",
            "name": "geoBoundaries Admin-1 Polygons",
            "cmd": [
                sys.executable,
                "scripts/fetch_boundaries.py",
                "fetch",
                "--countries",
                iso3,
                "--out",
                str(ROOT / "data" / "maps"),
            ],
        },
        {
            "id": "rebuild",
            "name": "Rebuild Trends & SSA Map Bundle",
            "cmd": [
                sys.executable,
                "-c",
                (
                    "import subprocess, sys; "
                    "subprocess.run([sys.executable, 'scripts/build_trends_bundle.py'], check=True); "
                    "subprocess.run([sys.executable, 'scripts/build_africa_map_data.py'], check=True)"
                ),
            ],
        },
    ]


def _http_json(url: str, params=None, timeout: int = PREFLIGHT_TIMEOUT):
    if params:
        query = urllib.parse.urlencode(params, doseq=True)
        url = f"{url}{'&' if '?' in url else '?'}{query}"
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "edtech-country-preflight/1.0", "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _http_head_size(url: str) -> int | None:
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "edtech-country-preflight/1.0"})
    with urllib.request.urlopen(request, timeout=PREFLIGHT_TIMEOUT) as response:
        value = response.headers.get("Content-Length")
    try:
        return int(value) if value else None
    except ValueError:
        return None


def _preflight_result(status: str, detail: str, **extra) -> dict:
    return {"status": status, "detail": detail, **extra}


def _format_bytes(value: int) -> str:
    amount = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if amount < 1024 or unit == "TB":
            return f"{amount:.1f} {unit}" if unit != "B" else f"{int(amount)} B"
        amount /= 1024
    return f"{amount:.1f} TB"


def _download_size_warnings(sources: dict) -> list[str]:
    warnings = []
    for source_id, name in (
        ("unicef", "UNICEF EDUCATION_FLS"),
        ("mlab", "M-Lab NDT"),
    ):
        size = sources.get(source_id, {}).get("download_bytes")
        if not isinstance(size, (int, float)) or size < DOWNLOAD_SIZE_WARNING_BYTES:
            continue
        if source_id == "unicef":
            scope = "the full dataflow is downloaded before country filtering"
        else:
            months = sources[source_id].get("history_months", "configured history")
            slices = sources[source_id].get("slice_count", "configured")
            scope = (
                f"global Parquet files are scanned for each new country "
                f"({months} months across {slices} slices); only matching country rows are retained"
            )
        warnings.append(f"{name}: about {_format_bytes(int(size))}; {scope}.")
    return warnings


def _probe_world_bank(iso3: str) -> dict:
    url = f"https://api.worldbank.org/v2/country/{iso3}/indicator/SE.PRM.ENRL.TC.ZS"
    try:
        payload = _http_json(url, {"format": "json", "per_page": 100})
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return _preflight_result("unknown", f"Live check failed: {str(exc)[:160]}")
    rows = payload[1] if isinstance(payload, list) and len(payload) > 1 else []
    if not isinstance(rows, list):
        rows = []
    if any(row.get("value") is not None for row in rows if isinstance(row, dict)):
        return _preflight_result("available", "WDI sample series has observations; other indicators may differ.")
    return _preflight_result("unknown", "No observations in the sample series; other WDI indicators may still exist.")


def _probe_uis(iso3: str) -> dict:
    url = "https://api.uis.unesco.org/api/public/data/indicators"
    try:
        payload = _http_json(url, [
            ("indicator", "SCHBSP.1.WELEC"),
            ("start", "2015"),
            ("geoUnit", iso3),
        ])
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return _preflight_result("unknown", f"Live check failed: {str(exc)[:160]}")
    rows = payload.get("records", []) if isinstance(payload, dict) else []
    if not isinstance(rows, list):
        rows = []
    if any(row.get("value") is not None for row in rows if isinstance(row, dict)):
        return _preflight_result("available", "UIS sample series has observations; other indicators may differ.")
    return _preflight_result("unknown", "No observations in the sample series; other UIS indicators may still exist.")


def _probe_dhs(iso3: str) -> dict:
    try:
        payload = _http_json("https://api.dhsprogram.com/rest/dhs/countries", {"f": "json"})
        if not isinstance(payload, dict) or not isinstance(payload.get("Data"), list):
            return _preflight_result("unknown", "DHS returned an unexpected country-list format.")
        countries = payload["Data"]
        country = next(
            (row for row in countries if isinstance(row, dict) and str(row.get("ISO3_CountryCode", "")).upper() == iso3),
            None,
        )
        if not country:
            return _preflight_result("no_data", "DHS has no country entry for this ISO3 code.")
        dhs_code = country.get("DHS_CountryCode")
        if not dhs_code:
            return _preflight_result("unknown", "DHS country entry has no survey code.")
        query = _http_json("https://api.dhsprogram.com/rest/dhs/data", {
            "countryIds": dhs_code,
            "indicatorIds": "HC_ELEC_H_ELC,HC_HEFF_H_MPH,HC_HEFF_H_RDO,HC_HEFF_H_TLV",
            "breakdown": "national",
            "perPage": 1,
            "page": 1,
            "f": "json",
        })
        if not isinstance(query, dict):
            return _preflight_result("unknown", "DHS returned an unexpected data response format.")
        try:
            national_total = int(query.get("Total")) if query.get("Total") is not None else None
        except (TypeError, ValueError):
            national_total = None
        background_query = None
        if not query.get("Data") and national_total == 0:
            background_query = _http_json("https://api.dhsprogram.com/rest/dhs/data", {
                "countryIds": dhs_code,
                "indicatorIds": "HC_ELEC_H_ELC,HC_HEFF_H_MPH,HC_HEFF_H_RDO,HC_HEFF_H_TLV",
                "breakdown": "background",
                "perPage": 1,
                "page": 1,
                "f": "json",
            })
            if not isinstance(background_query, dict):
                return _preflight_result("unknown", "DHS returned an unexpected background response format.")
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, TypeError) as exc:
        return _preflight_result("unknown", f"Live check failed: {str(exc)[:160]}")
    rows = query.get("Data", [])
    total_count = national_total
    if rows or (total_count is not None and total_count > 0):
        return _preflight_result("available", "DHS has data for at least one requested household indicator.")
    if background_query:
        background_rows = background_query.get("Data", [])
        try:
            background_total = int(background_query.get("Total"))
        except (TypeError, ValueError):
            background_total = None
        if background_rows or (background_total is not None and background_total > 0):
            return _preflight_result("available", "DHS has data for at least one requested household indicator.")
        if total_count == 0 and background_total == 0:
            return _preflight_result("no_data", "DHS returned no rows for the requested household indicators.")
    if total_count == 0 and not background_query:
        return _preflight_result("no_data", "DHS returned no rows for the requested household indicators.")
    return _preflight_result("unknown", "DHS response did not include a usable coverage count.")


def _probe_unicef() -> dict:
    url = "https://sdmx.data.unicef.org/ws/public/sdmxapi/rest/data/UNICEF,EDUCATION_FLS,1.0/all?format=csv"
    try:
        size = _http_head_size(url)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return _preflight_result(
            "unknown",
            f"Coverage requires downloading the full dataflow before country filtering; size check failed: {str(exc)[:120]}",
        )
    detail = "Coverage requires downloading the full dataflow before country filtering."
    if size is not None:
        detail += f" Full-flow size estimate: {_format_bytes(size)}."
    return _preflight_result("unknown", detail, download_bytes=size)


def _probe_imf() -> dict:
    return _preflight_result(
        "unknown",
        "The country-level IMF API route is best-effort and not verified; coverage is determined during fetch.",
    )


def _probe_iati() -> dict:
    key_configured = bool(os.environ.get("IATI_API_KEY"))
    env_path = ROOT / ".env"
    if not key_configured and env_path.is_file():
        try:
            for line in env_path.read_text(encoding="utf-8").splitlines():
                candidate = line.strip()
                if candidate.startswith("export "):
                    candidate = candidate[7:].lstrip()
                name, separator, value = candidate.partition("=")
                if separator and name.strip() == "IATI_API_KEY" and value.strip().strip("\"'"):
                    key_configured = True
                    break
        except OSError as exc:
            return _preflight_result("unknown", f"Could not inspect local IATI key configuration: {str(exc)[:120]}")
    if not key_configured:
        return _preflight_result("needs_config", "IATI_API_KEY is not set in the local server environment.")
    return _preflight_result("unknown", "An API key is configured; country-level coverage is checked during fetch.")


def _probe_mlab(iso3: str) -> dict:
    del iso3  # M-Lab's published manifest is global, not country-specific.
    try:
        config = json.loads((ROOT / "scripts" / "indicators_config.json").read_text(encoding="utf-8"))
        slices = config.get("mlab", {}).get("slices", [])
        months = int(config.get("mlab", {}).get("history_months", 36))
        payload = _http_json(MLAB_MANIFEST_URL)
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        return _preflight_result("unknown", f"M-Lab manifest check failed: {str(exc)[:160]}")
    files = payload.get("files", {}) if isinstance(payload, dict) else {}
    if not isinstance(files, dict):
        return _preflight_result("unknown", "M-Lab returned an unexpected manifest format.")
    total_size = 0
    sized_files = 0
    expected_files = 0
    for slice_name in slices:
        monthly = {}
        for path, meta in files.items():
            match = MLAB_PATH_RE.search(path)
            if not match or match.group(3) != slice_name:
                continue
            start, _, _ = match.groups()
            month = start[:6]
            size = meta.get("size") or meta.get("size_bytes") if isinstance(meta, dict) else None
            try:
                monthly[month] = int(size) if size is not None else None
            except (TypeError, ValueError):
                monthly[month] = None
        recent = [monthly[key] for key in sorted(monthly)[-months:]]
        expected_files += len(recent)
        for size in recent:
            if size is not None:
                total_size += size
                sized_files += 1
    estimate = total_size if expected_files and sized_files == expected_files else None
    detail = "Country coverage is only known after the monthly Parquet files are queried."
    if estimate is not None:
        detail += (
            f" A new-country backfill may download about {_format_bytes(estimate)} "
            f"across {expected_files} compressed files."
        )
    else:
        detail += f" A new-country backfill can scan up to {months} months across configured slices; exact size is unavailable."
    return _preflight_result(
        "unknown",
        detail,
        download_bytes=estimate,
        history_months=months,
        slice_count=len(slices),
    )


def _probe_boundaries(iso3: str) -> dict:
    url = f"https://www.geoboundaries.org/api/current/gbOpen/{iso3}/ADM1/"
    try:
        payload = _http_json(url)
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        if isinstance(exc, urllib.error.HTTPError) and exc.code == 404:
            return _preflight_result("no_data", "geoBoundaries has no ADM1 entry for this country.")
        return _preflight_result("unknown", f"Live check failed: {str(exc)[:160]}")
    if isinstance(payload, dict) and payload.get("gjDownloadURL"):
        return _preflight_result("available", "geoBoundaries reports an ADM1 download.")
    return _preflight_result("no_data", "geoBoundaries returned no ADM1 download link.")


def _csv_data_rows(path: Path) -> int | None:
    if not path.is_file():
        return None
    try:
        with path.open(encoding="utf-8", newline="") as source:
            return max(sum(1 for _ in csv.reader(source)) - 1, 0)
    except (OSError, UnicodeError, csv.Error):
        return None


def _previous_source_results(iso3: str) -> dict:
    entry = load_manifest().get("countries", {}).get(iso3)
    if not isinstance(entry, dict):
        return {}
    steps = {step["id"]: step["name"] for step in build_country_pipeline_steps(iso3)}
    failures = {failure.get("id"): failure for failure in entry.get("failures", [])}
    succeeded = set(entry.get("succeeded", []))
    output_paths = {
        "wb": ROOT / "data" / "custom_countries" / iso3 / "wb" / "wb_long.csv",
        "uis": ROOT / "data" / "custom_countries" / iso3 / "uis" / "uis_timeseries.csv",
        "dhs": ROOT / "data" / "custom_countries" / iso3 / "dhs" / "dhs_access_long.csv",
        "unicef": ROOT / "data" / "custom_countries" / iso3 / "unicef" / "unicef_EDUCATION_FLS.csv",
        "imf": ROOT / "data" / "custom_countries" / iso3 / "imf" / "imf_cofog_long.csv",
        "iati": ROOT / "data" / "custom_countries" / iso3 / "iati" / "iati_transactions.csv",
        "mlab": ROOT / "data" / "custom_countries" / iso3 / "mlab" / "mlab" / "downloads_by_country.csv",
        "boundaries": ROOT / "data" / "maps" / "boundaries" / f"{iso3}_ADM1.geojson",
    }
    results = {}
    for source_id, name in steps.items():
        if source_id == "rebuild":
            continue
        failure = failures.get(source_id)
        if failure:
            results[source_id] = {
                "status": "failed",
                "checked_at": entry.get("downloaded_at"),
                "detail": failure.get("error", "Source step failed."),
            }
        elif name in succeeded:
            output_path = output_paths.get(source_id)
            rows = _csv_data_rows(output_path) if output_path and output_path.suffix == ".csv" else None
            if source_id == "boundaries" and output_path and output_path.is_file():
                try:
                    boundary = json.loads(output_path.read_text(encoding="utf-8"))
                    rows = len(boundary.get("features", []))
                except (OSError, json.JSONDecodeError, TypeError):
                    rows = None
            detail = (
                f"Local output contains {rows:,} data rows."
                if rows is not None
                else "Fetch completed; no readable local output count is available."
            )
            results[source_id] = {
                "status": "completed",
                "checked_at": entry.get("downloaded_at"),
                "detail": detail,
            }
    return results


def build_country_preflight(iso3: str) -> dict:
    probes = {
        "wb": lambda: _probe_world_bank(iso3),
        "uis": lambda: _probe_uis(iso3),
        "dhs": lambda: _probe_dhs(iso3),
        "unicef": _probe_unicef,
        "imf": _probe_imf,
        "iati": _probe_iati,
        "mlab": lambda: _probe_mlab(iso3),
        "boundaries": lambda: _probe_boundaries(iso3),
    }
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(probes)) as executor:
        futures = {key: executor.submit(probe) for key, probe in probes.items()}
        sources = {key: future.result() for key, future in futures.items()}
    sources["rebuild"] = _preflight_result("not_source", "Local bundle rebuild; no external coverage to check.")
    previous = _previous_source_results(iso3)
    for source_id, result in previous.items():
        sources[source_id]["last_run"] = result
    return {
        "iso3": iso3,
        "checked_at": _utc_now(),
        "sources": sources,
        "download_warnings": _download_size_warnings(sources),
    }


def run_country_job(job_id: str, iso3: str, country_name: str) -> None:
    steps_def = build_country_pipeline_steps(iso3)
    total = len(steps_def)
    custom_dir = ROOT / "data" / "custom_countries" / iso3
    custom_dir.mkdir(parents=True, exist_ok=True)

    with JOBS_LOCK:
        job = JOBS[job_id]
        job["steps"] = [
            {"id": s["id"], "name": s["name"], "status": "pending", "detail": ""}
            for s in steps_def
        ]

    failures: list[dict] = []
    succeeded: list[str] = []

    for idx, step in enumerate(steps_def):
        with JOBS_LOCK:
            job = JOBS[job_id]
            job["current_step"] = step["name"]
            job["progress"] = int((idx / total) * 100)
            job["steps"][idx]["status"] = "running"

        try:
            proc = subprocess.run(
                step["cmd"],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=90,
                env={**os.environ, "PYTHONUNBUFFERED": "1"},
            )
            if proc.returncode == 0:
                succeeded.append(step["name"])
                with JOBS_LOCK:
                    JOBS[job_id]["steps"][idx]["status"] = "ok"
                    JOBS[job_id]["steps"][idx]["detail"] = "Completed"
            else:
                err_tail = (proc.stderr or proc.stdout or f"Exit code {proc.returncode}").strip().splitlines()
                msg = err_tail[-1] if err_tail else f"Exit code {proc.returncode}"
                failures.append({"id": step["id"], "name": step["name"], "error": msg[:220]})
                with JOBS_LOCK:
                    JOBS[job_id]["steps"][idx]["status"] = "failed"
                    JOBS[job_id]["steps"][idx]["detail"] = msg[:220]
        except subprocess.TimeoutExpired:
            msg = "Timed out after 90s"
            failures.append({"id": step["id"], "name": step["name"], "error": msg})
            with JOBS_LOCK:
                JOBS[job_id]["steps"][idx]["status"] = "failed"
                JOBS[job_id]["steps"][idx]["detail"] = msg
        except Exception as exc:
            msg = str(exc)[:220]
            failures.append({"id": step["id"], "name": step["name"], "error": msg})
            with JOBS_LOCK:
                JOBS[job_id]["steps"][idx]["status"] = "failed"
                JOBS[job_id]["steps"][idx]["detail"] = msg

    finished_at = _utc_now()
    final_status = "done" if not failures else ("partial" if succeeded else "error")

    save_manifest_entry(
        iso3,
        {
            "iso3": iso3,
            "name": country_name or iso3,
            "downloaded_at": finished_at,
            "status": final_status,
            "succeeded": succeeded,
            "failures": failures,
        },
    )

    with JOBS_LOCK:
        job = JOBS[job_id]
        job["status"] = final_status
        job["progress"] = 100
        job["current_step"] = "Completed" if not failures else f"Completed with {len(failures)} warning(s)"
        job["failures"] = failures
        job["succeeded"] = succeeded
        job["finished_at"] = finished_at


class ObservatoryHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def _origin_is_allowed(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return True
        if origin in ALLOWED_ORIGINS:
            return True
        parsed = urllib.parse.urlparse(origin)
        request_host = self.headers.get("Host", "").lower()
        return (
            parsed.scheme == "http"
            and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
            and parsed.netloc.lower() == request_host
        )

    def end_headers(self):
        origin = self.headers.get("Origin")
        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            if self.headers.get("Access-Control-Request-Private-Network") == "true":
                self.send_header("Access-Control-Allow-Private-Network", "true")
        super().end_headers()

    def do_OPTIONS(self):
        if not self.headers.get("Origin") or not self._origin_is_allowed():
            self.send_error(403, "Origin not allowed")
            return
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _send_json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/health":
            self._send_json(200, {"ok": True, "mode": "local-pipeline-server"})
            return

        if parsed.path == "/api/downloaded-countries":
            self._send_json(200, load_manifest())
            return

        if parsed.path == "/api/custom-countries":
            self._send_json(200, {"countries": build_custom_country_profiles()})
            return

        if parsed.path == "/api/update-options":
            self._send_json(200, build_update_options())
            return

        if parsed.path == "/api/preflight":
            qs = urllib.parse.parse_qs(parsed.query)
            iso3 = (qs.get("iso3") or [""])[0].strip().upper()
            if not re.fullmatch(r"[A-Z]{3}", iso3):
                self._send_json(400, {"error": "Invalid ISO3 country code"})
                return
            self._send_json(200, build_country_preflight(iso3))
            return

        if parsed.path == "/api/fetch-status":
            qs = urllib.parse.parse_qs(parsed.query)
            job_id = (qs.get("job_id") or [""])[0]
            with JOBS_LOCK:
                job = JOBS.get(job_id)
                if not job:
                    self._send_json(404, {"error": "Job not found"})
                    return
                self._send_json(200, dict(job))
            return

        super().do_GET()

    def do_POST(self):
        if not self._origin_is_allowed():
            self.send_error(403, "Origin not allowed")
            return
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path not in {"/api/fetch-country", "/api/update-data"}:
            self._send_json(404, {"error": "Unknown endpoint"})
            return

        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            self._send_json(400, {"error": "Invalid JSON body"})
            return
        if not isinstance(body, dict):
            self._send_json(400, {"error": "JSON body must be an object"})
            return

        if parsed.path == "/api/update-data":
            scope = str(body.get("scope", "")).strip()
            source_id = str(body.get("source", "")).strip()
            iso3 = str(body.get("iso3", "")).strip().upper()
            if scope == "pilot":
                if source_id not in UPDATE_SOURCES or source_id == "wb":
                    self._send_json(400, {"error": "Unsupported pilot data source"})
                    return
                name = "Pilot 7 countries"
            elif scope == "country":
                if not re.fullmatch(r"[A-Z]{3}", iso3):
                    self._send_json(400, {"error": "Invalid ISO3 country code"})
                    return
                if source_id not in UPDATE_SOURCES:
                    self._send_json(400, {"error": "Unsupported country data source"})
                    return
                country = load_manifest().get("countries", {}).get(iso3)
                if not isinstance(country, dict):
                    self._send_json(404, {"error": "Country data has not been added to this workspace"})
                    return
                name = country.get("name", iso3)
            else:
                self._send_json(400, {"error": "Scope must be 'pilot' or 'country'"})
                return

            try:
                if scope == "pilot":
                    _pilot_update_step(source_id)
                else:
                    _country_update_steps(iso3, source_id)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return

            job_id = uuid.uuid4().hex[:12]
            with JOBS_LOCK:
                if any(
                    job.get("kind") == "update"
                    and job.get("status") == "running"
                    and job.get("scope") == scope
                    and job.get("source") == source_id
                    and job.get("iso3") == (iso3 or None)
                    for job in JOBS.values()
                ):
                    self._send_json(409, {"error": "A refresh for this source and scope is already running"})
                    return
                JOBS[job_id] = {
                    "job_id": job_id,
                    "kind": "update",
                    "scope": scope,
                    "source": source_id,
                    "iso3": iso3 or None,
                    "name": name,
                    "status": "running",
                    "progress": 0,
                    "current_step": "Preparing staged refresh...",
                    "steps": [],
                    "failures": [],
                    "succeeded": [],
                    "started_at": _utc_now(),
                }
            threading.Thread(
                target=run_data_update_job,
                args=(job_id, scope, source_id, iso3 or None),
                daemon=True,
            ).start()
            self._send_json(202, {"job_id": job_id})
            return

        iso3 = str(body.get("iso3", "")).strip().upper()
        country_name = str(body.get("name", iso3)).strip()
        if not re.fullmatch(r"[A-Z]{3}", iso3):
            self._send_json(400, {"error": "Invalid ISO3 country code"})
            return

        job_id = uuid.uuid4().hex[:12]
        with JOBS_LOCK:
            JOBS[job_id] = {
                "job_id": job_id,
                "iso3": iso3,
                "name": country_name,
                "status": "running",
                "progress": 0,
                "current_step": "Initializing pipeline...",
                "steps": [],
                "failures": [],
                "succeeded": [],
                "started_at": _utc_now(),
            }

        t = threading.Thread(target=run_country_job, args=(job_id, iso3, country_name), daemon=True)
        t.start()
        self._send_json(202, {"job_id": job_id, "iso3": iso3})

    def log_message(self, fmt, *args):
        print(f"[observatory] {self.address_string()} - {fmt % args}")


def main():
    ap = argparse.ArgumentParser(description="Serve dashboard + on-demand SSA pipeline API")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument(
        "--allowed-origin",
        action="append",
        help="Additional exact browser origin allowed to call the API (repeatable)",
    )
    args = ap.parse_args()
    ALLOWED_ORIGINS.clear()
    ALLOWED_ORIGINS.update(DEFAULT_ALLOWED_ORIGINS)
    if args.allowed_origin:
        ALLOWED_ORIGINS.update(args.allowed_origin)

    class ThreadingHTTPServer(http.server.ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    with ThreadingHTTPServer((args.host, args.port), ObservatoryHandler) as httpd:
        print(f"Serving Observatory + Pipeline API on http://{args.host}:{args.port}/")
        httpd.serve_forever()


if __name__ == "__main__":
    main()
