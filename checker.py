from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from models import CheckResult, EndpointConfig, HealthReport, Summary

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 5
SLOW_THRESHOLD_MS = 2000
MAX_RETRIES = 2
RETRY_BACKOFF = [0.5, 1.0]

RETRYABLE_EXCEPTIONS = (httpx.TimeoutException, httpx.ConnectError)


def _is_retryable_status(status_code: int) -> bool:
    return status_code >= 500


async def check_endpoint(
    client: httpx.AsyncClient,
    endpoint: EndpointConfig,
) -> CheckResult:
    url = endpoint.get_url()
    last_error: str | None = None

    for attempt in range(1 + MAX_RETRIES):
        if attempt > 0:
            delay = RETRY_BACKOFF[attempt - 1] if attempt - 1 < len(RETRY_BACKOFF) else RETRY_BACKOFF[-1]
            logger.warning("Retry %d/%d for %s after %.1fs", attempt, MAX_RETRIES, endpoint.name, delay)
            await asyncio.sleep(delay)

        start = time.monotonic()
        try:
            response = await client.request(
                method=endpoint.method,
                url=url,
                timeout=TIMEOUT_SECONDS,
            )
            elapsed_ms = int((time.monotonic() - start) * 1000)

            if _is_retryable_status(response.status_code) and attempt < MAX_RETRIES:
                last_error = f"Server error {response.status_code}"
                logger.warning("%s returned %d, will retry", endpoint.name, response.status_code)
                continue

            if response.status_code != endpoint.expected_status:
                error = f"Expected status {endpoint.expected_status}, got {response.status_code}"
                logger.error("%s: %s", endpoint.name, error)
                return CheckResult(
                    name=endpoint.name, url=url, status="failed",
                    http_code=response.status_code, response_time_ms=elapsed_ms, error=error,
                )

            if elapsed_ms > SLOW_THRESHOLD_MS:
                error = f"Response time {elapsed_ms}ms exceeds {SLOW_THRESHOLD_MS}ms threshold"
                logger.error("%s: %s", endpoint.name, error)
                return CheckResult(
                    name=endpoint.name, url=url, status="failed",
                    http_code=response.status_code, response_time_ms=elapsed_ms, error=error,
                )

            logger.info("%s: OK (%dms)", endpoint.name, elapsed_ms)
            return CheckResult(
                name=endpoint.name, url=url, status="ok",
                http_code=response.status_code, response_time_ms=elapsed_ms,
            )

        except RETRYABLE_EXCEPTIONS as exc:
            elapsed_ms = int((time.monotonic() - start) * 1000)
            last_error = str(exc) if str(exc) else type(exc).__name__
            if attempt < MAX_RETRIES:
                logger.warning("%s: %s, will retry", endpoint.name, last_error)
                continue
            logger.error("%s: %s (all retries exhausted)", endpoint.name, last_error)
            return CheckResult(
                name=endpoint.name, url=url, status="failed",
                http_code=None, response_time_ms=elapsed_ms, error=last_error,
            )

        except httpx.HTTPError as exc:
            elapsed_ms = int((time.monotonic() - start) * 1000)
            error = str(exc) if str(exc) else type(exc).__name__
            logger.error("%s: %s", endpoint.name, error)
            return CheckResult(
                name=endpoint.name, url=url, status="failed",
                http_code=None, response_time_ms=elapsed_ms, error=error,
            )

    # Should not reach here, but handle final retry failure for 5xx
    return CheckResult(
        name=endpoint.name, url=url, status="failed",
        http_code=None, response_time_ms=None, error=last_error,
    )


async def run_health_check(endpoints: list[EndpointConfig]) -> HealthReport:
    async with httpx.AsyncClient() as client:
        results = await asyncio.gather(
            *(check_endpoint(client, ep) for ep in endpoints)
        )

    ok_count = sum(1 for r in results if r.status == "ok")
    failed_count = sum(1 for r in results if r.status == "failed")

    return HealthReport(
        checked_at=datetime.now(timezone.utc),
        summary=Summary(total=len(results), ok=ok_count, failed=failed_count),
        results=list(results),
    )


def save_report(report: HealthReport, path: str | Path = "health_report.json") -> None:
    Path(path).write_text(report.model_dump_json(indent=2), encoding="utf-8")
    logger.info("Report saved to %s", path)
