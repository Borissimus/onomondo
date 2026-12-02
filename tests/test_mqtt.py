import json
import queue
import socket
import ssl
import time
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sgp32.mqtt import BackendMessaging
from sgp32.storage import Device, DeviceCommand, Observation, Outbox
from sgp32.worker import Worker
from sgp32_agent.commands import CommandStore, Dispatcher
from sgp32_agent.modem import ModemDiagnostics, SimulatedModem
from sgp32_agent.serial_transport import SerialTransport
from sgp32_common.messages import envelope, now_iso
from sqlalchemy import select

from tests.conftest import EID, SUCCESS
from tests.support.broker import receive, wait_for
from tests.support.modem import PTYModem


def test_presence_preserves_diagnostics_only_for_current_session(backend, db):
    client, _, _ = backend
    client.post("/api/v1/euiccs/sync")
    client.post("/api/v1/devices", json={"device_id": "device-a", "name": "A", "eid": EID})
    messaging = BackendMessaging(db, Mock())
    session_id = str(uuid4())

    def presence(state):
        assert messaging.receive(
            "devices/device-a/status",
            json.dumps(
                {
                    "schemaVersion": 1,
                    "state": state,
                    "sessionId": session_id,
                    "timestamp": now_iso(),
                }
            ).encode(),
        )

    def state():
        with db.session() as session:
            return session.scalar(select(Device).where(Device.device_id == "device-a")).state

    presence("online")
    assert state() == "online_unregistered"
    observation = ModemDiagnostics(SimulatedModem()).collect()
    assert messaging.receive(
        "devices/device-a/telemetry/modem",
        json.dumps(
            envelope(
                "modem.telemetry",
                {**observation, "commandId": str(uuid4()), "status": "succeeded"},
                str(uuid4()),
            )
        ).encode(),
    )
    assert state() == "data_connected"
    presence("online")
    assert state() == "data_connected"
    session_id = str(uuid4())
    presence("online")
    assert state() == "online_unregistered"
    presence("offline")
    assert state() == "offline"
    presence("online")
    assert state() == "online_unregistered"


def test_messaging_retention_removes_only_expired_delivered_data(backend, db, monkeypatch):
    client, _, _ = backend
    client.post("/api/v1/euiccs/sync")
    client.post("/api/v1/devices", json={"device_id": "device-a", "name": "A", "eid": EID})
    now = 10_000.0
    with db.session() as session:
        session.add_all(
            [
                Outbox(topic="old/delivered", payload={}, delivered=True, created_at=now - 200),
                Outbox(topic="old/pending", payload={}, delivered=False, created_at=now - 200),
                Outbox(topic="new/delivered", payload={}, delivered=True, created_at=now - 50),
                Observation(
                    message_id=str(uuid4()),
                    device_id="device-a",
                    payload={},
                    observed_at=now - 200,
                ),
                Observation(
                    message_id=str(uuid4()),
                    device_id="device-a",
                    payload={},
                    observed_at=now - 50,
                ),
            ]
        )
    bus = Mock()
    bus.connected.is_set.return_value = False
    bus.inbox = queue.Queue()
    messaging = BackendMessaging(
        db,
        bus,
        outbox_retention=100,
        observation_retention=100,
        cleanup_interval=60,
    )
    monkeypatch.setattr("sgp32.mqtt.time.time", lambda: now)
    messaging.flush()
    with db.session() as session:
        assert {row.topic for row in session.scalars(select(Outbox))} == {
            "old/pending",
            "new/delivered",
        }
        observations = list(session.scalars(select(Observation)))
        assert len(observations) == 1 and observations[0].observed_at == now - 50


@pytest.mark.broker
def test_tls_ca_hostname_and_authentication(broker):
    factory, root, port = broker
    context = ssl.create_default_context(cafile=str(root / "ca.crt"))
    with socket.create_connection(("127.0.0.1", port)) as raw:
        with pytest.raises(ssl.SSLCertVerificationError):
            context.wrap_socket(raw, server_hostname="127.0.0.1")
    context = ssl.create_default_context()
    with socket.create_connection(("127.0.0.1", port)) as raw:
        with pytest.raises(ssl.SSLCertVerificationError):
            context.wrap_socket(raw, server_hostname="localhost")
    bad = factory("device-a", password="wrong-test-password", start=False)
    rejected = []
    bad.client.on_connect = lambda client, userdata, flags, reason, properties: rejected.append(
        reason
    )
    bad.client.connect("localhost", port, 30)
    bad.client.loop_start()
    wait_for(lambda: bool(rejected))
    assert rejected[0].is_failure
    assert not bad.connected.is_set()
    bad.stop()
    anonymous = factory("device-a", start=False)
    anonymous.client.username_pw_set(None)
    rejected.clear()
    anonymous.client.on_connect = lambda client, userdata, flags, reason, properties: (
        rejected.append(reason)
    )
    anonymous.start()
    wait_for(lambda: bool(rejected))
    assert rejected[0].is_failure
    anonymous.stop()


