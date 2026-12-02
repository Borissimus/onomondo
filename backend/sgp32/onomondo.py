"""Validated Onomondo eSIM IoT REST API adapter."""

import math
import random
import re
import ssl
import time
from collections.abc import Callable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote

import httpx
from prometheus_client import Counter

from sgp32.config import Settings

HTTP_CODES = Counter("onomondo_http_responses_total", "Upstream responses", ["status"])
FACILITIES = frozenset({"download", "psmo", "eco", "edr", "euicc"})


class UpstreamError(Exception):
    def __init__(self, code: str, *, retry_after: float = 0, retryable: bool = False):
        super().__init__(code)
        self.code = code
        self.retry_after = retry_after
        self.retryable = retryable


class SubmissionUnknown(UpstreamError):
    def __init__(self) -> None:
        super().__init__("submission_unknown")


def retry_delay(header: str | None, attempt: int, interval: float = 15) -> float:
    delay = max(10, interval, min(300, 2 ** min(attempt, 8)) + random.uniform(0, 1))
    if header:
        try:
            seconds = float(header)
        except ValueError:
            try:
                seconds = (parsedate_to_datetime(header) - datetime.now(UTC)).total_seconds()
            except (ValueError, TypeError, OverflowError):
                seconds = 0
        if math.isfinite(seconds):
            delay = max(delay, seconds)
    return delay


def profile_request(eid: str) -> dict[str, Any]:
    if not re.fullmatch(r"\d{32}", eid):
        raise UpstreamError("invalid_eid")
    return {"eidValue": eid, "order": {"psmo": [{"listProfileInfo": {}}]}}


