from __future__ import annotations

import logging
import os

import httpx

from models import HealthReport

logger = logging.getLogger(__name__)


def format_alert_message(report: HealthReport) -> str:
    checked_at = report.checked_at.strftime("%Y-%m-%d %H:%M:%S")

    if report.summary.failed > 0:
        lines = [
            "\U0001f6a8 Health Check Alert",
            f"\u041f\u0435\u0440\u0435\u0432\u0456\u0440\u043a\u0430: {checked_at}",
            f"\u0415\u043d\u0434\u043f\u043e\u0456\u043d\u0442\u0456\u0432 \u0437 \u043f\u043e\u043c\u0438\u043b\u043a\u043e\u044e: {report.summary.failed} \u0456\u0437 {report.summary.total}",
            "",
        ]
        for r in report.results:
            if r.status == "failed":
                lines.append(f"\u274c {r.name}")
                lines.append(f"   URL: {r.url}")
                lines.append(f"   \u041f\u043e\u043c\u0438\u043b\u043a\u0430: {r.error}")
                if r.response_time_ms is not None:
                    lines.append(f"   \u0427\u0430\u0441 \u0432\u0456\u0434\u043f\u043e\u0432\u0456\u0434\u0456: {r.response_time_ms}ms")
        return "\n".join(lines)

    return f"\u2705 Health Check OK \u2014 \u0432\u0441\u0456 {report.summary.total} \u0435\u043d\u0434\u043f\u043e\u0456\u043d\u0442\u0438 \u0434\u043e\u0441\u0442\u0443\u043f\u043d\u0456 ({checked_at})"


async def send_slack_alert(report: HealthReport) -> None:
    message = format_alert_message(report)
    webhook_url = os.environ.get("SLACK_WEBHOOK_URL", "").strip()

    if not webhook_url:
        logger.warning("SLACK_WEBHOOK_URL not set, printing alert to console")
        print(message)
        return

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(webhook_url, json={"text": message}, timeout=10)
            if response.status_code != 200:
                logger.error("Slack webhook returned %d: %s", response.status_code, response.text)
            else:
                logger.info("Slack alert sent successfully")
    except Exception as exc:
        logger.error("Failed to send Slack alert: %s", exc)
