from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx

from checker import run_health_check, save_report
from models import EndpointConfig, HealthReport, load_endpoints
from notifier import format_alert_message, send_slack_alert
from storage import init_db, save_to_db


def _make_endpoints(count_ok: int, count_failed: int) -> list[EndpointConfig]:
    endpoints = []
    for i in range(count_ok):
        endpoints.append(EndpointConfig(name=f"OK {i}", url=f"https://test.com/ok/{i}", expected_status=200))
    for i in range(count_failed):
        endpoints.append(EndpointConfig(name=f"Fail {i}", url=f"https://test.com/fail/{i}", expected_status=200))
    return endpoints


@pytest.mark.asyncio
class TestIntegrationFlow:
    @respx.mock
    async def test_happy_path_all_ok(self, tmp_path, capsys, monkeypatch):
        monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
        endpoints = _make_endpoints(3, 0)
        for i in range(3):
            respx.get(f"https://test.com/ok/{i}").mock(return_value=httpx.Response(200))

        report = await run_health_check(endpoints)
        assert report.summary.total == 3
        assert report.summary.ok == 3
        assert report.summary.failed == 0

        # Save report
        report_path = tmp_path / "report.json"
        save_report(report, report_path)
        assert report_path.exists()
        restored = HealthReport.model_validate_json(report_path.read_text())
        assert restored.summary.ok == 3

        # Slack fallback
        await send_slack_alert(report)
        captured = capsys.readouterr()
        assert "\u2705" in captured.out

        # SQLite
        db_path = tmp_path / "test.db"
        await init_db(db_path)
        await save_to_db(report, db_path)

    @respx.mock
    async def test_with_failures(self, tmp_path, capsys, monkeypatch):
        monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
        endpoints = _make_endpoints(3, 1)
        for i in range(3):
            respx.get(f"https://test.com/ok/{i}").mock(return_value=httpx.Response(200))
        respx.get("https://test.com/fail/0").mock(return_value=httpx.Response(404))

        report = await run_health_check(endpoints)
        assert report.summary.total == 4
        assert report.summary.ok == 3
        assert report.summary.failed == 1

        # Report JSON
        report_path = tmp_path / "report.json"
        save_report(report, report_path)
        data = json.loads(report_path.read_text())
        assert data["summary"]["failed"] == 1
        failed_results = [r for r in data["results"] if r["status"] == "failed"]
        assert len(failed_results) == 1
        assert "Expected status 200, got 404" in failed_results[0]["error"]

        # Slack alert
        await send_slack_alert(report)
        captured = capsys.readouterr()
        assert "\U0001f6a8" in captured.out
        assert "Fail 0" in captured.out

    @respx.mock
    async def test_all_failed(self, tmp_path, capsys, monkeypatch):
        monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
        endpoints = _make_endpoints(0, 4)
        for i in range(4):
            respx.get(f"https://test.com/fail/{i}").mock(return_value=httpx.Response(500))

        report = await run_health_check(endpoints)
        assert report.summary.total == 4
        assert report.summary.ok == 0
        assert report.summary.failed == 4

        await send_slack_alert(report)
        captured = capsys.readouterr()
        assert "\U0001f6a8" in captured.out
        assert "4 \u0456\u0437 4" in captured.out

    @respx.mock
    async def test_report_json_roundtrip(self, tmp_path):
        endpoints = [EndpointConfig(name="Test", url="https://test.com/rt", expected_status=200)]
        respx.get("https://test.com/rt").mock(return_value=httpx.Response(200))

        report = await run_health_check(endpoints)
        report_path = tmp_path / "report.json"
        save_report(report, report_path)

        raw = report_path.read_text(encoding="utf-8")
        restored = HealthReport.model_validate_json(raw)
        assert restored.summary.total == report.summary.total
        assert restored.results[0].name == report.results[0].name
        assert restored.results[0].status == report.results[0].status

    def test_load_real_endpoints_file(self):
        endpoints = load_endpoints(Path(__file__).parent.parent / "endpoints.json")
        assert len(endpoints) == 4
        names = [ep.name for ep in endpoints]
        assert "Users API" in names
        assert "Broken API" in names
