#!/usr/bin/env python3
"""Run one strictly allowlisted read-only order against the Onomondo API."""

import argparse
import json
import re
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx

from tools.common import DEFAULT_ONOMONDO_URL, onomondo_client, read_api_key, write_private_json

EID_PATTERN = re.compile(r"^[0-9A-Fa-f]{2,32}$")
ICCID_PATTERN = re.compile(r"^89(?:[0-9]{17}[Ff]?|[0-9]{18})$")
ISDP_AID_PATTERN = re.compile(r"^[0-9A-F]+$")
EDR_TAG_LIST = "80BF20BF228384A5A688A9BF2B"
PROFILE_TAG_LIST = "5A9F709192"

OPERATIONS: dict[str, tuple[str, dict[str, Any]]] = {
    "get-rat": ("psmo", {"psmo": [{"getRAT": {}}]}),
    "edr": ("edr", {"edr": {"tagList": EDR_TAG_LIST}}),
    "list-eim": ("eco", {"eco": [{"listEim": {}}]}),
    "list-operational": (
        "psmo",
        {"psmo": [{"listProfileInfo": {"searchCriteria": {"profileClass": 2}}}]},
    ),
    "list-tags": ("psmo", {"psmo": [{"listProfileInfo": {"tagList": PROFILE_TAG_LIST}}]}),
    "profile-and-rat": (
        "psmo",
        {"psmo": [{"listProfileInfo": {"searchCriteria": {"profileClass": 2}}}, {"getRAT": {}}]},
    ),
}


class ReadOnlyOrderFailure(RuntimeError):
    pass


def masked(value: str, visible: int = 6) -> str:
    return "***" + value[-visible:] if len(value) > visible else "***"


def now() -> str:
    return datetime.now(UTC).isoformat()