class Onomondo:
    def __init__(
        self,
        settings: Settings,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.settings = settings
        self.sleep = sleep
        assert settings.onomondo_api_key
        self.client = httpx.Client(
            base_url=settings.onomondo_api_url.rstrip("/") + "/",
            headers={"Authorization": "Bearer " + settings.onomondo_api_key.get_secret_value()},
            timeout=httpx.Timeout(10, connect=5),
            follow_redirects=False,
            transport=transport,
            trust_env=False,
            verify=ssl.create_default_context(cafile=str(settings.onomondo_ca_file))
            if settings.onomondo_ca_file
            else True,
        )
        self.mock = isinstance(transport, httpx.MockTransport)

    def close(self) -> None:
        self.client.close()

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        if not self.mock and not self.settings.onomondo_schema_confirmed:
            raise UpstreamError("beta_schema_unconfirmed")
        started = time.monotonic()
        try:
            # Streaming supplies a hard wall-clock budget in addition to per-I/O timeouts.
            with self.client.stream(method, path, json=body) as response:
                HTTP_CODES.labels(str(response.status_code)).inc()
                data = bytearray()
                for chunk in response.iter_bytes():
                    data.extend(chunk)
                    if len(data) > 1024 * 1024 or time.monotonic() - started > 25:
                        raise UpstreamError("upstream_response_limit")
                if response.status_code == 429:
                    raise UpstreamError(
                        "upstream_rate_limited",
                        retryable=True,
                        retry_after=retry_delay(response.headers.get("Retry-After"), 0),
                    )
                if response.status_code >= 500:
                    if method == "POST":
                        raise SubmissionUnknown()
                    raise UpstreamError("upstream_unavailable", retryable=True)
                if response.status_code >= 300:
                    raise UpstreamError("upstream_rejected")
                import json

                try:
                    return json.loads(data)
                except (ValueError, UnicodeError):
                    raise UpstreamError("upstream_schema_error") from None
        except (httpx.TransportError, UpstreamError) as exc:
            if method == "POST" and (
                isinstance(exc, httpx.TransportError)
                or isinstance(exc, UpstreamError)
                and exc.code in {"upstream_schema_error", "upstream_response_limit"}
            ):
                raise SubmissionUnknown() from None
            if isinstance(exc, httpx.TransportError):
                raise UpstreamError("upstream_transport_error", retryable=True) from None
            raise

    def page(self, path: str, *, limit: int = 100) -> list[Any]:
        """Read every keyset-paginated page without silently returning partial data."""
        if not 1 <= limit <= 100:
            raise UpstreamError("invalid_page_limit")
        rows: list[Any] = []
        cursor: str | None = None
        seen: set[str] = set()
        while True:
            suffix = ""
            if cursor:
                suffix = f"?limit={limit}&next_page=" + quote(cursor, safe="")
            value = self.request("GET", path + suffix)
            # Compatibility with the early beta response used by the original prototype.
            if isinstance(value, list) and not cursor:
                return value
            if not isinstance(value, dict) or not isinstance(value.get("data"), list):
                raise UpstreamError("upstream_schema_error")
            pagination = value.get("pagination")
            if not isinstance(pagination, dict) or not isinstance(pagination.get("has_more"), bool):
                raise UpstreamError("upstream_schema_error")
            rows.extend(value["data"])
            if not pagination["has_more"]:
                if pagination.get("next_page") is not None:
                    raise UpstreamError("upstream_schema_error")
                return rows
            cursor = pagination.get("next_page")
            if not isinstance(cursor, str) or not cursor or cursor in seen:
                raise UpstreamError("upstream_schema_error")
            seen.add(cursor)

    def eim_info(self) -> dict[str, Any]:
        value = self.request("GET", "eim")
        if not isinstance(value, dict):
            raise UpstreamError("upstream_schema_error")
        return value

    def inventory(self) -> list[dict[str, Any]]:
        budget = time.monotonic() + 45
        for attempt in range(3):
            try:
                value = self.page("euicc")
                break
            except UpstreamError as exc:
                delay = max(
                    exc.retry_after, retry_delay(None, attempt, self.settings.poll_interval)
                )
                if not exc.retryable or attempt == 2 or time.monotonic() + delay >= budget:
                    raise
                self.sleep(delay)
        if isinstance(value, list) and value and "eid_value" in value[0]:
            if any(not isinstance(row, dict) for row in value):
                raise UpstreamError("upstream_schema_error")
            # Observed hosted shape. Association tokens and key material are not inventory metadata.
            allowed = {"id", "counter_value", "consumer_euicc", "created_at", "updated_at"}
            value = [
                {
                    "eidValue": row.get("eid_value"),
                    **{key: item for key, item in row.items() if key in allowed},
                }
                for row in value
            ]
        if not isinstance(value, list) or any(
            not isinstance(row, dict) or not re.fullmatch(r"\d{32}", str(row.get("eidValue", "")))
            for row in value
        ):
            raise UpstreamError("upstream_schema_error")
        return value

    @staticmethod
    def facility(value: str) -> str:
        if value not in FACILITIES:
            raise UpstreamError("invalid_facility")
        return value

    def submit_order(self, facility: str, body: dict[str, Any]) -> str:
        facility = self.facility(facility)
        value = self.request("POST", f"orders/{facility}", body)
        resource = value.get("resourceId") if isinstance(value, dict) else None
        if not isinstance(resource, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", resource):
            raise SubmissionUnknown()
        return resource

    def poll_order(self, facility: str, resource: str) -> dict[str, Any]:
        facility = self.facility(facility)
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", resource):
            raise UpstreamError("invalid_resource_id")
        value = self.request("GET", f"orders/{facility}/" + quote(resource, safe=""))
        if not isinstance(value, dict):
            raise UpstreamError("upstream_schema_error")
        return value

    def list_orders(self, facility: str) -> list[str]:
        rows = self.page(f"orders/{self.facility(facility)}")
        if any(not isinstance(item, str) for item in rows):
            raise UpstreamError("upstream_schema_error")
        return rows

    def delete_order(self, facility: str, resource: str) -> str:
        facility = self.facility(facility)
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", resource):
            raise UpstreamError("invalid_resource_id")
        value = self.request("DELETE", f"orders/{facility}/" + quote(resource, safe=""))
        status = value.get("status") if isinstance(value, dict) else None
        if status not in {"deleted", "absent"}:
            raise UpstreamError("upstream_schema_error")
        return status

    def all_orders(self) -> list[dict[str, Any]]:
        value = self.page("rest")
        if any(not isinstance(row, dict) for row in value):
            raise UpstreamError("upstream_schema_error")
        return value

    def work(self) -> list[dict[str, Any]]:
        value = self.page("work")
        if any(not isinstance(row, dict) for row in value):
            raise UpstreamError("upstream_schema_error")
        return value
