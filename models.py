from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, HttpUrl, model_validator


class EndpointConfig(BaseModel):
    name: str
    url: HttpUrl
    method: str = "GET"
    expected_status: int = 200
    _raw_url: str = ""

    @model_validator(mode="before")
    @classmethod
    def capture_raw_url(cls, data):
        if isinstance(data, dict) and "url" in data:
            data["_raw_url"] = data["url"]
        return data

    def get_url(self) -> str:
        """Return original URL without trailing slash normalization."""
        return self._raw_url or str(self.url)


class CheckResult(BaseModel):
    name: str
    url: str
    status: Literal["ok", "failed"]
    http_code: Optional[int] = None
    response_time_ms: Optional[int] = None
    error: Optional[str] = None


class Summary(BaseModel):
    total: int
    ok: int
    failed: int


class HealthReport(BaseModel):
    checked_at: datetime
    summary: Summary
    results: list[CheckResult]


def load_endpoints(path: str | Path) -> list[EndpointConfig]:
    path = Path(path)
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    return [EndpointConfig(**item) for item in data]
