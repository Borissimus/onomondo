"""Validated device-agent configuration."""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sgp32_common.mqtt import MqttSettings


class AgentSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AGENT_", env_file=None, extra="ignore", hide_input_in_errors=True
    )
    device_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    serial_port: str = Field(default="/dev/ttyUSB2", min_length=1, max_length=256)
    baud: int = Field(default=115200, ge=1200, le=4_000_000)
    command_db: Path = Path(".local/data/agent-commands.db")
    simulate: bool = False
    allow_imsi: bool = False
    telemetry_interval: float = Field(default=60, ge=15)
    network_transport: Literal["host", "modem"] = "host"


def load_settings() -> tuple[AgentSettings, MqttSettings]:
    agent = AgentSettings()
    mqtt = MqttSettings()
    if mqtt.username != agent.device_id:
        raise ValueError("MQTT identity must match device ID")
    return agent, mqtt
