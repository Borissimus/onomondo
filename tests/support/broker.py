import json
import os
import queue
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import pytest
from sgp32_common.mqtt import MqttBus, MqttSettings


def wait_for(predicate, timeout=5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError("condition timeout")


def receive(bus, topic, timeout=5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            actual, raw, retained = bus.inbox.get(timeout=0.1)
            if actual == topic:
                return json.loads(raw), retained
        except queue.Empty:
            pass
    raise AssertionError("message timeout for " + topic)


@pytest.fixture(scope="module")
def broker(tmp_path_factory):
    mosquitto = shutil.which("mosquitto")
    passwd = shutil.which("mosquitto_passwd")
    if not mosquitto or not passwd or not shutil.which("openssl"):
        pytest.skip("Local Mosquitto, mosquitto_passwd and openssl required")
    root = tmp_path_factory.mktemp("mqtt-tls")
    # Ubuntu confines /usr/sbin/mosquitto with AppArmor, which prevents the
    # package binary from reading pytest's private temporary directory. A test-
    # local copy has no system AppArmor attachment and still exercises the same
    # broker build and libraries.
    if sys.platform.startswith("linux"):
        test_mosquitto = root / "mosquitto-test"
        shutil.copy2(mosquitto, test_mosquitto)
        mosquitto = str(test_mosquitto)

    def run(*args):
        subprocess.run(args, cwd=root, check=True, capture_output=True)

    run(
        "openssl",
        "req",
        "-x509",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-days",
        "1",
        "-keyout",
        "ca.key",
        "-out",
        "ca.crt",
        "-subj",
        "/CN=SGP32 test CA",
        "-addext",
        "keyUsage=critical,keyCertSign,cRLSign",
        "-addext",
        "basicConstraints=critical,CA:TRUE",
        "-addext",
        "subjectKeyIdentifier=hash",
    )
    run(
        "openssl",
        "req",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-keyout",
        "server.key",
        "-out",
        "server.csr",
        "-subj",
        "/CN=localhost",
    )
    (root / "extensions").write_text(
        "subjectAltName=DNS:localhost\n"
        "extendedKeyUsage=serverAuth\n"
        "subjectKeyIdentifier=hash\n"
        "authorityKeyIdentifier=keyid,issuer\n"
    )
    run(
        "openssl",
        "x509",
        "-req",
        "-in",
        "server.csr",
        "-CA",
        "ca.crt",
        "-CAkey",
        "ca.key",
        "-CAcreateserial",
        "-days",
        "1",
        "-extfile",
        "extensions",
        "-out",
        "server.crt",
    )
    passwords = {name: str(uuid4()) for name in ("backend", "device-a", "device-b")}
    password_file = root / "passwords"
    password_file.write_text("".join(f"{user}:{value}\n" for user, value in passwords.items()))
    run(passwd, "-U", str(password_file))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    config = Path("deploy/mosquitto/mosquitto.conf").read_text()
    config = config.replace("listener 8883", f"listener {port} 127.0.0.1")
    config = config.replace("/mosquitto/secrets/", str(root) + "/")
    config = config.replace("/mosquitto/config/acl", str(Path("deploy/mosquitto/acl").resolve()))
    config = config.replace("persistence true", "persistence false")
    config = config.replace("persistence_location /mosquitto/data/", "")
    if os.getuid() == 0:
        config += "\nuser root\n"
    (root / "mosquitto.conf").write_text(config)
    broker_log_path = root / "mosquitto.stderr.log"
    broker_log = broker_log_path.open("w")
    process = subprocess.Popen(
        [mosquitto, "-c", str(root / "mosquitto.conf")],
        stdout=subprocess.DEVNULL,
        stderr=broker_log,
        text=True,
    )

    def listening():
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return True
        except OSError:
            if process.poll() is not None:
                broker_log.flush()
                stderr = broker_log_path.read_text().strip()
                broker_log.close()
                raise AssertionError(
                    f"Mosquitto startup failed (exit {process.returncode}): {stderr}"
                ) from None
            return False

    try:
        wait_for(listening)
    except BaseException:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=5)
        if not broker_log.closed:
            broker_log.close()
        raise
    clients = []

    def factory(user, *, host="localhost", password=None, will=None, start=True):
        settings = MqttSettings(
            host=host,
            port=port,
            ca=root / "ca.crt",
            username=user,
            password=password or passwords[user],
        )
        bus = MqttBus(settings, "test-" + str(uuid4()), will)
        clients.append(bus)
        if start:
            bus.start()
            wait_for(bus.connected.is_set)
        return bus

    try:
        yield factory, root, port
    finally:
        try:
            for bus in clients:
                bus.stop()
        finally:
            process.terminate()
            process.wait(timeout=5)
            broker_log.close()
