"""Allowlisted construction and policy for Onomondo orders."""

import re
from typing import Any


class InvalidOrder(ValueError):
    pass


ICCID = re.compile(r"^89(?:[0-9]{17}[fF]?|[0-9]{18})$")
HEX = re.compile(r"^[0-9A-F]+$")
FQDN = re.compile(
    r"^(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$"
)


def _object(value: Any, keys: set[str], required: set[str] | None = None) -> dict[str, Any]:
    required = required or set()
    if not isinstance(value, dict) or not required <= value.keys() or not value.keys() <= keys:
        raise InvalidOrder("invalid_order_shape")
    return value


def _iccid(value: Any) -> None:
    if not isinstance(value, str) or not ICCID.fullmatch(value):
        raise InvalidOrder("invalid_iccid")


def _hex(value: Any) -> None:
    if not isinstance(value, str) or not HEX.fullmatch(value):
        raise InvalidOrder("invalid_hex")


def _fqdn(value: Any) -> None:
    if not isinstance(value, str) or not FQDN.fullmatch(value):
        raise InvalidOrder("invalid_fqdn")


def validate_order(facility: str, order: Any) -> tuple[dict[str, Any], str, bool]:
    """Return a canonical order, operation label, and whether explicit confirmation is required."""
    if facility == "download":
        value = _object(order, {"download"}, {"download"})
        item = _object(value["download"], {"activationCode"}, {"activationCode"})
        code = item["activationCode"]
        if not isinstance(code, str) or not code.startswith(("1$", "LPA:1$")) or len(code) > 1024:
            raise InvalidOrder("invalid_activation_code")
        return value, "download_profile", True
    if facility == "psmo":
        value = _object(order, {"psmo"}, {"psmo"})
        items = value["psmo"]
        if not isinstance(items, list) or not items or len(items) > 20:
            raise InvalidOrder("invalid_psmo_batch")
        names: list[str] = []
        dangerous = False
        for raw in items:
            item = _object(
                raw,
                {
                    "enable",
                    "disable",
                    "delete",
                    "listProfileInfo",
                    "getRAT",
                    "configureAutoEnable",
                    "setFallbackAttribute",
                    "unsetFallbackAttribute",
                    "setDefaultDpAddress",
                },
            )
            if len(item) != 1:
                raise InvalidOrder("invalid_psmo_item")
            name, params = next(iter(item.items()))
            names.append(name)
            if name == "enable":
                params = _object(params, {"iccid", "rollback"}, {"iccid"})
                _iccid(params["iccid"])
                if "rollback" in params and not isinstance(params["rollback"], bool):
                    raise InvalidOrder("invalid_rollback")
                # The supplied IPAe can autonomously recover only when rollback is requested.
                # Keep the safe behavior explicit in the canonical upstream payload.
                params.setdefault("rollback", True)
                dangerous = True
            elif name in {"disable", "delete", "setFallbackAttribute"}:
                params = _object(params, {"iccid"}, {"iccid"})
                _iccid(params["iccid"])
                dangerous = True
            elif name == "listProfileInfo":
                params = _object(params, {"searchCriteria", "tagList"})
                if "tagList" in params:
                    _hex(params["tagList"])
                if "searchCriteria" in params:
                    criteria = _object(
                        params["searchCriteria"], {"isdpAid", "iccid", "profileClass"}
                    )
                    if "isdpAid" in criteria:
                        _hex(criteria["isdpAid"])
                    if "iccid" in criteria:
                        _iccid(criteria["iccid"])
                    if criteria.get("profileClass") not in {None, 0, 1, 2}:
                        raise InvalidOrder("invalid_profile_class")
            elif name == "getRAT":
                _object(params, set())
            elif name == "configureAutoEnable":
                params = _object(
                    params, {"autoEnableFlag", "smdpOid", "smdpAddress"}, {"autoEnableFlag"}
                )
                if not isinstance(params["autoEnableFlag"], bool):
                    raise InvalidOrder("invalid_auto_enable_flag")
                if "smdpOid" in params:
                    raise InvalidOrder("smdp_oid_blocked_known_upstream_bug")
                if "smdpAddress" in params:
                    _fqdn(params["smdpAddress"])
                dangerous = True
            elif name == "unsetFallbackAttribute":
                _object(params, set())
                dangerous = True
            elif name == "setDefaultDpAddress":
                params = _object(params, {"defaultDpAddress"}, {"defaultDpAddress"})
                _fqdn(params["defaultDpAddress"])
                dangerous = True
        label = (
            "list_profile_info"
            if names == ["listProfileInfo"]
            else ("get_rat" if names == ["getRAT"] else "psmo_batch")
        )
        return value, label, dangerous
    if facility == "eco":
        value = _object(order, {"eco"}, {"eco"})
        items = value["eco"]
        if not isinstance(items, list) or not items or len(items) > 20:
            raise InvalidOrder("invalid_eco_batch")
        dangerous = False
        eco_names: list[str] = []
        for raw in items:
            item = _object(raw, {"addEim", "deleteEim", "updateEim", "listEim"})
            if len(item) != 1:
                raise InvalidOrder("invalid_eco_item")
            name, params = next(iter(item.items()))
            eco_names.append(name)
            if name in {"addEim", "updateEim"}:
                params = _object(params, {"eimConfigurationData"}, {"eimConfigurationData"})
                _hex(params["eimConfigurationData"])
                dangerous = True
            elif name == "deleteEim":
                params = _object(params, {"eimId"}, {"eimId"})
                if not isinstance(params["eimId"], str) or not params["eimId"]:
                    raise InvalidOrder("invalid_eim_id")
                dangerous = True
            else:
                _object(params, set())
        return value, "list_eim" if eco_names == ["listEim"] else "eco_batch", dangerous
    if facility == "edr":
        value = _object(order, {"edr"}, {"edr"})
        item = _object(value["edr"], {"tagList"}, {"tagList"})
        _hex(item["tagList"])
        return value, "euicc_data_request", False
    if facility == "euicc":
        value = _object(order, {"euicc"}, {"euicc"})
        items = value["euicc"]
        if not isinstance(items, list) or not items or len(items) > 20:
            raise InvalidOrder("invalid_euicc_config")
        allowed = {"counterValue", "consumerEuicc", "associationToken", "signAlgo", "signPubKey"}
        for raw in items:
            item = _object(raw, allowed)
            if len(item) != 1:
                raise InvalidOrder("invalid_euicc_config_item")
            name, parameter = next(iter(item.items()))
            if name in {"counterValue", "associationToken"} and (
                not isinstance(parameter, int) or isinstance(parameter, bool) or parameter < 0
            ):
                raise InvalidOrder("invalid_integer_parameter")
            if name == "consumerEuicc" and not isinstance(parameter, bool):
                raise InvalidOrder("invalid_consumer_euicc")
            if name == "signAlgo" and parameter not in {"prime256v1", "brainpoolP256r1"}:
                raise InvalidOrder("invalid_sign_algorithm")
            if name == "signPubKey":
                if (
                    not isinstance(parameter, str)
                    or len(parameter) % 2
                    or (parameter and not re.fullmatch(r"[0-9A-Fa-f]+", parameter))
                ):
                    raise InvalidOrder("invalid_sign_public_key")
        return value, "euicc_configuration", True
    raise InvalidOrder("invalid_facility")


def facility_from_request(request: dict[str, Any]) -> str:
    order = request.get("order")
    if not isinstance(order, dict) or len(order) != 1:
        raise InvalidOrder("invalid_order_shape")
    facility = next(iter(order))
    if facility not in {"download", "psmo", "eco", "edr", "euicc"}:
        raise InvalidOrder("invalid_facility")
    return facility
