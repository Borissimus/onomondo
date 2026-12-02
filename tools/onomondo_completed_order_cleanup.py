#!/usr/bin/env python3
"""Archive and delete one explicitly selected completed Onomondo order."""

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

CONFIRMATION = "delete-completed-order-record"


class CleanupFailure(RuntimeError):
    pass


def call(client: httpx.Client, method: str, path: str) -> dict[str, Any]:
    response = client.request(method, path)
    try:
        payload = response.json()
    except ValueError:
        raise CleanupFailure(f"non_json_response HTTP {response.status_code}") from None
    if response.status_code >= 400 or not isinstance(payload, dict):
        raise CleanupFailure(f"unexpected_response HTTP {response.status_code}")
    return payload


def run(
    client: httpx.Client,
    facility: str,
    resource_id: str,
    archive_path: Path,
    confirmation: str,
) -> dict[str, Any]:
    if facility not in FACILITIES:
        raise CleanupFailure("invalid_facility")
    try:
        UUID(resource_id)
    except ValueError:
        raise CleanupFailure("invalid_resource_id") from None
    if confirmation != CONFIRMATION:
        raise CleanupFailure("explicit_confirmation_required")
    path = f"/api/orders/{facility}/{resource_id}"
    before = call(client, "GET", path)
    if before.get("status") != "done":
        raise CleanupFailure("order_is_not_done")
    write_private_json(archive_path, before, exclusive=True)
    first = call(client, "DELETE", path)
    if first.get("status") != "deleted":
        raise CleanupFailure("first_delete_did_not_return_deleted")
    lookup = call(client, "GET", path)
    if lookup.get("status") != "absent":
        raise CleanupFailure("lookup_after_delete_did_not_return_absent")
    second = call(client, "DELETE", path)
    if second.get("status") != "absent":
        raise CleanupFailure("second_delete_did_not_return_absent")
    return {
        "status": "passed",
        "facility": facility,
        "resourceId": resource_id,
        "archived": True,
        "firstDelete": "deleted",
        "lookupAfterDelete": "absent",
        "secondDelete": "absent",
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=DEFAULT_ONOMONDO_URL)
    parser.add_argument("--api-key-file")
    parser.add_argument("--facility", required=True, choices=sorted(FACILITIES))
    parser.add_argument("--resource-id", required=True)
    parser.add_argument("--archive", required=True)
    parser.add_argument("--confirm", required=True, help=f"must equal: {CONFIRMATION}")
    args = parser.parse_args(argv)
    key = ""
    try:
        key = read_api_key(args, CleanupFailure)
        with onomondo_client(args.base_url, key, "onomondo-completed-order-cleanup/1") as client:
            result = run(
                client,
                args.facility,
                args.resource_id,
                Path(args.archive),
                args.confirm,
            )
        print(json.dumps(result, indent=2, sort_keys=True))
    except (OSError, httpx.HTTPError, CleanupFailure) as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    finally:
        key = ""


if __name__ == "__main__":
    main()
