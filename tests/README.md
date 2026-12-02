# Test suite

The default suite is deterministic and does not contact the hosted Onomondo API.
Fixtures use temporary SQLite databases, generated TLS credentials, mock HTTP
transports and pseudo-terminal modems.

Run the complete available suite:

```sh
uv run pytest -q
```

Markers identify tests with additional dependencies:

- `integration` — multiple local components, still no production service;
- `broker` — a real local Mosquitto, `mosquitto_passwd` and OpenSSL;
- `postgres` — an explicitly confirmed disposable PostgreSQL database;
- `hardware` — an explicitly selected physical UART modem, plus local broker.

Fast tests without external binaries or hardware:

```sh
uv run pytest -q -m "not broker and not postgres and not hardware"
```

PostgreSQL concurrency and migration test:

```sh
TEST_POSTGRES_URL='postgresql+psycopg://.../disposable_test_db' \
TEST_POSTGRES_CONFIRM_DISPOSABLE=yes \
uv run pytest -q -m postgres
```

Read-only physical modem test:

```sh
TEST_HARDWARE_PORT=/dev/ttyUSB2 uv run pytest -q -m hardware -s
```

Never point `TEST_POSTGRES_URL` at an operator database. Hardware tests are
opt-in and must use the explicitly selected UART; ordinary CI never opens a
physical serial port. Tests requiring secrets generate disposable credentials
or use obvious test-only values.
