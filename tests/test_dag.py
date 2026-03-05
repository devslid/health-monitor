"""
Test that the Airflow DAG parses correctly and has the expected configuration.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Add dags directory to path so the DAG file can be imported
DAGS_DIR = Path(__file__).parent.parent / "dags"
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(DAGS_DIR))
sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture
def dag():
    pytest.importorskip("airflow", reason="Airflow not installed")
    from health_check_dag import dag as airflow_dag
    return airflow_dag


class TestAirflowDAG:
    def test_dag_id(self, dag):
        assert dag.dag_id == "health_check_monitor"

    def test_schedule_interval(self, dag):
        assert dag.schedule_interval == "*/15 * * * *"

    def test_catchup_disabled(self, dag):
        assert dag.catchup is False

    def test_has_health_check_task(self, dag):
        task_ids = [task.task_id for task in dag.tasks]
        assert "run_health_check" in task_ids

    def test_task_is_python_operator(self, dag):
        from airflow.operators.python import PythonOperator
        task = dag.get_task("run_health_check")
        assert isinstance(task, PythonOperator)

    def test_default_args(self, dag):
        assert dag.default_args["owner"] == "airflow"
        assert dag.default_args["retries"] == 1

    def test_tags(self, dag):
        assert "monitoring" in dag.tags
