# Onomondo SGP.32 IoT management system

This repository implements secure management of Onomondo SGP.32 eUICCs from a
VPS, with device diagnostics transported over MQTT over TLS. No Onomondo API key
or production credential is tracked in Git.

## Components

- `backend/` — management API, Onomondo client, policy, durable order worker,
  PostgreSQL state/audit trail and MQTT integration.
- `device-agent/` — portable Python reference agent for a SIMCom A76XX over
  UART, supporting host-network and modem-native MQTTS transports.
- `shared/` — versioned message and MQTT contracts shared by backend and agent.
- `deploy/` — hardened Docker Compose/systemd, Mosquitto and Caddy deployment.
- `onomondo-api/` — detailed Ukrainian API reference and controlled Bash clients.
- `tools/` — bounded operator diagnostics and maintenance commands.
- `tests/` — deterministic unit/integration tests plus explicit hardware and
  disposable-PostgreSQL modes.

## Documentation

- [Architecture](docs/ARCHITECTURE.md) and [requirements](docs/SPEC.md)
- [Security model](docs/SECURITY.md)
- [Management REST API](docs/API_CONTRACT.md) and [MQTT contract](docs/MQTT_CONTRACT.md)
- [VPS/operator runbook](docs/OPERATIONS.md)
- [Device application and MCU boundary](docs/DEVICE_APP.md)
- [Local Docker development](docs/LOCAL_DOCKER.md)
- [Development](docs/DEVELOPMENT.md), [tests](tests/README.md), and
  [operator tools](tools/README.md)
- [Validated system summary](docs/SYSTEM_VALIDATION_SUMMARY_UK.md)
- [Onomondo API reference and manual clients](onomondo-api/README.md)

Sanitized physical results are retained under `docs/evidence/`; planning drafts
and raw command logs are intentionally not part of the maintained documentation.

## Verified scope

- Five organization eUICCs can be synchronized through the hosted API.
- Read-only eIM, eUICC, PSMO, eCO, EDR and cross-facility order views were
  exercised against physical supplied eUICCs.
- Disposable profiles were downloaded, enabled, rolled back, deleted while
  disabled, downloaded again and switched successfully after CMP activation.
- A physical SIMCom A7670E carried authenticated MQTTS commands/results between
  the reference agent and the VPS.
- The backend keeps the organization credential server-side, serializes work per
  EID, validates terminal outcomes and preserves a local audit trail.

This does not claim formal GSMA conformance. Onomondo reported ongoing work
toward SGP.33-3 validation and that HTTPS/ASN.1 are available while CoAP/JSON
bindings remain outside the validated beta path.

## Safety boundaries

- The IoT device never receives the organization Onomondo API key.
- The device agent exposes no arbitrary AT, APDU or upstream JSON bridge.
- `done` is not success; every operation must validate its typed `outcome`.
- State-changing operations require policy, idempotency, per-EID serialization,
  explicit authorization and post-operation reconciliation.
- A known working baseline profile must be preserved during lifecycle tests.
- eIM trust changes, default SM-DP+ changes and eUICC master-data changes require
  a separately approved recovery runbook.

## Local development

```sh
uv sync --locked
uv run pytest -q
uv run python deploy/local/manage.py up
uv run python deploy/local/manage.py smoke
```

The local stack uses generated credentials, synthetic eUICCs and a simulated
device. It does not load a real Onomondo credential. See
[Local Docker deployment](docs/LOCAL_DOCKER.md) before starting it.

For raw hosted-API study, inspect commands first:

```sh
onomondo-api/run.sh --help
```

Keep checkout-local secrets only in mode-`0600` files under `.local/`; use the
production secret store for deployed services.
Review API output before saving it: responses can contain EIDs, ICCIDs,
certificates, activation codes and opaque diagnostic data.
