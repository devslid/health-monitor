from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

from checker import run_health_check, save_report
from models import HealthReport, load_endpoints
from notifier import send_slack_alert
from storage import init_db, save_to_db

logger = logging.getLogger("monitor")

ENDPOINTS_PATH = Path(__file__).parent / "endpoints.json"
REPORT_PATH = Path(__file__).parent / "health_report.json"
DB_PATH = Path(__file__).parent / "health_history.db"


async def main() -> HealthReport:
    load_dotenv()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    logger.info("Loading endpoints from %s", ENDPOINTS_PATH)
    endpoints = load_endpoints(ENDPOINTS_PATH)

    logger.info("Running health check for %d endpoints", len(endpoints))
    report = await run_health_check(endpoints)

    save_report(report, REPORT_PATH)

    try:
        await init_db(DB_PATH)
        await save_to_db(report, DB_PATH)
    except Exception as exc:
        logger.error("Failed to save to SQLite: %s", exc)

    await send_slack_alert(report)

    logger.info(
        "Health check complete: %d ok, %d failed out of %d",
        report.summary.ok,
        report.summary.failed,
        report.summary.total,
    )

    return report


if __name__ == "__main__":
    report = asyncio.run(main())
    if report.summary.failed > 0:
        sys.exit(1)
