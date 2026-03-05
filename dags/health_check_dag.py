"""
Airflow DAG for periodic health check monitoring.

Schedule: every 15 minutes.
On failure (any endpoint down) the task raises an exception,
so Airflow can trigger its own alerting (email, Slack, etc.).
"""
from __future__ import annotations

import asyncio
import sys
from datetime import timedelta
from pathlib import Path

from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.utils.dates import days_ago

# Add project root to path so we can import our modules
PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

default_args = {
    "owner": "airflow",
    "retries": 1,
    "retry_delay": timedelta(minutes=2),
}


def _run_async(coro):
    """Run async coroutine safely, even if an event loop is already running."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        # Some Airflow executors already have an event loop running.
        # In that case, run the coroutine in a separate thread.
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as pool:
            return pool.submit(asyncio.run, coro).result()
    return asyncio.run(coro)


def run_health_check_task(**kwargs):
    from monitor import main as monitor_main

    report = _run_async(monitor_main())

    if report.summary.failed > 0:
        raise Exception(
            f"Health check failed: {report.summary.failed} of "
            f"{report.summary.total} endpoints are down"
        )


with DAG(
    dag_id="health_check_monitor",
    default_args=default_args,
    description="Periodic health check of external API endpoints",
    schedule_interval="*/15 * * * *",
    start_date=days_ago(1),
    catchup=False,
    tags=["monitoring"],
) as dag:
    health_check = PythonOperator(
        task_id="run_health_check",
        python_callable=run_health_check_task,
    )
