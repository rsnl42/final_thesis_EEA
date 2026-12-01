import json
import threading
import urllib.error
import urllib.request
from unittest.mock import patch

import serve_dashboard as server


def test_world_bank_empty_sample_is_unknown_not_no_data():
    with patch.object(server, "_http_json", return_value=[{"page": 1}, [{"value": None}]]):
        result = server._probe_world_bank("BFA")

    assert result["status"] == "unknown"
    assert "other WDI indicators may still exist" in result["detail"]


def test_dhs_no_matching_indicator_rows_is_no_data():
    payloads = [
        {"Data": [{"ISO3_CountryCode": "BFA", "DHS_CountryCode": "BF"}]},
        {"Total": 0, "Data": []},
        {"Total": 0, "Data": []},
    ]
    with patch.object(server, "_http_json", side_effect=payloads):
        result = server._probe_dhs("BFA")

    assert result["status"] == "no_data"


def test_dhs_data_rows_are_available():
    payloads = [
        {"Data": [{"ISO3_CountryCode": "BFA", "DHS_CountryCode": "BF"}]},
        {"Total": 1, "Data": [{"IndicatorId": "HC_ELEC_H_ELC"}]},
    ]
    with patch.object(server, "_http_json", side_effect=payloads):
        result = server._probe_dhs("BFA")

    assert result["status"] == "available"


def test_dhs_checks_background_when_national_has_no_rows():
    payloads = [
        {"Data": [{"ISO3_CountryCode": "BFA", "DHS_CountryCode": "BF"}]},
        {"Total": 0, "Data": []},
        {"Total": 1, "Data": [{"IndicatorId": "HC_ELEC_H_ELC"}]},
    ]
    with patch.object(server, "_http_json", side_effect=payloads):
        result = server._probe_dhs("BFA")

    assert result["status"] == "available"


def test_mlab_estimate_uses_latest_configured_months_and_slices():
    config = json.loads(
        (server.ROOT / "scripts" / "indicators_config.json").read_text(encoding="utf-8")
    )
    slices = config["mlab"]["slices"]
    history = config["mlab"]["history_months"]
    files = {}
    year, month = 2020, 1
    for _ in range(history):
        start = f"{year:04d}{month:02d}01T000000Z"
        end = f"{year:04d}{month:02d}28T235959Z"
        for slice_name in slices:
            path = f"cache/v1/{start}/{end}/{slice_name}/data.parquet"
            files[path] = {"size": 1024}
        month += 1
        if month == 13:
            year += 1
            month = 1

    with patch.object(server, "_http_json", return_value={"files": files}):
        result = server._probe_mlab("UGA")

    assert result["status"] == "unknown"
    assert result["download_bytes"] == history * len(slices) * 1024


def test_mlab_manifest_failure_is_reported_as_unknown():
    with patch.object(server, "_http_json", side_effect=OSError("offline")):
        result = server._probe_mlab("UGA")

    assert result["status"] == "unknown"
    assert "manifest check failed" in result["detail"]


def test_download_size_warning_only_marks_sources_over_threshold():
    warnings = server._download_size_warnings({
        "unicef": {"download_bytes": server.DOWNLOAD_SIZE_WARNING_BYTES - 1},
        "mlab": {
            "download_bytes": server.DOWNLOAD_SIZE_WARNING_BYTES * 2,
            "history_months": 36,
            "slice_count": 3,
        },
    })

    assert len(warnings) == 1
    assert warnings[0].startswith("M-Lab NDT:")
    assert "global Parquet files are scanned for each new country" in warnings[0]
    assert "only matching country rows are retained" in warnings[0]


def test_unknown_download_size_does_not_create_big_download_warning():
    assert server._download_size_warnings({
        "unicef": {"download_bytes": None},
        "mlab": {"download_bytes": None},
    }) == []


def test_preflight_endpoint_validates_iso3_and_returns_results():
    httpd = server.http.server.ThreadingHTTPServer(("127.0.0.1", 0), server.ObservatoryHandler)
    thread = threading.Thread(target=httpd.serve_forever)
    thread.start()
    base_url = f"http://127.0.0.1:{httpd.server_port}"
    try:
        expected = {"iso3": "UGA", "sources": {"wb": {"status": "available"}}}
        with patch.object(server, "build_country_preflight", return_value=expected):
            with urllib.request.urlopen(f"{base_url}/api/preflight?iso3=UGA") as response:
                assert json.loads(response.read()) == expected

            try:
                urllib.request.urlopen(f"{base_url}/api/preflight?iso3=UG")
                raise AssertionError("Invalid ISO3 should return HTTP 400")
            except urllib.error.HTTPError as error:
                assert error.code == 400
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join()
