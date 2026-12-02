# MQTT contract

## Transport

- MQTT 3.1.1 or 5.0 over TLS.
- Port 8883.
- QoS 1 for commands, results, events and operation status.
- QoS 0 or 1 for periodic telemetry depending on cost.
- Payload encoding is UTF-8 JSON.
- Maximum encoded payload size is 32 KiB.
- Client IDs are 1-128 ASCII letters, digits, `_` or `-`; a device MQTT
  username must equal its `deviceId`.
- Topics are non-empty UTF-8 strings up to 1024 bytes. Publish topics cannot
  contain MQTT wildcards.

## Topics

```text
devices/{deviceId}/status
devices/{deviceId}/telemetry/modem
devices/{deviceId}/events/modem
devices/{deviceId}/commands
devices/{deviceId}/commands/{commandId}/result
devices/{deviceId}/esim/operations/{operationId}
```

`status` is retained. Commands and command results are not retained. The broker
must not use a wildcard ACL that lets one device access another device ID.

## Envelope

Every non-status message uses:

```json
{
  "schemaVersion": 1,
  "messageId": "uuid",
  "timestamp": "2026-09-23T12:00:00Z",
  "correlationId": "uuid",
  "type": "modem.diagnostics.request",
  "payload": {}
}
```

## Presence

Retained online message:

```json
{
  "schemaVersion": 1,
  "state": "online",
  "sessionId": "uuid",
  "timestamp": "2026-09-23T12:00:00Z"
}
```

Last Will uses the same topic with `state: offline`.

## Diagnostic command

```json
{
  "schemaVersion": 1,
  "messageId": "uuid",
  "timestamp": "2026-09-23T12:00:00Z",
  "correlationId": "uuid",
  "type": "modem.diagnostics.request",
  "payload": {
    "commandId": "uuid",
    "createdAt": "2026-09-23T12:00:00Z",
    "expiresAt": "2026-09-23T12:05:00Z",
    "includeSensitiveIdentifiers": false
  }
}
```

Allowed device commands are diagnostic only. Raw AT commands are not
accepted over MQTT.

## Diagnostic result

```json
{
  "schemaVersion": 1,
  "messageId": "uuid",
  "timestamp": "2026-09-23T12:00:04Z",
  "correlationId": "uuid",
  "type": "modem.diagnostics.result",
  "payload": {
    "commandId": "uuid",
    "status": "succeeded",
    "registration": "registered_roaming",
    "operator": {"mcc": "255", "mnc": "03", "name": "Kyivstar"},
    "packetAttached": true,
    "signal": {"csq": 18},
    "ipAddresses": ["redacted-or-address"],
    "identifiers": {"iccid": "[REDACTED]", "imsi": "not_collected"},
    "errors": []
  }
}
```

`operator` contains a bounded network name and/or a three-digit MCC plus a
two- or three-digit MNC. `signal.csq` is `0..31` or `null`. ICCID and IMSI are
never transmitted as raw identifiers.

## SGP.32 operation status notification

This is an informational, backend-published extension; the device does not
execute the SGP.32 payload. The reference agent does not currently subscribe to
this topic, so consumers must treat it as optional:

```json
{
  "schemaVersion": 1,
  "messageId": "uuid",
  "timestamp": "2026-09-23T12:01:00Z",
  "correlationId": "uuid",
  "type": "esim.operation.status",
  "payload": {
    "operationId": "uuid",
    "operationType": "list_profile_info",
    "state": "succeeded",
    "deviceActionRequired": false
  }
}
```

