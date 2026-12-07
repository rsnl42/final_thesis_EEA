import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import coverage_report as cr


def _write_schools(path: Path) -> None:
    df = pd.DataFrame(
        [
            {
                "country": "KE",
                "osm_id": 1,
                "ookla_matched": True,
                "fixed_avg_d_mbps": 10.0,
                "mobile_avg_d_mbps": pd.NA,
                "isced_level": "1",
                "internet_access": pd.NA,
            },
            {
                "country": "KE",
                "osm_id": 2,
                "ookla_matched": False,
                "fixed_avg_d_mbps": pd.NA,
                "mobile_avg_d_mbps": pd.NA,
                "isced_level": pd.NA,
                "internet_access": "yes",
            },
            {
                "country": "NG",
                "osm_id": 3,
                "ookla_matched": True,
                "fixed_avg_d_mbps": pd.NA,
                "mobile_avg_d_mbps": 5.0,
                "isced_level": pd.NA,
                "internet_access": pd.NA,
            },
        ]
    )
    df.to_csv(path, index=False)


def test_coverage_report_creates_template_when_missing(tmp_path: Path):
    schools = tmp_path / "schools.csv"
    ref = tmp_path / "ref.csv"
    out = tmp_path / "out.csv"
    _write_schools(schools)

    report = cr.generate_report(schools, ref, out)
    assert ref.exists()
    assert out.exists()
    assert list(report.columns) == cr.REPORT_COLUMNS
    assert (report["notes"] == "no reference count").all()


def test_coverage_report_iso3_normalization_and_notes(tmp_path: Path):
    schools = tmp_path / "schools.csv"
    ref = tmp_path / "ref.csv"
    out = tmp_path / "out.csv"
    uis = tmp_path / "uis.csv"
    uis_out = tmp_path / "uis_avail.csv"
    _write_schools(schools)

    # Mix ISO3 (KEN) and ISO2 (NG), with zero guard for NG
    pd.DataFrame(
        [
            {"country": "KEN", "year": 2022, "level": "all", "schools": 1, "source_url": "https://example.org"},
            {"country": "NG", "year": 2022, "level": "all", "schools": 0, "source_url": "https://example.org"},
        ]
    ).to_csv(ref, index=False)

    pd.DataFrame(
        [
            {"ISO3": "KEN", "indicatorId": "SCHBSP.1.WELEC", "year": 2023, "value": 80.0},
            {"ISO3": "KEN", "indicatorId": "SCHBSP.1.WINTERN", "year": 2021, "value": 20.0},
        ]
    ).to_csv(uis, index=False)

    report = cr.generate_report(schools, ref, out, uis_path=uis, uis_out_path=uis_out)
    ke = report.loc[report["country"] == "KE"].iloc[0]
    ng = report.loc[report["country"] == "NG"].iloc[0]

    assert ke["osm_schools"] == 2
    assert ke["ookla_fixed_matched_pct"] == 50.0
    assert ke["ookla_mobile_matched_pct"] == 0.0
    assert ke["osm_coverage_pct"] == 200.0
    assert "OSM > official" in ke["notes"]
    assert ke["uis_infra_count"] == 2
    assert ke["uis_infra_latest_year"] == 2023

    assert pd.isna(ng["osm_coverage_pct"])
    assert "invalid official_schools" in ng["notes"]
    assert ng["uis_infra_count"] == 0
    assert uis_out.exists()
