import csv
import json
import threading
import urllib.request
from pathlib import Path
from unittest.mock import patch

import serve_dashboard as server


def _write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def test_custom_country_profiles_normalize_local_source_values(tmp_path):
    root = tmp_path
    custom = root / "data" / "custom_countries" / "BFA"
    boundaries = root / "data" / "maps" / "boundaries"
    custom.mkdir(parents=True)
    (root / "data" / "downloaded_countries.json").write_text(
        json.dumps({
            "countries": {
                "BFA": {
                    "name": "Burkina Faso",
                    "downloaded_at": "2025-01-02T03:04:05Z",
                    "status": "partial",
                    "failures": [{"id": "unicef", "error": "No rows"}],
                }
            }
        }),
        encoding="utf-8",
    )
    _write_csv(
        custom / "wb" / "wb_latest.csv",
        ["iso3", "country", "theme", "indicator", "year", "value"],
        [["BFA", "Burkina Faso", "connectivity", "IT.NET.USER.ZS", "2024", "28.25"]],
    )
    _write_csv(
        custom / "uis" / "uis_latest.csv",
        ["ISO3", "indicatorId", "measure", "year", "value"],
        [["BFA", "PTRHC.1", "pupil_teacher_ratio_primary", "2025", "35.2"]],
    )
    (custom / "dhs" / "dhs_access_latest_urban_rural.json").parent.mkdir(parents=True)
    (custom / "dhs" / "dhs_access_latest_urban_rural.json").write_text(
        json.dumps([{
            "CountryName": "Burkina Faso",
            "SurveyYear": 2021,
            "measure": "electricity",
            "Total": 23.6,
            "Urban": 54.5,
            "Rural": 7.5,
        }]),
        encoding="utf-8",
    )
    _write_csv(
        custom / "imf" / "imf_cofog_shares.csv",
        ["country_iso3", "year", "group", "level", "TYPE_OF_TRANSFORMATION", "value", "share_of_total_pct"],
        [
            ["BFA", "2024", "education", "aggregate", "POGDP_PT", "5.2", "20.1"],
            ["BFA", "2022", "education", "aggregate", "POGDP_PT", "4.0", "18.1"],
        ],
    )
    _write_csv(
        custom / "iati" / "iati_funding_by_year.csv",
        ["country_iso2", "year", "group", "tx_type", "currency", "value"],
        [["BF", "2024", "education", "disbursement", "USD", "1234.5"]],
    )
    _write_csv(
        custom / "mlab" / "mlab" / "downloads_by_country.csv",
        ["period", "download_p50", "latency_p50", "sample_count"],
        [["2024-12", "5.1", "80.2", "3000"]],
    )
    _write_csv(
        custom / "unicef" / "unicef_EDUCATION_FLS.csv",
        ["REF_AREA", "INDICATOR", "TIME_PERIOD", "OBS_VALUE"],
        [],
    )
    boundaries.mkdir(parents=True)
    (boundaries / "BFA_ADM1.geojson").write_text("{}", encoding="utf-8")

    with patch.object(server, "ROOT", root), patch.object(
        server, "MANIFEST_PATH", root / "data" / "downloaded_countries.json"
    ):
        profiles = server.build_custom_country_profiles()

    profile = profiles["BFA"]
    assert profile["name"] == "Burkina Faso"
    assert profile["metrics"]["IT.NET.USER.ZS"]["value"] == 28.25
    assert profile["metrics"]["PTRHC.1"]["value"] == 35.2
    assert profile["metrics"]["imf_education_pct_budget"]["value"] == 20.1
    assert profile["metrics"]["mlab_download_median_mbps"]["value"] == 5.1
    assert any(value["source"] == "DHS Program" for value in profile["values"])
    assert any(value["source"] == "IATI Aid Datastore" for value in profile["values"])
    assert profile["source_coverage"]["unicef"]["status"] == "no_data"
    assert profile["source_coverage"]["boundaries"]["status"] == "available"


def test_custom_country_profiles_endpoint_returns_local_profiles():
    httpd = server.http.server.ThreadingHTTPServer(("127.0.0.1", 0), server.ObservatoryHandler)
    thread = threading.Thread(target=httpd.serve_forever)
    thread.start()
    base_url = f"http://127.0.0.1:{httpd.server_port}"
    expected = {"BFA": {"iso3": "BFA", "values": []}}
    try:
        with patch.object(server, "build_custom_country_profiles", return_value=expected):
            with urllib.request.urlopen(f"{base_url}/api/custom-countries") as response:
                assert json.loads(response.read()) == {"countries": expected}
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join()
