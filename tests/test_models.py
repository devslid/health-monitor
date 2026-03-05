import json

import pytest
from pydantic import ValidationError

from models import CheckResult, EndpointConfig, HealthReport, Summary, load_endpoints


class TestEndpointConfig:
    def test_valid(self):
        ep = EndpointConfig(name="Test", url="https://example.com", method="GET", expected_status=200)
        assert ep.name == "Test"
        assert str(ep.url) == "https://example.com/"
        assert ep.method == "GET"
        assert ep.expected_status == 200

    def test_defaults(self):
        ep = EndpointConfig(name="Test", url="https://example.com")
        assert ep.method == "GET"
        assert ep.expected_status == 200

    def test_get_url_preserves_original(self):
        ep = EndpointConfig(name="Test", url="https://example.com/users")
        assert ep.get_url() == "https://example.com/users"

    def test_invalid_url(self):
        with pytest.raises(ValidationError):
            EndpointConfig(name="Test", url="not-a-url")


class TestCheckResult:
    def test_ok_result(self):
        r = CheckResult(name="API", url="https://example.com", status="ok", http_code=200, response_time_ms=100)
        assert r.status == "ok"
        assert r.error is None

    def test_failed_result(self):
        r = CheckResult(
            name="API", url="https://example.com", status="failed", http_code=404,
            response_time_ms=200, error="Expected status 200, got 404",
        )
        assert r.status == "failed"
        assert r.error == "Expected status 200, got 404"

    def test_invalid_status(self):
        with pytest.raises(ValidationError):
            CheckResult(name="API", url="https://example.com", status="unknown")


class TestHealthReport:
    def test_summary_matches(self):
        report = HealthReport(
            checked_at="2026-03-04T10:00:00",
            summary=Summary(total=2, ok=1, failed=1),
            results=[
                CheckResult(name="A", url="https://a.com", status="ok", http_code=200, response_time_ms=100),
                CheckResult(name="B", url="https://b.com", status="failed", http_code=404, response_time_ms=200, error="err"),
            ],
        )
        assert report.summary.total == 2
        assert report.summary.ok == 1
        assert report.summary.failed == 1
        assert len(report.results) == 2

    def test_serialization_roundtrip(self):
        report = HealthReport(
            checked_at="2026-03-04T10:00:00",
            summary=Summary(total=1, ok=1, failed=0),
            results=[CheckResult(name="A", url="https://a.com", status="ok", http_code=200, response_time_ms=50)],
        )
        json_str = report.model_dump_json()
        restored = HealthReport.model_validate_json(json_str)
        assert restored == report


class TestLoadEndpoints:
    def test_valid_file(self, tmp_endpoints_file):
        endpoints = load_endpoints(tmp_endpoints_file)
        assert len(endpoints) == 1
        assert endpoints[0].name == "Test API"

    def test_invalid_json(self, tmp_path):
        path = tmp_path / "bad.json"
        path.write_text("not json", encoding="utf-8")
        with pytest.raises(json.JSONDecodeError):
            load_endpoints(str(path))

    def test_file_not_found(self):
        with pytest.raises(FileNotFoundError):
            load_endpoints("/nonexistent/path.json")

    def test_invalid_endpoint_data(self, tmp_path):
        path = tmp_path / "bad_data.json"
        path.write_text(json.dumps([{"name": "Test"}]), encoding="utf-8")
        with pytest.raises(Exception):
            load_endpoints(str(path))