@pytest.mark.broker
def test_acl_isolation_and_lwt(broker):
    factory, _, _ = broker
    backend, second = factory("backend"), factory("device-b")
    offline = {
        "schemaVersion": 1,
        "state": "offline",
        "sessionId": str(uuid4()),
        "timestamp": now_iso(),
    }
    first = factory("device-a", will=("devices/device-a/status", offline))
    backend.subscribe("devices/+/status")
    first.subscribe("devices/device-b/commands")
    second.subscribe("devices/device-b/commands")
    time.sleep(0.2)
    first.publish("devices/device-a/status", {**offline, "state": "online"}, retain=True)
    assert receive(backend, "devices/device-a/status")[0]["state"] == "online"
    first.publish("devices/device-b/status", {**offline, "state": "online"})
    with pytest.raises(AssertionError, match="message timeout"):
        receive(backend, "devices/device-b/status", 0.3)
    backend.publish("devices/device-b/commands", {"probe": True})
    assert receive(second, "devices/device-b/commands")[0] == {"probe": True}
    with pytest.raises(AssertionError, match="message timeout"):
        receive(first, "devices/device-b/commands", 0.3)
    first.client._reconnect_on_failure = False
    sock = first.client.socket()
    sock.shutdown(socket.SHUT_RDWR)
    sock.close()
    assert receive(backend, "devices/device-a/status")[0]["state"] == "offline"
    observer = factory("backend")
    observer.subscribe("devices/device-a/status")
    value, retained = receive(observer, "devices/device-a/status")
    assert value["state"] == "offline" and retained


@pytest.mark.broker
def test_rest_mqtt_pty_result_and_operation_loop(broker, backend, db, settings, tmp_path):
    factory, _, _ = broker
    client, fake, upstream = backend
    client.post("/api/v1/euiccs/sync")
    client.post("/api/v1/devices", json={"device_id": "device-a", "name": "A", "eid": EID})
    backend_bus, agent_bus = factory("backend"), factory("device-a")
    messaging = BackendMessaging(db, backend_bus)
    agent_bus.subscribe("devices/device-a/commands")
    agent_bus.subscribe("devices/device-a/esim/operations/+")
    time.sleep(0.2)
    simulated = SimulatedModem()

    def respond(modem, value):
        modem.respond("\r\n" + "\r\n".join(simulated.send_command(value)) + "\r\nOK\r\n")

    pty_modem = PTYModem(respond)
    transport = SerialTransport(pty_modem.path)
    dispatcher = Dispatcher(
        "device-a", ModemDiagnostics(transport), CommandStore(tmp_path / "dedupe.db")
    )
    try:
        response = client.post("/api/v1/devices/device-a/commands/diagnostics")
        command_id = response.json()["commandId"]
        messaging.flush()
        message, retained = receive(agent_bus, "devices/device-a/commands")
        result = dispatcher.dispatch(
            "devices/device-a/commands", json.dumps(message).encode(), retained
        )
        topic = f"devices/device-a/commands/{command_id}/result"
        agent_bus.publish(topic, result)
        wait_for(lambda: not backend_bus.inbox.empty())
        messaging.flush()
        stored = client.get("/api/v1/device-commands/" + command_id).json()
        assert stored["state"] == "succeeded"
        assert stored["result"]["registration"] == "registered_roaming"
        commands_before_replay = len(pty_modem.commands)
        backend_bus.publish("devices/device-a/commands", message)
        replay, retained = receive(agent_bus, "devices/device-a/commands")
        duplicate = dispatcher.dispatch(
            "devices/device-a/commands", json.dumps(replay).encode(), retained
        )
        assert duplicate["payload"]["reason"] == "duplicate"
        assert len(pty_modem.commands) == commands_before_replay
        agent_bus.publish(topic, duplicate)
        wait_for(lambda: not backend_bus.inbox.empty())
        messaging.flush()
        with db.session() as s:
            assert s.get(DeviceCommand, command_id).state == "succeeded"
            assert len(list(s.scalars(select(Observation)))) == 1
        op = client.post(f"/api/v1/euiccs/{EID}/profiles/refresh").json()["operationId"]
        fake.states = [SUCCESS]
        worker, now = Worker(db, upstream, settings), time.time()
        worker.tick(now)
        worker.tick(now + 15)
        messaging.flush()
        topic = f"devices/device-a/esim/operations/{op}"
        assert receive(agent_bus, topic)[0]["payload"]["state"] == "queued"
        assert receive(agent_bus, topic)[0]["payload"]["state"] == "succeeded"
        assert not messaging.receive(
            "devices/device-b/commands/" + command_id + "/result", json.dumps(result).encode()
        )
        assert not messaging.receive("devices/device-a/telemetry/modem", b"x" * 32769)
        assert not messaging.receive("devices/device-a/status", b"{bad")
    finally:
        transport.close()
        pty_modem.close()


@pytest.mark.broker
def test_payload_size_is_bounded(broker):
    factory, _, _ = broker
    agent = factory("device-a")
    with pytest.raises(ValueError, match="payload_too_large"):
        agent.publish("devices/device-a/telemetry/modem", {"data": "x" * 32769})
