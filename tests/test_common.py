import json
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sgp32_common.messages import DiagnosticsResult, decode, envelope
from sgp32_common.mqtt import MqttBus, MqttSettings, validate_client_id, validate_topic
from sgp32_common.security import scrub


def test_diagnostics_contract_is_strict_and_json_compatible():
    result = DiagnosticsResult.model_validate(
        {
            "commandId": str(uuid4()),
            "status": "succeeded",
            "operator": {"mcc": "255", "mnc": "06"},
            "signal": {"csq": 23},
            "identifiers": {
                "iccid": "[REDACTED]",
                "profileSuffix": "000001",
                "imsi": "not_collected",
            },
        }
    )
    assert result.model_dump(mode="json")["operator"] == {
        "name": None,
        "mcc": "255",
        "mnc": "06",
    }
    with pytest.raises(ValidationError):
        DiagnosticsResult.model_validate(
            {"commandId": str(uuid4()), "status": "succeeded", "signal": {"csq": 99}}
        )


def test_envelope_type_is_bounded():
    valid = envelope("modem.telemetry", {}, str(uuid4()))
    assert decode(json.dumps(valid).encode()).type == "modem.telemetry"
    valid["type"] = "invalid type"
    with pytest.raises(ValidationError):
        decode(json.dumps(valid).encode())


def test_mqtt_settings_reject_ambiguous_or_malformed_identity(tmp_path):
    ca = tmp_path / "ca.crt"
    ca.write_text("public")
    password = tmp_path / "password"
    password.write_text("private")
    with pytest.raises(ValidationError, match="either MQTT password or password file"):
        MqttSettings(
            host="broker.example",
            ca=ca,
            username="device-a",
            password="private",
            password_file=password,
        )
    for field, value in (("host", "bad host"), ("username", "bad user")):
        values = {"host": "broker.example", "ca": ca, "username": "device-a", "password": "x"}
        values[field] = value
        with pytest.raises(ValidationError):
            MqttSettings(**values)


def test_mqtt_client_and_topic_bounds(tmp_path):
    assert validate_client_id("agent-device-a") == "agent-device-a"
    assert validate_topic("devices/+/status") == "devices/+/status"
    with pytest.raises(ValueError, match="invalid_mqtt_client_id"):
        validate_client_id("bad client")
    with pytest.raises(ValueError, match="invalid_mqtt_publish_topic"):
        validate_topic("devices/+/status", publish=True)

    ca = tmp_path / "ca.crt"
    ca.write_text("public")
    settings = MqttSettings(host="broker.example", ca=ca, username="device-a", password="x")
    with pytest.raises(ValueError, match="invalid_mqtt_client_id"):
        MqttBus(settings, "bad client")


def test_scrub_handles_immutable_collections():
    result = scrub(("imsi=001010123456789", {"password=private"}))
    rendered = json.dumps(result)
    assert "001010123456789" not in rendered
    assert "private" not in rendered
