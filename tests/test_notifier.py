from __future__ import annotations

import json
import os

import httpx
import pytest
import respx

from notifier import format_alert_message, send_slack_alert


class TestFormatAlertMessage:
    def test_failed_alert_format(self, sample_report_failed):
        msg = format_alert_message(sample_report_failed)
        assert "\U0001f6a8" in msg
        assert "Health Check Alert" in msg
        assert "\u041f\u0435\u0440\u0435\u0432\u0456\u0440\u043a\u0430:" in msg
        assert "2026-03-04 10:00:00" in msg
        assert "1 \u0456\u0437 2" in msg
        assert "\u274c Broken API" in msg
        assert "https://example.com/broken" in msg
        assert "Expected status 200, got 404" in msg
        assert "289ms" in msg

    def test_ok_message_format(self, sample_report_ok):
        msg = format_alert_message(sample_report_ok)
        assert "\u2705" in msg
        assert "Health Check OK" in msg
        assert "\u0432\u0441\u0456 2 \u0435\u043d\u0434\u043f\u043e\u0456\u043d\u0442\u0438 \u0434\u043e\u0441\u0442\u0443\u043f\u043d\u0456" in msg
        assert "2026-03-04 10:00:00" in msg

    def test_failed_without_response_time(self, sample_report_failed):
        sample_report_failed.results[1].response_time_ms = None
        msg = format_alert_message(sample_report_failed)
        assert "\u0427\u0430\u0441 \u0432\u0456\u0434\u043f\u043e\u0432\u0456\u0434\u0456" not in msg


@pytest.mark.asyncio
class TestSendSlackAlert:
    async def test_fallback_to_console(self, sample_report_failed, capsys, monkeypatch):
        monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
        await send_slack_alert(sample_report_failed)
        captured = capsys.readouterr()
        assert "\U0001f6a8" in captured.out
        assert "Broken API" in captured.out

    @respx.mock
    async def test_sends_to_webhook(self, sample_report_failed, monkeypatch):
        monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.com/test")
        route = respx.post("https://hooks.slack.com/test").mock(return_value=httpx.Response(200))
        await send_slack_alert(sample_report_failed)
        assert route.called
        request_body = route.calls[0].request
        payload = json.loads(request_body.content)
        assert "text" in payload
        assert "Health Check Alert" in payload["text"]

    @respx.mock
    async def test_webhook_error_does_not_raise(self, sample_report_failed, monkeypatch):
        monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.com/test")
        respx.post("https://hooks.slack.com/test").mock(return_value=httpx.Response(500))
        # Should not raise
        await send_slack_alert(sample_report_failed)

    @respx.mock
    async def test_webhook_connection_error_does_not_raise(self, sample_report_failed, monkeypatch):
        monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.com/test")
        respx.post("https://hooks.slack.com/test").mock(side_effect=httpx.ConnectError("refused"))
        # Should not raise
        await send_slack_alert(sample_report_failed)

    async def test_empty_webhook_url_falls_back(self, sample_report_ok, capsys, monkeypatch):
        monkeypatch.setenv("SLACK_WEBHOOK_URL", "  ")
        await send_slack_alert(sample_report_ok)
        captured = capsys.readouterr()
        assert "\u2705" in captured.out
