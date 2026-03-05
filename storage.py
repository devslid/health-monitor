from __future__ import annotations

import logging
from pathlib import Path

import aiosqlite

from models import HealthReport

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = "health_history.db"


async def init_db(db_path: str | Path = DEFAULT_DB_PATH) -> None:
    async with aiosqlite.connect(str(db_path)) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS health_checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                checked_at TEXT NOT NULL,
                total INTEGER NOT NULL,
                ok INTEGER NOT NULL,
                failed INTEGER NOT NULL,
                raw_json TEXT NOT NULL
            )
            """
        )
        await db.commit()
    logger.info("Database initialized at %s", db_path)


async def save_to_db(report: HealthReport, db_path: str | Path = DEFAULT_DB_PATH) -> None:
    async with aiosqlite.connect(str(db_path)) as db:
        await db.execute(
            """
            INSERT INTO health_checks (checked_at, total, ok, failed, raw_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                report.checked_at.isoformat(),
                report.summary.total,
                report.summary.ok,
                report.summary.failed,
                report.model_dump_json(),
            ),
        )
        await db.commit()
    logger.info("Health check saved to database")
