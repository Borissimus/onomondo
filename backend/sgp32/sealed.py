"""Authenticated encryption for short-lived sensitive operation payloads."""

import json
from typing import Any

from cryptography.fernet import Fernet, InvalidToken


class SealedPayloadError(ValueError):
    pass


def seal(payload: dict[str, Any], key: str) -> dict[str, str]:
    try:
        token = Fernet(key.encode()).encrypt(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        )
    except (ValueError, TypeError):
        raise SealedPayloadError("invalid_operation_encryption_key") from None
    return {"sealed": token.decode()}


def unseal(payload: dict[str, Any], key: str | None) -> dict[str, Any]:
    token = payload.get("sealed")
    if not isinstance(token, str) or len(payload) != 1 or not key:
        return payload
    try:
        value = json.loads(Fernet(key.encode()).decrypt(token.encode()))
    except (InvalidToken, ValueError, TypeError, UnicodeError):
        raise SealedPayloadError("invalid_sealed_operation") from None
    if not isinstance(value, dict):
        raise SealedPayloadError("invalid_sealed_operation")
    return value
