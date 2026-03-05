"""
End-to-end test: runs monitor.py as a subprocess with real HTTP requests.
Validates all outputs: health_report.json, SQLite, console output, exit code.

Requires network access to jsonplaceholder.typicode.com.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import aiosqlite
import pytest

from models import HealthReport

PROJECT_ROOT = Path(__file__).parent.parent
PYTHON = sys.executable


@pytest.fixture
def e2e_workdir(tmp_path):
    """Copy project files to a temp directory for isolated e2e run."""
    for filename in ["monitor.py", "checker.py", "notifier.py", "storage.py", "models.py", "endpoints.json"]:
        shutil.copy(PROJECT_ROOT / filename, tmp_path / filename)
    return tmp_path


@pytest.mark.network
class TestE2E:
    def test_full_run_with_real_api(self, e2e_workdir):
        """Run monitor.py against real jsonplaceholder API and verify all outputs."""
        env = os.environ.copy()
        env.pop("SLACK_WEBHOOK_URL", None)

        result = subprocess.run(
            [PYTHON, "monitor.py"],
            cwd=str(e2e_workdir),
            capture_output=True,
            text=True,
            timeout=30,
            env=env,
        )

        # 1. Exit code = 1 (Broken API returns 404)
        assert result.returncode == 1, f"Expected exit code 1, got {result.returncode}\nstderr: {result.stderr}"

        # 2. health_report.json exists and is valid
        report_path = e2e_workdir / "health_report.json"
        assert report_path.exists(), "health_report.json not created"
        report = HealthReport.model_validate_json(report_path.read_text(encoding="utf-8"))

        assert report.summary.total == 4
        assert report.summary.ok == 3
        assert report.summary.failed == 1
        assert report.checked_at is not None

        # 3. Check individual results
        names = {r.name: r for r in report.results}
        assert "Users API" in names
        assert "Broken API" in names

        assert names["Users API"].status == "ok"
        assert names["Users API"].http_code == 200
        assert names["Users API"].response_time_ms > 0

        assert names["Broken API"].status == "failed"
        assert names["Broken API"].http_code == 404
        assert "Expected status 200, got 404" in names["Broken API"].error

        # 4. All URLs match originals (no trailing slash)
        assert names["Users API"].url == "https://jsonplaceholder.typicode.com/users"
        assert names["Broken API"].url == "https://jsonplaceholder.typicode.com/nonexistent"

        # 5. Console output contains Slack alert
        stdout = result.stdout
        assert "\U0001f6a8" in stdout, "Missing red alert emoji in output"
        assert "Broken API" in stdout
        assert "Expected status 200, got 404" in stdout

        # 6. Logging output in stderr
        stderr = result.stderr
        assert "Running health check for 4 endpoints" in stderr
        assert "Health check complete: 3 ok, 1 failed out of 4" in stderr
        assert "SLACK_WEBHOOK_URL not set" in stderr

    @pytest.mark.asyncio
    async def test_sqlite_after_run(self, e2e_workdir):
        """Run monitor.py then verify SQLite database content."""
        env = os.environ.copy()
        env.pop("SLACK_WEBHOOK_URL", None)

        subprocess.run(
            [PYTHON, "monitor.py"],
            cwd=str(e2e_workdir),
            capture_output=True,
            timeout=30,
            env=env,
        )

        db_path = e2e_workdir / "health_history.db"
        assert db_path.exists(), "SQLite database not created"

        async with aiosqlite.connect(str(db_path)) as db:
            cursor = await db.execute("SELECT checked_at, total, ok, failed, raw_json FROM health_checks")
            row = await cursor.fetchone()

        assert row is not None, "No records in health_checks table"
        assert row[1] == 4   # total
        assert row[2] == 3   # ok
        assert row[3] == 1   # failed

        # raw_json is a valid HealthReport
        restored = HealthReport.model_validate_json(row[4])
        assert restored.summary.total == 4
