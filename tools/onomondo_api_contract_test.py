#!/usr/bin/env python3
"""Run bounded, non-mutating and rejection-only checks against Onomondo API v2."""

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx

from tools.common import DEFAULT_ONOMONDO_URL, FACILITIES, read_api_key, write_private_json

EID_PATTERN = re.compile(r"^[0-9A-Fa-f]{2,32}$")


class ContractFailure(RuntimeError):
    pass


def request(
    base_url: str,
    key: str | None,
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    body: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any], httpx.Headers]:
    headers = {"Accept": "application/json", "User-Agent": "onomondo-contract-test/1"}
    if key is not None:
        headers["Authorization"] = f"Bearer {key}"
    response = httpx.request(
        method,
        base_url.rstrip("/") + path,
        headers=headers,
        params=params,
        json=body,
        timeout=httpx.Timeout(30, connect=10),
        follow_redirects=False,
    )
    try:
        payload = response.json()
    except ValueError:
        raise ContractFailure(f"non_json_response {path} HTTP {response.status_code}") from None
    if not isinstance(payload, dict):
        raise ContractFailure(f"unexpected_response_shape {path}")
    return response.status_code, payload, response.headers


def expect_status(
    name: str,
    expected: int,
    base_url: str,
    key: str | None,
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    status, payload, headers = request(base_url, key, method, path, params=params, body=body)
    if status != expected:
        raise ContractFailure(f"{name}: expected HTTP {expected}, got {status}")
    result: dict[str, Any] = {"name": name, "httpStatus": status}
    if status == 429:
        result["retryAfterPresent"] = "Retry-After" in headers
    if status >= 400:
        result["errorPresent"] = isinstance(payload.get("error"), str)
    return result


def page_all(base_url: str, key: str, path: str) -> dict[str, Any]:
    cursor: str | None = None
    ids: list[str] = []
    pages = 0
    seen_cursors: set[str] = set()
    while True:
        params: dict[str, Any] = {"limit": 1}
        if cursor:
            params["next_page"] = cursor
        status, payload, _ = request(base_url, key, "GET", path, params=params)
        if status != 200:
            raise ContractFailure(f"pagination {path}: HTTP {status}")
        rows = payload.get("data")
        pagination = payload.get("pagination")
        if not isinstance(rows, list) or not isinstance(pagination, dict):
            raise ContractFailure(f"pagination {path}: invalid envelope")
        pages += 1
        for row in rows:
            if isinstance(row, str):
                ids.append(row)
            elif isinstance(row, dict):
                identifier = row.get("resource_id") or row.get("id")
                if isinstance(identifier, str):
                    ids.append(identifier)
        if not pagination.get("has_more"):
            break
        cursor = pagination.get("next_page")
        if not isinstance(cursor, str) or cursor in seen_cursors:
            raise ContractFailure(f"pagination {path}: invalid/repeated cursor")
        seen_cursors.add(cursor)
    if len(ids) != len(set(ids)):
        raise ContractFailure(f"pagination {path}: duplicate ids")
    return {"path": path, "pages": pages, "rows": len(ids), "duplicateIds": False}


def run(base_url: str, key: str, eid: str) -> dict[str, Any]:
    if not EID_PATTERN.fullmatch(eid):
        raise ContractFailure("invalid_eid")
    unknown_eid = "89999999999999999999999999999999"
    rejection_checks = [
        ("missing_auth", 401, None, "GET", "/api/euicc", None, None),
        ("invalid_auth", 401, "definitely-invalid", "GET", "/api/euicc", None, None),
        ("limit_zero", 400, key, "GET", "/api/euicc", {"limit": 0}, None),
        ("limit_over_max", 400, key, "GET", "/api/euicc", {"limit": 101}, None),
        ("limit_not_integer", 400, key, "GET", "/api/euicc", {"limit": "x"}, None),
        (
            "invalid_cursor",
            400,
            key,
            "GET",
            "/api/rest",
            {"next_page": "not-a-uuid"},
            None,
        ),
        (
            "unknown_euicc",
            404,
            key,
            "POST",
            "/api/orders/psmo",
            None,
            {"eidValue": unknown_eid, "order": {"psmo": [{"listProfileInfo": {}}]}},
        ),
        (
            "malformed_iccid",
            400,
            key,
            "POST",
            "/api/orders/psmo",
            None,
            {
                "eidValue": eid,
                "order": {"psmo": [{"listProfileInfo": {"searchCriteria": {"iccid": "123"}}}]},
            },
        ),
        (
            "empty_psmo",
            400,
            key,
            "POST",
            "/api/orders/psmo",
            None,
            {"eidValue": eid, "order": {"psmo": []}},
        ),
        (
            "malformed_aid",
            400,
            key,
            "POST",
            "/api/orders/psmo",
            None,
            {
                "eidValue": eid,
                "order": {
                    "psmo": [{"listProfileInfo": {"searchCriteria": {"isdpAid": "not-hex"}}}]
                },
            },
        ),
        (
            "malformed_tag_list",
            400,
            key,
            "POST",
            "/api/orders/psmo",
            None,
            {
                "eidValue": eid,
                "order": {"psmo": [{"listProfileInfo": {"tagList": "ZZ"}}]},
            },
        ),
        (
            "empty_eco",
            400,
            key,
            "POST",
            "/api/orders/eco",
            None,
            {"eidValue": eid, "order": {"eco": []}},
        ),
        (
            "missing_edr_tag_list",
            400,
            key,
            "POST",
            "/api/orders/edr",
            None,
            {"eidValue": eid, "order": {"edr": {}}},
        ),
        (
            "empty_euicc_config",
            400,
            key,
            "POST",
            "/api/orders/euicc",
            None,
            {"eidValue": eid, "order": {"euicc": []}},
        ),
        (
            "missing_activation_code",
            400,
            key,
            "POST",
            "/api/orders/download",
            None,
            {"eidValue": eid, "order": {"download": {}}},
        ),
    ]
    results: list[dict[str, Any]] = []
    pagination_paths = ["/api/euicc", "/api/rest", "/api/work"] + [
        f"/api/orders/{facility}" for facility in FACILITIES
    ]
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [
            pool.submit(
                expect_status,
                name,
                expected,
                base_url,
                auth,
                method,
                path,
                params=params,
                body=body,
            )
            for name, expected, auth, method, path, params, body in rejection_checks
        ]
        futures.extend(pool.submit(page_all, base_url, key, path) for path in pagination_paths)
        for future in as_completed(futures):
            results.append(future.result())

    random_id = str(uuid4())
    status, payload, _ = request(base_url, key, "GET", f"/api/orders/psmo/{random_id}")
    if status != 200 or payload.get("status") != "absent":
        raise ContractFailure("unknown resourceId did not return HTTP 200/status absent")
    return {
        "status": "passed",
        "checks": sorted(
            (item for item in results if "name" in item), key=lambda item: item["name"]
        ),
        "pagination": sorted(
            (item for item in results if "path" in item), key=lambda item: item["path"]
        ),
        "unknownResource": {"httpStatus": 200, "status": "absent"},
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=DEFAULT_ONOMONDO_URL)
    parser.add_argument("--api-key-file")
    parser.add_argument("--eid", required=True, help="an eUICC assigned to the organization")
    parser.add_argument("--output")
    args = parser.parse_args(argv)
    key = ""
    try:
        key = read_api_key(args, ContractFailure)
        result = run(args.base_url, key, args.eid)
        rendered = json.dumps(result, indent=2, sort_keys=True)
        print(rendered)
        if args.output:
            write_private_json(Path(args.output), result)
    except (OSError, httpx.HTTPError, ContractFailure) as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    finally:
        key = ""


if __name__ == "__main__":
    main()
