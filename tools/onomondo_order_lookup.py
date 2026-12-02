#!/usr/bin/env python3
"""Safely inspect one Onomondo order without exposing its raw resource or outcome."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx

from tools.common import (
    DEFAULT_ONOMONDO_URL,
    FACILITIES,
    onomondo_client,
    read_api_key,
    write_private_json,
)


class LookupFailure(RuntimeError):
    pass


def operation_names(resource: Any, facility: str) -> list[str]:
    if not isinstance(resource, dict):
        return []
    order = resource.get("order")
    if not isinstance(order, dict):
        return []
    value = order.get(facility)
    if isinstance(value, list):
        return [next(iter(item), "unknown") for item in value if isinstance(item, dict)]
    if isinstance(value, dict):
        return sorted(value)
    return []


def outcome_names(outcome: Any) -> list[list[str]]:
    if not isinstance(outcome, list):
        return []
    return [sorted(item) for item in outcome if isinstance(item, dict)]


def lookup(client: httpx.Client, facility: str, resource_id: str) -> dict[str, Any]:
    if facility not in FACILITIES:
        raise ValueError("unknown facility")
    try:
        UUID(resource_id)
    except ValueError:
        raise ValueError("resource_id must be a UUID") from None
    path = f"/api/orders/{facility}/{resource_id}"
    response = client.get(path)
    try:
        payload = response.json()
    except ValueError:
        raise LookupFailure(f"non_json_response HTTP {response.status_code}") from None
    if response.status_code >= 400:
        error = payload.get("error", "http_error") if isinstance(payload, dict) else "http_error"
        raise LookupFailure(f"{error} HTTP {response.status_code}")
    if not isinstance(payload, dict):
        raise LookupFailure("unexpected_response_shape")
    status = payload.get("status")
    if status not in {"new", "work", "done", "absent"}:
        raise LookupFailure("unknown_order_status")
    return {
        "facility": facility,
        "resourceId": resource_id,
        "status": status,
        "timestamp": payload.get("timestamp"),
        "operations": operation_names(payload.get("resource"), facility),
        "outcomeKeys": outcome_names(payload.get("outcome")),
        "hasDebugInfo": payload.get("debuginfo") is not None,
    }


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description=__doc__)
    value.add_argument("facility", choices=FACILITIES)
    value.add_argument("resource_id")
    value.add_argument("--base-url", default=DEFAULT_ONOMONDO_URL)
    value.add_argument("--api-key-file")
    value.add_argument("--output")
    return value


def main(argv: list[str] | None = None) -> None:
    args = parser().parse_args(argv)
    key = ""
    try:
        key = read_api_key(args, LookupFailure)
        with onomondo_client(args.base_url, key, "onomondo-order-lookup/1") as client:
            result = lookup(client, args.facility, args.resource_id)
        rendered = json.dumps(result, indent=2, sort_keys=True)
        print(rendered)
        if args.output:
            write_private_json(Path(args.output), result)
    except (OSError, ValueError, httpx.HTTPError, LookupFailure) as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    finally:
        key = ""


if __name__ == "__main__":
    main()
