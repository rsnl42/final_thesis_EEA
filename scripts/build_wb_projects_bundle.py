#!/usr/bin/env python3
"""Build a lightweight client-side JS bundle from data/processed/wb_digital_education_projects.csv."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_CSV = ROOT / "data" / "processed" / "wb_digital_education_projects.csv"
OUT_JS = ROOT / "data" / "processed" / "wb_projects_data.js"

EDU_ICT_SECTORS = {
    "Primary Education",
    "Secondary Education",
    "Tertiary Education",
    "Early Childhood Education",
    "Workforce Development and Vocational Education",
    "Other Education",
    "Public Administration - Education",
    "ICT Infrastructure",
    "ICT Services",
    "Public Administration - Information and Communications Technologies",
}

ISO2_TO_ISO3 = {
    "GH": "GHA",
    "KE": "KEN",
    "MU": "MUS",
    "NG": "NGA",
    "RW": "RWA",
    "TZ": "TZA",
    "ZM": "ZMB",
}


def build_bundle() -> int:
    """Convert wb_digital_education_projects.csv into window.WB_DIGITAL_ED_PROJECTS."""
    rows = []
    with SRC_CSV.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            iso2 = (r.get("country_code") or "").strip().upper()
            sector = (r.get("sector") or "").strip()
            commit_raw = (r.get("commitment_usd") or "").strip()
            try:
                commit_usd = float(commit_raw) if commit_raw else 0.0
            except ValueError:
                commit_usd = 0.0

            rows.append({
                "id": (r.get("project_id") or "").strip(),
                "name": (r.get("project_name") or "").strip(),
                "country": (r.get("country") or "").strip(),
                "iso2": iso2,
                "iso3": ISO2_TO_ISO3.get(iso2, ""),
                "status": (r.get("status") or "").strip(),
                "approval": (r.get("approval_date") or "")[:10],
                "closing": (r.get("closing_date") or "").split(" ")[0],
                "usd": commit_usd,
                "sector": sector,
                "edu_ict": sector in EDU_ICT_SECTORS,
                "url": (r.get("url") or "").strip(),
            })

    js_content = (
        "// Auto-generated from data/processed/wb_digital_education_projects.csv\n"
        f"window.WB_DIGITAL_ED_PROJECTS = {json.dumps(rows, ensure_ascii=False)};\n"
    )
    OUT_JS.write_text(js_content, encoding="utf-8")
    return len(rows)


if __name__ == "__main__":
    count = build_bundle()
    print(f"[✓] Wrote {OUT_JS} ({count} projects)")
