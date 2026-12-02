"""Fail-closed normalization of Onomondo asynchronous order outcomes."""

import re
from typing import Any

from sgp32_common.security import scrub

from sgp32.onomondo import UpstreamError


def normalize_profile_inventory(
    value: dict[str, Any],
) -> tuple[str, list[dict[str, Any]], str | None]:
    status = value.get("status")
    if not isinstance(status, str):
        raise UpstreamError("upstream_schema_error")
    if status in {"new", "work", "absent"}:
        return {"new": "queued", "work": "working", "absent": "absent"}[status], [], None
    if status != "done":
        raise UpstreamError("upstream_schema_error")
    outcome = value.get("outcome")
    if not isinstance(outcome, list) or len(outcome) != 1 or not isinstance(outcome[0], dict):
        return "failed", [], "unrecognized_outcome"
    item = outcome[0]
    if "procedureError" in item:
        return "failed", [], "procedure_error"
    result = item.get("listProfileInfoResult")
    if (
        set(item) != {"listProfileInfoResult"}
        or not isinstance(result, dict)
        or result.get("finalResult") != "successResult"
        or "procedureError" in result
    ):
        return "failed", [], "unsuccessful_outcome"
    rows = result.get("profileInfoList")
    if not isinstance(rows, list):
        return "failed", [], "invalid_profile_inventory"
    profiles = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            return "failed", [], "invalid_profile_inventory"
        iccid = row.get("iccid")
        # The hosted API returns conventional printed ICCIDs, never nibble-swapped EF_ICCID.
        if not isinstance(iccid, str) or not re.fullmatch(r"\d{18,22}", iccid) or iccid in seen:
            return "failed", [], "invalid_profile_inventory"
        seen.add(iccid)
        fields = {
            "name": "profileName",
            "provider": "serviceProviderName",
            "profile_class": "profileClass",
            "state": "profileState",
        }
        normalized: dict[str, Any] = {"iccid": iccid}
        for local, remote in fields.items():
            val = row.get(remote)
            if val is not None and (
                not isinstance(val, str)
                or len(val) > (32 if local in {"profile_class", "state"} else 128)
            ):
                return "failed", [], "invalid_profile_inventory"
            normalized[local] = val
        fallback = row.get("fallbackAttribute")
        if fallback is not None and not isinstance(fallback, bool):
            return "failed", [], "invalid_profile_inventory"
        normalized["fallback"] = fallback
        profiles.append(normalized)
    return "succeeded", profiles, None


def normalize_order(
    value: dict[str, Any], operation_type: str
) -> tuple[str, list[dict[str, Any]], str | None]:
    """Normalize lifecycle state and fail closed on a completed unsuccessful outcome."""
    if operation_type == "list_profile_info":
        return normalize_profile_inventory(value)
    status = value.get("status")
    if status in {"new", "work", "absent"}:
        return {"new": "queued", "work": "working", "absent": "absent"}[status], [], None
    if status != "done":
        raise UpstreamError("upstream_schema_error")
    outcome = value.get("outcome")
    if (
        not isinstance(outcome, list)
        or not outcome
        or any(not isinstance(x, dict) for x in outcome)
    ):
        return "failed", [], "unrecognized_outcome"
    expected = {
        "download_profile": {
            "profileInstallationResult",
            "notificationResult",
            "cancelSessionResult",
        },
        "get_rat": {"getRATResult"},
        "psmo_batch": {
            "enableResult",
            "disableResult",
            "deleteResult",
            "listProfileInfoResult",
            "getRATResult",
            "configureAutoEnableResult",
            "configureImmediateEnableResult",
            "rollbackResult",
            "setFallbackAttributeResult",
            "unsetFallbackAttributeResult",
            "setDefaultDpAddressResult",
        },
        "list_eim": {"listEimResult"},
        "eco_batch": {"addEimResult", "deleteEimResult", "updateEimResult", "listEimResult"},
        "euicc_data_request": {"euiccDataResult"},
        "euicc_configuration": {"euiccUpdateResult"},
    }.get(operation_type)
    if expected is None:
        return "failed", [], "unknown_operation_type"
    for item in outcome:
        if "procedureError" in item or "processingTerminated" in item:
            return "failed", [], "procedure_error"
        if not set(item) or not set(item) <= expected:
            return "failed", [], "unrecognized_outcome"
        for key, result in item.items():
            if key.endswith("Result") and isinstance(result, str) and result != "ok":
                return "failed", [], result
            if isinstance(result, dict):
                final = result.get("finalResult")
                edr = result.get("edrResult")
                install = result.get("profileInstallationResult")
                if final is not None and final != "successResult":
                    return "failed", [], "unsuccessful_outcome"
                if edr is not None and edr != "ok":
                    return "failed", [], str(edr)
                if isinstance(install, dict) and install.get("finalResult") != "successResult":
                    return "failed", [], "unsuccessful_outcome"
    return "succeeded", [], None


def safe_raw(value: dict[str, Any]) -> dict[str, Any]:
    return dict(scrub(value, identifiers=False))
