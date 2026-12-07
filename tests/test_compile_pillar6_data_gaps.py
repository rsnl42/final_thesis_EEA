import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import compile_pillar6_data_gaps as p6


def test_compile_pillar6_gaps_classifies_learning_blind_spot(tmp_path: Path):
    uis_csv = tmp_path / "uis_latest.csv"
    pd.DataFrame(
        [
            {"ISO3": "KEN", "indicatorId": "SCHBSP.1.WELEC", "year": 2023, "value": 85.0, "qualifier": ""},
            {"ISO3": "KEN", "indicatorId": "CR.1", "year": 2024, "value": 90.8, "qualifier": ""},
            {"ISO3": "KEN", "indicatorId": "CR.MOD.1", "year": 2025, "value": 88.4, "qualifier": ""},
            {"ISO3": "KEN", "indicatorId": "READ.PRIMARY", "year": 2023, "value": 25.5, "qualifier": ""},
            {"ISO3": "RWA", "indicatorId": "SCHBSP.1.WELEC", "year": 2025, "value": 92.0, "qualifier": ""},
            {"ISO3": "RWA", "indicatorId": "CR.1", "year": 2025, "value": 57.8, "qualifier": ""},
            {"ISO3": "RWA", "indicatorId": "CR.MOD.1", "year": 2025, "value": 71.9, "qualifier": ""},
        ]
    ).to_csv(uis_csv, index=False)

    unicef_csv = tmp_path / "unicef.csv"
    pd.DataFrame(
        [
            {"REF_AREA": "GHA", "INDICATOR": "ED_FLS_READ", "SEX": "_T", "TIME_PERIOD": 2018, "OBS_VALUE": 21.3},
        ]
    ).to_csv(unicef_csv, index=False)

    acad_json = tmp_path / "academic.json"
    acad_json.write_text(json.dumps({}), encoding="utf-8")

    profiles_csv = tmp_path / "profiles.csv"
    pd.DataFrame(
        [
            {"iso3": "KEN", "country": "Kenya", "region": "SSA", "IQ.SPI.OVRL": 73.36},
            {"iso3": "RWA", "country": "Rwanda", "region": "SSA", "IQ.SPI.OVRL": 75.0},
        ]
    ).to_csv(profiles_csv, index=False)

    bundle = p6.compile_pillar6_gaps(
        uis_path=uis_csv,
        unicef_path=unicef_csv,
        academic_path=acad_json,
        profiles_path=profiles_csv,
        reference_year=2026,
        recent_learning_cutoff=2020,
    )
    by_iso = {r["iso3"]: r for r in bundle["countries"]}

    assert by_iso["KEN"]["has_recent_learning_data"] is True
    assert by_iso["KEN"]["completion_vs_learning_gap_pp"] == 65.3
    assert by_iso["KEN"]["data_architecture_tier"] == "Complete (Infra + Completion + Recent Learning)"

    assert by_iso["RWA"]["has_recent_learning_data"] is False
    assert by_iso["RWA"]["cr1_survey_vs_model_gap_pp"] == -14.1
    assert by_iso["RWA"]["data_architecture_tier"] == "Completion Without Recent Learning (Blind Spot)"


def test_write_outputs_creates_csv_json_and_js(tmp_path: Path):
    bundle = {
        "summary": {"total_countries": 1},
        "focus_countries": [],
        "countries": [{"iso3": "KEN", "country": "Kenya"}],
    }
    p6.write_outputs(bundle, tmp_path)
    assert (tmp_path / "pillar6_access_completion_learning_gaps.csv").exists()
    assert (tmp_path / "pillar6_access_completion_learning_gaps.json").exists()
    js_text = (tmp_path / "pillar6_data_gaps.js").read_text(encoding="utf-8")
    assert js_text.startswith("window.PILLAR6_DATA_GAPS = ")
