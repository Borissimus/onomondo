import argparse
import json
import logging
import os
from pathlib import Path
from typing import Any

from pydantic import ValidationError as PydanticValidationError
from sgp32_common.mqtt import MqttSettings
from sgp32_common.security import configure_logging

from sgp32_agent.config import AgentSettings, load_settings
from sgp32_agent.modem import ModemDiagnostics, SimulatedModem
from sgp32_agent.runtime import run
from sgp32_agent.serial_transport import SerialTransport


def check(settings: AgentSettings, mqtt_settings: MqttSettings) -> dict[str, Any]:
    """Validate deployment inputs without connecting or printing secrets."""
    serial_ready = settings.simulate or (
        Path(settings.serial_port).exists() and os.access(settings.serial_port, os.R_OK | os.W_OK)
    )
    command_parent = settings.command_db.expanduser().resolve().parent
    state_ready = command_parent.is_dir() and os.access(command_parent, os.W_OK)
    status = "ready" if serial_ready and state_ready else "not_ready"
    return {
        "status": status,
        "deviceId": settings.device_id,
        "simulation": settings.simulate,
        "networkTransport": settings.network_transport,
        "serialReady": serial_ready,
        "stateDirectoryReady": state_ready,
        "mqtt": {
            "host": mqtt_settings.host,
            "port": mqtt_settings.port,
            "identityMatchesDevice": mqtt_settings.username == settings.device_id,
            "caReadable": mqtt_settings.ca.is_file() and os.access(mqtt_settings.ca, os.R_OK),
            "credentialLoaded": bool(mqtt_settings.password),
        },
    }


def diagnostics(settings: AgentSettings) -> dict[str, Any]:
    """Collect one sanitized local modem observation without MQTT."""
    transport = SerialTransport(settings.serial_port, settings.baud)
    modem = ModemDiagnostics(
        SimulatedModem() if settings.simulate else transport,
        allow_imsi=settings.allow_imsi,
    )
    try:
        return modem.collect(False)
    finally:
        transport.close()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Secure SIMCom A76XX MQTT device agent")
    parser.add_argument(
        "command",
        choices=("run", "check", "diagnostics"),
        nargs="?",
        default="run",
        help="run the agent, validate deployment, or collect local sanitized diagnostics",
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    configure_logging()
    try:
        command = _parser().parse_args(argv).command
        if command == "diagnostics":
            result = diagnostics(AgentSettings())
            print(json.dumps(result, separators=(",", ":"), sort_keys=True))
            if result["status"] != "succeeded":
                raise SystemExit(1)
            return
        agent, mqtt = load_settings()
        if command == "check":
            result = check(agent, mqtt)
            print(json.dumps(result, separators=(",", ":"), sort_keys=True))
            if result["status"] != "ready":
                raise SystemExit(1)
            return
        run(agent, mqtt)
    except KeyboardInterrupt:
        return
    except (OSError, PydanticValidationError, ValueError):
        logging.error("agent_startup_failed")
        raise SystemExit(2) from None
    except Exception:
        logging.error("agent_stopped_configuration_or_dependency_error")
        raise SystemExit(1) from None
