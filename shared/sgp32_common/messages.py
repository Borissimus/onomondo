import json
from datetime import UTC, datetime
from typing import Any, Literal, Protocol
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

MAX_PAYLOAD = 32768


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Envelope(StrictModel):
    schemaVersion: Literal[1] = 1
    messageId: UUID
    timestamp: AwareDatetime
    correlationId: UUID
    type: str = Field(min_length=1, max_length=128, pattern=r"^[a-z0-9._-]+$")
    payload: dict[str, Any]


class DiagnosticsRequest(StrictModel):
    commandId: UUID
    createdAt: AwareDatetime
    expiresAt: AwareDatetime
    includeSensitiveIdentifiers: bool = False


class OperatorInfo(StrictModel):
    name: str | None = Field(default=None, max_length=128)
    mcc: str | None = Field(default=None, pattern=r"^[0-9]{3}$")
    mnc: str | None = Field(default=None, pattern=r"^[0-9]{2,3}$")


class SignalInfo(StrictModel):
    csq: int | None = Field(default=None, ge=0, le=31)


class IdentifierInfo(StrictModel):
    iccid: Literal["[REDACTED]", "unavailable"] = "unavailable"
    profileSuffix: str | None = Field(default=None, pattern=r"^[0-9]{6}$")
    imsi: Literal["[REDACTED]", "not_collected", "unavailable"] = "not_collected"


class DiagnosticsResult(StrictModel):
    commandId: UUID
    status: Literal["succeeded", "failed", "rejected"]
    reason: str | None = Field(default=None, max_length=128)
    registration: str = Field(default="unknown", max_length=64)
    operator: OperatorInfo = Field(default_factory=OperatorInfo)
    packetAttached: bool = False
    pdpActive: bool = False
    roaming: bool = False
    functionality: int | None = Field(default=None, ge=0, le=4)
    accessTechnology: str | None = Field(default=None, max_length=32)
    signal: SignalInfo = Field(default_factory=SignalInfo)
    ipAddresses: list[str] = Field(default_factory=list, max_length=16)
    errors: list[str] = Field(default_factory=list, max_length=32)
    identity: str | None = Field(default=None, max_length=256)
    simReady: bool = False
    pdpContexts: list[str] = Field(default_factory=list, max_length=16)
    # Agent always masks identifiers on MQTT. Explicit IMSI collection is local only.
    identifiers: IdentifierInfo = Field(default_factory=IdentifierInfo)


class Presence(StrictModel):
    schemaVersion: Literal[1] = 1
    state: Literal["online", "offline"]
    sessionId: UUID
    timestamp: AwareDatetime


def now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def envelope(kind: str, payload: dict[str, Any], correlation: str) -> dict[str, Any]:
    return {
        "schemaVersion": 1,
        "messageId": str(uuid4()),
        "timestamp": now_iso(),
        "correlationId": correlation,
        "type": kind,
        "payload": payload,
    }


def decode(raw: bytes) -> Envelope:
    if len(raw) > MAX_PAYLOAD:
        raise ValueError("payload_too_large")
    return Envelope.model_validate_json(raw)


def encode(value: dict[str, Any]) -> bytes:
    raw = json.dumps(value, separators=(",", ":"), allow_nan=False).encode()
    if len(raw) > MAX_PAYLOAD:
        raise ValueError("payload_too_large")
    return raw


class MessageBus(Protocol):
    def publish(self, topic: str, payload: dict[str, Any], *, retain: bool = False) -> None: ...
    def subscribe(self, topic: str) -> None: ...
