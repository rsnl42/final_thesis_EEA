import json
import threading
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import serve_dashboard as server


def test_update_options_use_source_dates_and_country_specific_history(tmp_path):
    root = tmp_path
    (root / "data" / "uis").mkdir(parents=True)
    (root / "data" / "uis" / "uis_meta.json").write_text(
        json.dumps({"retrieved_utc": "2026-11-29T22:11:16Z"}), encoding="utf-8"
    )
    manifest_path = root / "data" / "downloaded_countries.json"
    manifest_path.write_text(
        json.dumps({
            "countries": {
                "BFA": {
                    "name": "Burkina Faso",
                    "downloaded_at": "2026-11-29T22:00:00Z",
                    "source_fetches": {
                        "uis": {"fetched_at": "2026-11-30T12:00:00Z"}
                    },
                }
            }
        }),
        encoding="utf-8",
    )
    with patch.object(server, "ROOT", root), patch.object(
        server, "MANIFEST_PATH", manifest_path
    ), patch.object(server, "SOURCE_FETCH_MANIFEST_PATH", root / "data" / "source_fetch_manifest.json"):
        options = server.build_update_options()

    assert options["pilot"]["uis"]["last_fetched"] == "2026-11-29T22:11:16Z"
    assert options["countries"]["BFA"]["sources"]["uis"] == "2026-11-30T12:00:00Z"
    assert options["countries"]["BFA"]["sources"]["dhs"] is None


def test_pilot_source_steps_preserve_sub_saharan_coverage():
    assert "--ssa" in server._pilot_update_step("dhs")["cmd"]
    assert "--all-ssa" in server._pilot_update_step("imf")["cmd"]
    assert "--all-ssa" in server._pilot_update_step("iati")["cmd"]
    assert [step["name"] for step in server._pilot_update_step("uis")["post_commands"]] == [
        "Rebuild historical trends bundle",
        "Rebuild macro-fiscal bundle",
    ]


def test_latest_country_fetch_includes_successful_source_refreshes():
    entry = {
        "status": "partial",
        "downloaded_at": "2026-11-29T10:00:00Z",
        "source_fetches": {
            "uis": {"fetched_at": "2026-11-30T10:00:00Z"},
            "dhs": {"status": "failed", "last_attempt_at": "2026-12-01T10:00:00Z"},
        },
    }

    assert server._latest_country_fetch(entry) == "2026-11-30T10:00:00Z"


def test_failed_staged_refresh_keeps_active_data(tmp_path):
    target = tmp_path / "source"
    target.mkdir()
    (target / "data.csv").write_text("old", encoding="utf-8")
    step = {
        "target": target,
        "cmd": ["fetcher", "--out", str(target)],
        "name": "Test source",
    }

    with patch.object(
        server.subprocess,
        "run",
        return_value=SimpleNamespace(returncode=1, stderr="network error", stdout=""),
    ):
        success, detail = server._run_staged_step(step, "job123")

    assert not success
    assert "network error" in detail
    assert (target / "data.csv").read_text(encoding="utf-8") == "old"
    assert not (target.parent / ".source.update-job123").exists()


def test_successful_staged_refresh_replaces_active_data(tmp_path):
    target = tmp_path / "source"
    target.mkdir()
    (target / "data.csv").write_text("old", encoding="utf-8")
    step = {
        "target": target,
        "cmd": ["fetcher", "--out", str(target)],
        "name": "Test source",
    }

    def write_new_data(command, **_kwargs):
        stage = Path(command[-1])
        (stage / "data.csv").write_text("new", encoding="utf-8")
        return SimpleNamespace(returncode=0, stderr="", stdout="")

    with patch.object(server.subprocess, "run", side_effect=write_new_data):
        success, detail = server._run_staged_step(step, "job456")

    assert success
    assert "replaced" in detail
    assert (target / "data.csv").read_text(encoding="utf-8") == "new"
    assert not (target.parent / ".source.backup-job456").exists()


def test_update_options_endpoint_and_invalid_source_request():
    httpd = server.http.server.ThreadingHTTPServer(("127.0.0.1", 0), server.ObservatoryHandler)
    thread = threading.Thread(target=httpd.serve_forever)
    thread.start()
    base_url = f"http://127.0.0.1:{httpd.server_port}"
    expected = {"pilot": {"uis": {"name": "UNESCO UIS"}}, "countries": {}}
    try:
        with patch.object(server, "build_update_options", return_value=expected):
            with urllib.request.urlopen(f"{base_url}/api/update-options") as response:
                assert json.loads(response.read()) == expected

        request = urllib.request.Request(
            f"{base_url}/api/update-data",
            data=json.dumps({"scope": "pilot", "source": "../outside"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(request)
            raise AssertionError("Invalid source should return HTTP 400")
        except urllib.error.HTTPError as error:
            assert error.code == 400
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join()


def test_preflight_allows_only_configured_origin():
    httpd = server.http.server.ThreadingHTTPServer(("127.0.0.1", 0), server.ObservatoryHandler)
    thread = threading.Thread(target=httpd.serve_forever)
    thread.start()
    base_url = f"http://127.0.0.1:{httpd.server_port}"
    headers = {
        "Origin": "https://rsnl42.github.io",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
        "Access-Control-Request-Private-Network": "true",
    }
    try:
        with patch.object(server, "ALLOWED_ORIGINS", {"https://rsnl42.github.io"}):
            allowed = urllib.request.Request(
                base_url, headers=headers, method="OPTIONS"
            )
            with urllib.request.urlopen(allowed) as response:
                assert response.status == 204
                assert response.headers["Access-Control-Allow-Origin"] == "https://rsnl42.github.io"
                assert response.headers["Access-Control-Allow-Private-Network"] == "true"

            rejected = urllib.request.Request(
                base_url,
                headers={**headers, "Origin": "https://attacker.example"},
                method="OPTIONS",
            )
            try:
                urllib.request.urlopen(rejected)
                raise AssertionError("Unconfigured origin should be rejected")
            except urllib.error.HTTPError as error:
                assert error.code == 403
                assert "Access-Control-Allow-Origin" not in error.headers

            forged_post = urllib.request.Request(
                f"{base_url}/api/update-data",
                data=json.dumps({"scope": "pilot", "source": "dhs"}).encode(),
                headers={
                    "Origin": "https://attacker.example",
                    "Content-Type": "text/plain",
                },
                method="POST",
            )
            try:
                urllib.request.urlopen(forged_post)
                raise AssertionError("Cross-origin simple POST should be rejected")
            except urllib.error.HTTPError as error:
                assert error.code == 403
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join()
