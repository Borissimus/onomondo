# Architecture

The production device boundary and MCU portability rules are documented in
[`DEVICE_APP.md`](DEVICE_APP.md). The hosted API and Onomondo credentials remain
server-side; device implementations conform to the MQTT/JSON contract.

## Trust boundaries

```text
Operator browser/CLI
        |
        | HTTPS + operator authentication
        v
VPS -------------------------------------------------------------+
| Management API                                                  |
| Policy service -- Database -- Audit log                          |
|        |                    ^                                    |
|        v                    |                                    |
| Onomondo client <---- Order worker                               |
|        |                                                         |
|        +---- HTTPS/Bearer ----> Onomondo REST API                |
|                                                                  |
| MQTT publisher/subscriber ----> Mosquitto :8883                  |
+---------------------------------------|--------------------------+
                                        | MQTTS + per-device auth
                                        v
                                Python device agent
                                        |
                                        | UART / AT
                                        v
                                  SIMCom A7670E
                                        |
                               LTE + proactive UICC BIP
                                        v
                              Onomondo eUICC / IPAe
                                        |
                                        | ESipa over TLS
                                        v
                                  Onomondo eIM
```

The device application connection and the IPAe service connection are logically
separate. Successful device MQTT does not prove that IPAe retrieved an order, and
successful SGP.32 execution does not prove the device application recovered.

## Backend modules

- `api`: HTTP routes, authentication and orchestration.
- `schemas` and `presentation`: HTTP request models and response rendering.
- `operations` and `policy`: allowlisted request construction and lifecycle safety.
- `outcomes`: fail-closed normalization of Onomondo results.
- `onomondo`: isolated typed REST client. It must contain no business policy.
- `worker`: durable order submission, polling and reconciliation.
- `mqtt`: command publication, results and device presence handling.
- `storage`: ORM models, sessions and durable records.
- `sealed`: authenticated encryption for sensitive operation payloads.

## Device-agent modules

- `config`: validated agent and transport settings.
- `serial_transport`: UART ownership, serialized AT commands, framing, URCs and recovery.
- `modem`: bounded, normalized diagnostics behind `ModemTransport`.
- `modem_mqtt`: A76XX native TLS/MQTT adapter over UART.
- `runtime`: presence, telemetry, commands, events and reconnect loop.
- `commands`: allowlisted command dispatcher with TTL and deduplication.
- `main`: small CLI for check, diagnostics and persistent run modes.

## Concurrency rules

- Only one process owns a UART port.
- Only one in-flight AT command exists unless CMUX is deliberately implemented.
- URCs are dispatched separately from solicited command responses.
- At most one profile-changing operation may run per EID.
- Read-only refresh may be queued behind a profile-changing operation.
- Worker leasing must prevent two workers from polling/updating the same operation
  concurrently.

## Portability boundary

The MCU port should preserve the following interfaces:

- `ModemTransport.send_command()`
- `ModemDiagnostics.collect()`
- `MessageBus.publish()/subscribe()`
- `Clock.now()` and a persistent command-ID store

Python-specific HTTP, ORM and VPS code must not leak into device-agent domain
logic. The MCU never receives the Onomondo API key.
