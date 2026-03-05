from __future__ import annotations

import pytest
import aiosqlite

from models import HealthReport
from storage import init_db, save_to_db


@pytest.mark.asyncio
class TestStorage:
    async def test_init_db_creates_table(self, tmp_path):
        db_path = tmp_path / "test.db"
        await init_db(db_path)
        async with aiosqlite.connect(str(db_path)) as db:
            cursor = await db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='health_checks'"
            )
            row = await cursor.fetchone()
        assert row is not None
        assert row[0] == "health_checks"

    async def test_save_to_db(self, tmp_path, sample_report_failed):
        db_path = tmp_path / "test.db"
        await init_db(db_path)
        await save_to_db(sample_report_failed, db_path)

        async with aiosqlite.connect(str(db_path)) as db:
            cursor = await db.execute("SELECT checked_at, total, ok, failed, raw_json FROM health_checks")
            row = await cursor.fetchone()
        assert row is not None
        assert row[1] == 2  # total
        assert row[2] == 1  # ok
        assert row[3] == 1  # failed

    async def test_multiple_saves(self, tmp_path, sample_report_ok, sample_report_failed):
        db_path = tmp_path / "test.db"
        await init_db(db_path)
        await save_to_db(sample_report_ok, db_path)
        await save_to_db(sample_report_failed, db_path)

        async with aiosqlite.connect(str(db_path)) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM health_checks")
            row = await cursor.fetchone()
        assert row[0] == 2

    async def test_init_db_idempotent(self, tmp_path):
        db_path = tmp_path / "test.db"
        await init_db(db_path)
        await init_db(db_path)  # should not raise
        async with aiosqlite.connect(str(db_path)) as db:
            cursor = await db.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='health_checks'"
            )
            row = await cursor.fetchone()
        assert row[0] == 1

    async def test_raw_json_roundtrip(self, tmp_path, sample_report_failed):
        db_path = tmp_path / "test.db"
        await init_db(db_path)
        await save_to_db(sample_report_failed, db_path)

        async with aiosqlite.connect(str(db_path)) as db:
            cursor = await db.execute("SELECT raw_json FROM health_checks")
            row = await cursor.fetchone()
        restored = HealthReport.model_validate_json(row[0])
        assert restored.summary.total == sample_report_failed.summary.total
        assert restored.summary.failed == sample_report_failed.summary.failed
        assert len(restored.results) == len(sample_report_failed.results)
