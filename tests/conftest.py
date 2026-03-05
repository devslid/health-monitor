import json
from datetime import datetime

import pytest

from models import CheckResult, EndpointConfig, HealthReport, Summary


@pytest.fixture
def sample_endpoints() -> list[EndpointConfig]:
    return [
        EndpointConfig(name="OK API", url="https://example.com/ok", method="GET", expected_status=200),
        EndpointConfig(name="Broken API", url="https://example.com/broken", method="GET", expected_status=200),
        EndpointConfig(name="Slow API", url="https://example.com/slow", method="POST", expected_status=201),
    ]


@pytest.fixture
def sample_report_ok() -> HealthReport:
    return HealthReport(
        checked_at=datetime(2026, 3, 4, 10, 0, 0),
        summary=Summary(total=2, ok=2, failed=0),
        results=[
            CheckResult(name="API 1", url="https://example.com/1", status="ok", http_code=200, response_time_ms=100),
            CheckResult(name="API 2", url="https://example.com/2", status="ok", http_code=200, response_time_ms=150),
        ],
    )


@pytest.fixture
def sample_report_failed() -> HealthReport:
    return HealthReport(
        checked_at=datetime(2026, 3, 4, 10, 0, 0),
        summary=Summary(total=2, ok=1, failed=1),
        results=[
            CheckResult(name="OK API", url="https://example.com/ok", status="ok", http_code=200, response_time_ms=100),
            CheckResult(
                name="Broken API",
                url="https://example.com/broken",
                status="failed",
                http_code=404,
                response_time_ms=289,
                error="Expected status 200, got 404",
            ),
        ],
    )


@pytest.fixture
def tmp_endpoints_file(tmp_path) -> str:
    data = [
        {"name": "Test API", "url": "https://example.com/test", "method": "GET", "expected_status": 200},
    ]
    path = tmp_path / "endpoints.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)
