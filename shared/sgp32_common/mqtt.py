import logging
import queue
import re
import ssl
import threading
import time
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from sgp32_common.messages import MAX_PAYLOAD, encode
from sgp32_common.security import register_secret


class MqttSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MQTT_", env_file=None, hide_input_in_errors=True, extra="ignore"
    )
    host: str = Field(min_length=1, max_length=253, pattern=r"^\S+$")
    port: int = Field(default=8883, ge=1, le=65535)
    ca: Path
    username: str = Field(min_length=1, max_length=128, pattern=r"^[^\x00-\x20\x7f]+$")
    password: SecretStr | None = None
    password_file: Path | None = None

    @model_validator(mode="after")
    def validate_secret(self) -> "MqttSettings":
        if self.password_file and self.password:
            raise ValueError("Use either MQTT password or password file, not both")
        if self.password_file:
            path = self.password_file.resolve()
            if path.name == "api-keys.md":
                raise ValueError("Forbidden secret source")
            try:
                self.password = SecretStr(path.read_text().strip())
            except OSError:
                raise ValueError("MQTT secret unavailable") from None
        if not self.password or not self.password.get_secret_value():
            raise ValueError("MQTT password required")
        if not self.ca.is_file() or not self.username or not self.host:
            raise ValueError("MQTT TLS and identity configuration required")
        register_secret(self.password.get_secret_value())
        return self


def validate_client_id(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        raise ValueError("invalid_mqtt_client_id")
    return value


def validate_topic(value: str, *, publish: bool = False) -> str:
    if not value or "\x00" in value or len(value.encode()) > 1024:
        raise ValueError("invalid_mqtt_topic")
    if publish and ("+" in value or "#" in value):
        raise ValueError("invalid_mqtt_publish_topic")
    return value


class MqttBus:
    def __init__(
        self, settings: MqttSettings, client_id: str, will: tuple[str, dict[str, Any]] | None = None
    ):
        self.settings = settings
        validate_client_id(client_id)
        self.inbox: queue.Queue[tuple[str, bytes, bool]] = queue.Queue(maxsize=256)
        self.connected = threading.Event()
        self.subscriptions: set[str] = set()
        self._last_inbox_warning = 0.0
        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=client_id,
            protocol=mqtt.MQTTv311,
            clean_session=True,
        )
        assert settings.password
        self.client.username_pw_set(settings.username, settings.password.get_secret_value())
        context = ssl.create_default_context(cafile=str(settings.ca))
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.check_hostname = True
        context.verify_mode = ssl.CERT_REQUIRED
        self.client.tls_set_context(context)
        self.client.reconnect_delay_set(min_delay=1, max_delay=60)
        self.client.max_queued_messages_set(256)
        if will:
            self.client.will_set(
                validate_topic(will[0], publish=True), encode(will[1]), qos=1, retain=True
            )
        self.client.on_connect = self._connect
        self.client.on_connect_fail = self._connect_fail
        self.client.on_disconnect = self._disconnect
        self.client.on_message = self._message

    def _connect(
        self, client: mqtt.Client, userdata: Any, flags: Any, reason: Any, properties: Any
    ) -> None:
        if reason.is_failure:
            self.connected.clear()
            logging.warning("mqtt_connect_rejected reason=%s", reason)
            return
        for topic in self.subscriptions:
            client.subscribe(topic, qos=1)
        self.connected.set()
        logging.info("mqtt_connected")

    def _connect_fail(self, client: mqtt.Client, userdata: Any) -> None:
        self.connected.clear()
        logging.warning("mqtt_connect_failed")

    def _disconnect(
        self, client: mqtt.Client, userdata: Any, flags: Any, reason: Any, properties: Any
    ) -> None:
        self.connected.clear()
        if reason.is_failure:
            logging.warning("mqtt_disconnected reason=%s", reason)
        else:
            logging.info("mqtt_disconnected")

    def _message(self, client: mqtt.Client, userdata: Any, message: mqtt.MQTTMessage) -> None:
        if len(message.payload) > MAX_PAYLOAD:
            return
        try:
            self.inbox.put_nowait((message.topic, message.payload, message.retain))
        except queue.Full:
            now = time.monotonic()
            if now - self._last_inbox_warning >= 60:
                logging.warning("mqtt_inbox_full")
                self._last_inbox_warning = now

    def start(self) -> None:
        self.client.connect_async(self.settings.host, self.settings.port, keepalive=30)
        self.client.loop_start()

    def stop(self) -> None:
        self.client.disconnect()
        self.client.loop_stop()

    def subscribe(self, topic: str) -> None:
        validate_topic(topic)
        self.subscriptions.add(topic)
        if self.connected.is_set():
            self.client.subscribe(topic, qos=1)

    def publish(self, topic: str, payload: dict[str, Any], *, retain: bool = False) -> None:
        validate_topic(topic, publish=True)
        if not self.connected.is_set():
            raise ConnectionError("mqtt_unavailable")
        result = self.client.publish(topic, encode(payload), qos=1, retain=retain)
        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            raise ConnectionError("mqtt_publish_failed")
        result.wait_for_publish(timeout=5)
        if not result.is_published():
            raise ConnectionError("mqtt_publish_unconfirmed")
