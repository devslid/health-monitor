from __future__ import annotations

import asyncio
import time

import httpx
import pytest
import respx

from checker import check_endpoint, run_health_check, save_report
from models import EndpointConfig, HealthReport


@pytest.fixture
def ok_endpoint():
    return EndpointConfig(name="OK API", url="https://test.com/ok", method="GET", expected_status=200)


@pytest.fixture
def post_endpoint():
    return EndpointConfig(name="POST API", url="https://test.com/create", method="POST", expected_status=201)


@pytest.mark.asyncio
class TestCheckEndpoint:
    @respx.mock
    async def test_successful_request(self, ok_endpoint):
        respx.get("https://test.com/ok").mock(return_value=httpx.Response(200))
        async with httpx.AsyncClient() as client:
            result = await check_endpoint(client, ok_endpoint)
        assert result.status == "ok"
        assert result.http_code == 200
        assert result.response_time_ms is not None
        assert result.response_time_ms >= 0
        assert result.error is None

    @respx.mock
    async def test_wrong_status_code(self, ok_endpoint):
        respx.get("https://test.com/ok").mock(return_value=httpx.Response(404))
        async with httpx.AsyncClient() as client:
            result = await check_endpoint(client, ok_endpoint)
        assert result.status == "failed"
        assert result.http_code == 404
        assert "Expected status 200, got 404" in result.error

    @respx.mock
    async def test_wrong_status_no_retry_on_4xx(self, ok_endpoint):
        route = respx.get("https://test.com/ok").mock(return_value=httpx.Response(403))
        async with httpx.AsyncClient() as client:
            result = await check_endpoint(client, ok_endpoint)
        assert result.status == "failed"
        assert route.call_count == 1  # no retry for 4xx

    @respx.mock
    async def test_timeout_with_retry(self, ok_endpoint):
        route = respx.get("https://test.com/ok").mock(side_effect=httpx.ReadTimeout("timeout"))
        async with httpx.AsyncClient() as client:
            result = await check_endpoint(client, ok_endpoint)
        assert result.status == "failed"
        assert "timeout" in result.error.lower() or "ReadTimeout" in result.error
        assert route.call_count == 3  # 1 initial + 2 retries

    @respx.mock
    async def test_connection_error_with_retry(self, ok_endpoint):
        route = respx.get("https://test.com/ok").mock(side_effect=httpx.ConnectError("Connection refused"))
        async with httpx.AsyncClient() as client:
            result = await check_endpoint(client, ok_endpoint)
        assert result.status == "failed"
        assert "Connection refused" in result.error
        assert route.call_count == 3

    @respx.mock
    async def test_5xx_retry_then_success(self, ok_endpoint):
        route = respx.get("https://test.com/ok").mock(
            side_effect=[httpx.Response(503), httpx.Response(200)]
        )
        async with httpx.AsyncClient() as client:
            result = await check_endpoint(client, ok_endpoint)
        assert result.status == "ok"
        assert result.http_code == 200
        assert route.call_count == 2

    @respx.mock
    async def test_5xx_all_retries_exhausted(self, ok_endpoint):
        route = respx.get("https://test.com/ok").mock(return_value=httpx.Response(502))
        async with httpx.AsyncClient() as client:
            result = await check_endpoint(client, ok_endpoint)
        assert result.status == "failed"
        assert result.http_code == 502
        assert "Expected status 200, got 502" in result.error
        assert route.call_count == 3  # 1 + 2 retries for 5xx

    @respx.mock
    async def test_slow_response_no_retry(self, ok_endpoint, monkeypatch):
        import checker
        monkeypatch.setattr(checker, "SLOW_THRESHOLD_MS", 50)

        async def slow_response(request):
            await asyncio.sleep(0.1)
            return httpx.Response(200)

        route = respx.get("https://test.com/ok").mock(side_effect=slow_response)
        async with httpx.AsyncClient() as client:
            result = await check_endpoint(client, ok_endpoint)
        assert result.status == "failed"
        assert "exceeds" in result.error
        assert route.call_count == 1  # no retry for slow responses

    @respx.mock
    async def test_http_method_from_config(self, post_endpoint):
        route = respx.post("https://test.com/create").mock(return_value=httpx.Response(201))
        async with httpx.AsyncClient() as client:
            result = await check_endpoint(client, post_endpoint)
        assert result.status == "ok"
        assert result.http_code == 201
        assert route.call_count == 1


@pytest.mark.asyncio
class TestRunHealthCheck:
    @respx.mock
    async def test_mixed_results(self):
        endpoints = [
            EndpointConfig(name="OK 1", url="https://test.com/1", expected_status=200),
            EndpointConfig(name="OK 2", url="https://test.com/2", expected_status=200),
            EndpointConfig(name="OK 3", url="https://test.com/3", expected_status=200),
            EndpointConfig(name="Broken", url="https://test.com/broken", expected_status=200),
        ]
        respx.get("https://test.com/1").mock(return_value=httpx.Response(200))
        respx.get("https://test.com/2").mock(return_value=httpx.Response(200))
        respx.get("https://test.com/3").mock(return_value=httpx.Response(200))
        respx.get("https://test.com/broken").mock(return_value=httpx.Response(404))

        report = await run_health_check(endpoints)
        assert report.summary.total == 4
        assert report.summary.ok == 3
        assert report.summary.failed == 1
        assert report.checked_at is not None

    @respx.mock
    async def test_empty_endpoints(self):
        report = await run_health_check([])
        assert report.summary.total == 0
        assert report.summary.ok == 0
        assert report.summary.failed == 0

    @respx.mock
    async def test_parallelism(self):
        """Verify requests run in parallel: 4 endpoints each taking 0.5s should complete in < 1.5s."""
        endpoints = [
            EndpointConfig(name=f"EP{i}", url=f"https://test.com/{i}", expected_status=200)
            for i in range(4)
        ]

        async def slow_ok(request):
            await asyncio.sleep(0.5)
            return httpx.Response(200)

        for i in range(4):
            respx.get(f"https://test.com/{i}").mock(side_effect=slow_ok)

        start = time.monotonic()
        report = await run_health_check(endpoints)
        elapsed = time.monotonic() - start

        assert report.summary.total == 4
        assert report.summary.ok == 4
        assert elapsed < 1.5, f"Expected parallel execution (<1.5s), but took {elapsed:.1f}s"


class TestSaveReport:
    def test_save_and_read(self, tmp_path, sample_report_ok):
        path = tmp_path / "report.json"
        save_report(sample_report_ok, path)
        restored = HealthReport.model_validate_json(path.read_text(encoding="utf-8"))
        assert restored.summary.total == sample_report_ok.summary.total
        assert len(restored.results) == len(sample_report_ok.results)