class ReadOnlyOrder:
    def __init__(
        self,
        client: httpx.Client,
        operation: str,
        eid: str,
        *,
        iccid: str | None = None,
        isdp_aid: str | None = None,
        poll_interval: float = 15,
        timeout: float = 1800,
        sleep: Callable[[float], None] = time.sleep,
        output: Callable[[str], None] = print,
    ):
        if operation not in OPERATIONS and operation not in {"list-iccid", "list-aid"}:
            raise ValueError("operation is not allowlisted")
        if not EID_PATTERN.fullmatch(eid):
            raise ValueError("EID must be 2-32 hexadecimal characters")
        self.client = client
        self.operation = operation
        self.eid = eid.upper()
        if operation == "list-iccid":
            if not iccid or not ICCID_PATTERN.fullmatch(iccid):
                raise ValueError("list-iccid requires a valid printed-form ICCID")
        self.iccid = iccid.upper().removesuffix("F") if iccid else None
        if operation == "list-aid" and (not isdp_aid or not ISDP_AID_PATTERN.fullmatch(isdp_aid)):
            raise ValueError("list-aid requires an uppercase hexadecimal ISD-P AID")
        self.isdp_aid = isdp_aid
        self.poll_interval = poll_interval
        self.timeout = timeout
        self.sleep = sleep
        self.output = output

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        facility, order = self.order_spec()
        create_path = f"/api/orders/{facility}"
        lookup_prefix = create_path + "/"
        allowed = (
            method == "POST"
            and path == create_path
            and body
            == {
                "eidValue": self.eid,
                "order": order,
            }
        ) or (method == "GET" and path.startswith(lookup_prefix))
        if not allowed:
            raise ReadOnlyOrderFailure("unsafe_or_unknown_request_blocked")

        response = self.client.request(method, path, json=body)
        try:
            payload = response.json()
        except ValueError:
            raise ReadOnlyOrderFailure(f"non_json_response HTTP {response.status_code}") from None
        if response.status_code == 429:
            retry = response.headers.get("Retry-After", "unknown")
            raise ReadOnlyOrderFailure(f"rate_limited retry_after={retry}")
        if response.status_code >= 400:
            error = (
                payload.get("error", "http_error") if isinstance(payload, dict) else "http_error"
            )
            raise ReadOnlyOrderFailure(f"{error} HTTP {response.status_code}")
        if not isinstance(payload, dict):
            raise ReadOnlyOrderFailure("unexpected_response_shape")
        return payload

    def order_spec(self) -> tuple[str, dict[str, Any]]:
        if self.operation == "list-iccid":
            return (
                "psmo",
                {"psmo": [{"listProfileInfo": {"searchCriteria": {"iccid": self.iccid}}}]},
            )
        if self.operation == "list-aid":
            return (
                "psmo",
                {"psmo": [{"listProfileInfo": {"searchCriteria": {"isdpAid": self.isdp_aid}}}]},
            )
        return OPERATIONS[self.operation]

    def create(self) -> str:
        facility, order = self.order_spec()
        payload = self.request(
            "POST",
            f"/api/orders/{facility}",
            {"eidValue": self.eid, "order": order},
        )
        resource_id = payload.get("resourceId")
        try:
            UUID(str(resource_id))
        except ValueError:
            raise ReadOnlyOrderFailure("invalid_resource_id") from None
        self.output(f"{now()} resourceId={resource_id} created")
        return str(resource_id)

    def poll(self, resource_id: str) -> tuple[dict[str, Any], list[dict[str, str]]]:
        try:
            UUID(resource_id)
        except ValueError:
            raise ReadOnlyOrderFailure("invalid_resource_id") from None
        facility, _ = self.order_spec()
        deadline = time.monotonic() + self.timeout
        transitions: list[dict[str, str]] = []
        previous: str | None = None
        while time.monotonic() < deadline:
            payload = self.request("GET", f"/api/orders/{facility}/{resource_id}")
            status = payload.get("status")
            if status not in {"new", "work", "done", "absent"}:
                raise ReadOnlyOrderFailure("unknown_order_status")
            if status != previous:
                stamp = now()
                transitions.append({"observed_at": stamp, "status": str(status)})
                self.output(f"{stamp} status={status}")
                previous = str(status)
            if status == "done":
                return payload, transitions
            if status == "absent":
                raise ReadOnlyOrderFailure("order_absent")
            self.sleep(self.poll_interval)
        raise ReadOnlyOrderFailure(f"poll_timeout resourceId={resource_id}")

    def normalize(self, payload: dict[str, Any]) -> dict[str, Any]:
        outcome = payload.get("outcome")
        expected = 2 if self.operation == "profile-and-rat" else 1
        if (
            not isinstance(outcome, list)
            or len(outcome) != expected
            or not all(isinstance(item, dict) for item in outcome)
        ):
            raise ReadOnlyOrderFailure("unexpected_outcome_shape")
        for item in outcome:
            if "procedureError" in item:
                raise ReadOnlyOrderFailure(f"procedure_error: {item['procedureError']}")

        if self.operation in {"list-operational", "list-iccid", "list-aid", "list-tags"}:
            return self.normalize_profiles(outcome[0])
        if self.operation == "profile-and-rat":
            return {
                "profiles": self.normalize_profiles(outcome[0]),
                "rat": self.normalize_rat(outcome[1]),
            }

        if self.operation == "get-rat":
            return self.normalize_rat(outcome[0])

        if self.operation == "edr":
            result = outcome[0].get("euiccDataResult")
            if not isinstance(result, dict):
                raise ReadOnlyOrderFailure("missing_euicc_data_result")
            if result.get("edrResult") != "ok":
                raise ReadOnlyOrderFailure(f"edr_failed: {result.get('edrResult')}")
            data = result.get("euiccData")
            if not isinstance(data, dict):
                raise ReadOnlyOrderFailure("missing_euicc_data")
            return {
                "edrResult": "ok",
                "returnedFields": sorted(data),
                "valueLengths": {
                    key: len(value) if isinstance(value, str) else None
                    for key, value in sorted(data.items())
                },
            }

        result = outcome[0].get("listEimResult")
        if not isinstance(result, dict):
            raise ReadOnlyOrderFailure("missing_list_eim_result")
        if result.get("finalResult") != "successResult":
            raise ReadOnlyOrderFailure(f"list_eim_failed: {result.get('finalResult')}")
        rows = result.get("eimIdList")
        if not isinstance(rows, list):
            raise ReadOnlyOrderFailure("invalid_eim_id_list")
        return {
            "finalResult": "successResult",
            "eims": [
                {
                    "eimId": masked(str(row.get("eimId", ""))),
                    "eimIdType": row.get("eimIdType"),
                }
                for row in rows
                if isinstance(row, dict)
            ],
        }

    def normalize_profiles(self, item: dict[str, Any]) -> dict[str, Any]:
        result = item.get("listProfileInfoResult")
        if not isinstance(result, dict):
            raise ReadOnlyOrderFailure("missing_list_profile_info_result")
        if result.get("finalResult") != "successResult":
            raise ReadOnlyOrderFailure(f"list_profiles_failed: {result.get('finalResult')}")
        rows = result.get("profileInfoList")
        if not isinstance(rows, list):
            raise ReadOnlyOrderFailure("invalid_profile_info_list")
        return {
            "finalResult": "successResult",
            "profiles": [
                {
                    "iccid": masked(str(row.get("iccid", ""))),
                    "name": row.get("profileName"),
                    "provider": row.get("serviceProviderName"),
                    "class": row.get("profileClass"),
                    "state": row.get("profileState"),
                    "returnedFields": sorted(row),
                }
                for row in rows
                if isinstance(row, dict)
            ],
        }

    def normalize_rat(self, item: dict[str, Any]) -> dict[str, Any]:
        result = item.get("getRATResult")
        if not isinstance(result, list):
            raise ReadOnlyOrderFailure("missing_get_rat_result")
        safe_entries = []
        for entry in result:
            if not isinstance(entry, dict):
                raise ReadOnlyOrderFailure("invalid_rat_entry")
            operators = entry.get("allowedOperators")
            if not isinstance(operators, list):
                raise ReadOnlyOrderFailure("invalid_allowed_operators")
            safe_entries.append(
                {
                    "pprUpdateControl": entry.get("pprUpdateControl"),
                    "ppr1": entry.get("ppr1"),
                    "ppr2": entry.get("ppr2"),
                    "consentRequired": entry.get("consentRequired"),
                    "allowedOperators": [
                        {
                            key: operator.get(key)
                            for key in ("mccMnc", "gid1", "gid2")
                            if operator.get(key) is not None
                        }
                        for operator in operators
                        if isinstance(operator, dict)
                    ],
                }
            )
        return {"entries": safe_entries}

    def run(self, resource_id: str | None = None) -> dict[str, Any]:
        if resource_id is None:
            resource_id = self.create()
        else:
            self.output(f"{now()} resourceId={resource_id} resumed; no order submitted")
        payload, transitions = self.poll(resource_id)
        result = {
            "status": "passed",
            "operation": self.operation,
            "eid": masked(self.eid),
            "resourceId": resource_id,
            "upstreamTimestamp": payload.get("timestamp"),
            "transitions": transitions,
            "result": self.normalize(payload),
        }
        self.output(json.dumps(result, indent=2, sort_keys=True))
        return result


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description=__doc__)
    value.add_argument("operation", choices=sorted((*OPERATIONS, "list-iccid", "list-aid")))
    value.add_argument("--eid", required=True)
    value.add_argument("--base-url", default=DEFAULT_ONOMONDO_URL)
    value.add_argument("--api-key-file")
    value.add_argument("--iccid", help="required only for list-iccid; output remains masked")
    value.add_argument("--isdp-aid", help="required only for list-aid; output omits its value")
    value.add_argument("--resource-id", help="resume polling without submitting a new order")
    value.add_argument("--poll-interval", type=float, default=15)
    value.add_argument("--timeout", type=float, default=1800)
    value.add_argument("--output", help="optional path for the sanitized JSON report")
    return value


def main(argv: list[str] | None = None) -> None:
    args = parser().parse_args(argv)
    key = ""
    try:
        key = read_api_key(args, ReadOnlyOrderFailure)
        with onomondo_client(args.base_url, key, "onomondo-readonly-order/1") as client:
            result = ReadOnlyOrder(
                client,
                args.operation,
                args.eid,
                iccid=args.iccid,
                isdp_aid=args.isdp_aid,
                poll_interval=args.poll_interval,
                timeout=args.timeout,
                output=lambda message: print(message, flush=True),
            ).run(args.resource_id)
        if args.output:
            write_private_json(Path(args.output), result)
    except (OSError, ValueError, httpx.HTTPError, ReadOnlyOrderFailure) as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    finally:
        key = ""


if __name__ == "__main__":
    main()
