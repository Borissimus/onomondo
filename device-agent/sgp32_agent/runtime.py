"""Persistent device-agent runtime loop."""

import queue
import time
from typing import Any
from uuid import uuid4

from sgp32_common.messages import envelope, now_iso
from sgp32_common.mqtt import MqttBus, MqttSettings

from sgp32_agent.commands import CommandStore, Dispatcher
from sgp32_agent.config import AgentSettings
from sgp32_agent.modem import ModemDiagnostics, SimulatedModem
from sgp32_agent.modem_mqtt import ModemMqttBus
from sgp32_agent.serial_transport import ModemError, SerialTransport


def run(settings: AgentSettings, mqtt_settings: MqttSettings) -> None:
    if mqtt_settings.username != settings.device_id:
        raise ValueError("MQTT identity must match device ID")
    session = str(uuid4())
    presence: dict[str, Any] = {
        "schemaVersion": 1,
        "state": "offline",
        "sessionId": session,
        "timestamp": now_iso(),
    }
    root = f"devices/{settings.device_id}"
    urcs: queue.Queue[str] = queue.Queue(maxsize=128)
    modem_bus: ModemMqttBus | None = None

    def urc(line: str) -> None:
        if modem_bus is not None:
            modem_bus.handle_urc(line)
            return
        try:
            urcs.put_nowait(line)
        except queue.Full:
            pass

    transport = SerialTransport(settings.serial_port, settings.baud, urc)
    if settings.network_transport == "modem":
        if settings.simulate:
            raise ValueError("modem transport cannot be simulated")
        modem_bus = ModemMqttBus(
            transport,
            mqtt_settings,
            "agent-" + settings.device_id,
            (root + "/status", presence),
            on_urc=lambda line: urcs.put_nowait(line) if not urcs.full() else None,
        )
        bus: MqttBus | ModemMqttBus = modem_bus
    else:
        bus = MqttBus(mqtt_settings, "agent-" + settings.device_id, (root + "/status", presence))
    modem = ModemDiagnostics(
        SimulatedModem() if settings.simulate else transport, allow_imsi=settings.allow_imsi
    )
    dispatcher = Dispatcher(settings.device_id, modem, CommandStore(settings.command_db))

    def disconnected() -> None:
        if modem_bus is not None:
            modem_bus.connected.clear()

    bus.subscribe(root + "/commands")
    bus.start()
    next_telemetry = 0.0
    online = False
    try:
        while True:
            if not bus.connected.wait(timeout=1):
                online = False
                continue
            if not online:
                try:
                    bus.publish(
                        root + "/status",
                        {**presence, "state": "online", "timestamp": now_iso()},
                        retain=True,
                    )
                    online = True
                except (ConnectionError, RuntimeError, ModemError):
                    disconnected()
                    time.sleep(1)
                    continue
            try:
                topic, raw, retained = bus.inbox.get(timeout=0.1)
                result = dispatcher.dispatch(topic, raw, retained)
                if result:
                    bus.publish(
                        root + "/commands/" + result["payload"]["commandId"] + "/result",
                        result,
                    )
            except queue.Empty:
                pass
            except (ConnectionError, RuntimeError, ModemError):
                disconnected()
                online = False
            if time.monotonic() >= next_telemetry:
                observation = modem.collect()
                try:
                    bus.publish(
                        root + "/telemetry/modem",
                        envelope(
                            "modem.telemetry",
                            {"commandId": str(uuid4()), **observation},
                            str(uuid4()),
                        ),
                    )
                    bus.publish(
                        root + "/status",
                        {**presence, "state": "online", "timestamp": now_iso()},
                        retain=True,
                    )
                except (ConnectionError, RuntimeError, ModemError):
                    disconnected()
                    online = False
                next_telemetry = time.monotonic() + settings.telemetry_interval
            for _ in range(32):
                try:
                    line = urcs.get_nowait()
                    bus.publish(
                        root + "/events/modem",
                        envelope("modem.event", {"line": line}, str(uuid4())),
                    )
                except queue.Empty:
                    break
                except (ConnectionError, RuntimeError, ModemError):
                    disconnected()
                    break
    finally:
        try:
            if bus.connected.is_set():
                bus.publish(root + "/status", {**presence, "timestamp": now_iso()}, retain=True)
        finally:
            bus.stop()
            transport.close()
