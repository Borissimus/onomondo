#!/usr/bin/env python3
"""Fail-closed read-only inventory of the upstream Onomondo eSIM IoT API."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import httpx

from tools.common import (
    DEFAULT_ONOMONDO_URL,
    FACILITIES,
    onomondo_client,
    read_api_key,
    write_private_json,
)


class InventoryFailure(RuntimeError):
    pass


def masked(value: str, visible: int = 6) -> str:
    return "***" + value[-visible:] if len(value) > visible else "***"


class ReadOnlyInventory:
    def __init__(self, client: httpx.Client, *, page_size: int = 100, page_limit: int = 100):
        if not 1 <= page_size <= 100:
            raise ValueError("page_size must be between 1 and 100")
        self.client = client
        self.page_size = page_size
        self.page_limit = page_limit

    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if not path.startswith("/api/") or path.startswith("/api/orders/") and path.count("/") > 3:
            raise InventoryFailure("unsafe_or_unknown_endpoint_blocked")
        response = self.client.get(path, params=params)
        try:
            payload = response.json()
        except ValueError:
            raise InventoryFailure(f"non_json_response HTTP {response.status_code}") from None
        if response.status_code >= 400:
            message = (
                payload.get("error", "http_error") if isinstance(payload, dict) else "http_error"
            )
            raise InventoryFailure(f"{message} HTTP {response.status_code}")
        if not isinstance(payload, dict):
            raise InventoryFailure("unexpected_response_shape")
        return payload

    def page(self, path: str) -> list[Any]:
        data: list[Any] = []
        cursor: str | None = None
        seen: set[str] = set()
        for _ in range(self.page_limit):
            params: dict[str, Any] = {"limit": self.page_size}
            if cursor:
                params["next_page"] = cursor
            payload = self.get(path, params)
            rows = payload.get("data")
            pagination = payload.get("pagination")
            if not isinstance(rows, list) or not isinstance(pagination, dict):
                raise InventoryFailure(f"invalid_page_shape: {path}")
            data.extend(rows)
            if not pagination.get("has_more"):
                return data
            next_cursor = pagination.get("next_page")
            if not isinstance(next_cursor, str) or not next_cursor or next_cursor in seen:
                raise InventoryFailure(f"invalid_or_repeated_cursor: {path}")
            seen.add(next_cursor)
            cursor = next_cursor
        raise InventoryFailure(f"page_limit_exceeded: {path}")

    def run(self) -> dict[str, Any]:
        eim = self.get("/api/eim")
        euiccs = self.page("/api/euicc")
        facilities = {name: self.page(f"/api/orders/{name}") for name in FACILITIES}
        all_orders = self.page("/api/rest")
        work = self.page("/api/work")

        safe_euiccs = []
        for row in euiccs:
            if not isinstance(row, dict):
                raise InventoryFailure("invalid_euicc_row")
            eid = row.get("eid_value")
            safe_euiccs.append(
                {
                    "eid": masked(eid) if isinstance(eid, str) else "unavailable",
                    "counter_value": row.get("counter_value"),
                    "consumer_euicc": row.get("consumer_euicc"),
                    "updated_at": row.get("updated_at"),
                }
            )

        status_counts: dict[str, int] = {}
        facility_counts: dict[str, int] = {}
        for row in all_orders:
            if not isinstance(row, dict):
                raise InventoryFailure("invalid_order_row")
            status = str(row.get("status", "unknown"))
            facility = str(row.get("facility", "unknown"))
            status_counts[status] = status_counts.get(status, 0) + 1
            facility_counts[facility] = facility_counts.get(facility, 0) + 1

        work_ids = []
        for row in work:
            if not isinstance(row, dict):
                raise InventoryFailure("invalid_work_row")
            resource_id = row.get("resource_id")
            if isinstance(resource_id, str):
                work_ids.append(resource_id)

        return {
            "status": "passed",
            "eim": {
                "returned_fields": sorted(eim),
                "version": eim.get("vsn"),
                "consumer_euicc": eim.get("consumerEuicc"),
                "counter_value": eim.get("counterValue"),
            },
            "euiccs": safe_euiccs,
            "facility_order_counts": {name: len(rows) for name, rows in facilities.items()},
            "all_orders": {
                "count": len(all_orders),
                "by_facility": dict(sorted(facility_counts.items())),
                "by_status": dict(sorted(status_counts.items())),
            },
            "work": {"count": len(work), "resource_ids": work_ids},
        }


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description=__doc__)
    value.add_argument("--base-url", default=DEFAULT_ONOMONDO_URL)
    value.add_argument("--api-key-file", help="path to a protected file containing only the key")
    value.add_argument("--page-size", type=int, default=100)
    value.add_argument("--output", help="optional path for the sanitized JSON report")
    return value


def main(argv: list[str] | None = None) -> None:
    args = parser().parse_args(argv)
    key = ""
    try:
        key = read_api_key(args, InventoryFailure)
        with onomondo_client(args.base_url, key, "onomondo-readonly-inventory/1") as client:
            result = ReadOnlyInventory(client, page_size=args.page_size).run()
        rendered = json.dumps(result, indent=2, sort_keys=True)
        print(rendered)
        if args.output:
            write_private_json(Path(args.output), result)
    except (OSError, ValueError, httpx.HTTPError, InventoryFailure) as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    finally:
        key = ""


if __name__ == "__main__":
    main()
