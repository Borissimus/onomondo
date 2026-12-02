# Management REST API contract

Prefix all endpoints with `/api/v1`. JSON timestamps use UTC RFC 3339. Every
response includes or echoes `X-Correlation-ID`.

## Health

- `GET /health/live`: process is alive; no authentication.
- `GET /health/ready`: dependencies required for safe operation are ready; no
  secret details in failure response.

## Authentication

The current deployment uses HTTP Basic behind TLS with an Argon2id-protected
operator secret. Authentication is isolated so OIDC or bearer sessions can
replace it. All following endpoints require authentication.

## eUICCs and devices

- `POST /euiccs/sync`: synchronize inventory from Onomondo.
- `GET /euiccs`: list known eUICCs with pagination.
- `GET /euiccs/{eid}`: eUICC, last observed profiles and active operations.
- `POST /devices`: bind a local device ID/name to a known EID.
- `GET /devices`: list devices and last observed connectivity state.
- `GET /devices/{device_id}`: one device with eUICC and modem summary.

## Profile operations

- `POST /euiccs/{eid}/profiles/refresh`
  - creates a local `listProfileInfo` operation;
  - returns HTTP 202 and `operationId`.
- `GET /euiccs/{eid}/profiles`
  - returns the most recently persisted profile inventory and observation time.
- `POST /euiccs/{eid}/orders/{facility}` queues a validated Onomondo order.
  Supported facilities are `download`, `psmo`, `eco`, `edr`, and `euicc`.
  The body is `{ "order": { ... }, "confirm": false }` where `order` is the
  facility-specific object from the documented Onomondo API.
- Read-only PSMO `listProfileInfo`/`getRAT`, eCO `listEim`, and EDR do not
  require confirmation. Every state-changing order requires `confirm: true`.
- Download activation codes are authenticated-encrypted before the operation is
  committed to PostgreSQL, are decrypted only by the worker, and are never
  returned by the management API.
- The policy rejects unknown keys/raw APDUs and currently blocks `smdpOid`
  because Onomondo confirmed a beta encoding defect.
- One active operation per EID is enforced across all facilities.
- Profile lifecycle operations require a recent stored profile inventory. The
  backend simulates ordered PSMO batch effects and rejects unknown targets,
  disabling the only enabled profile, deleting an enabled profile, and deleting
  the last observed profile.

## Upstream operational views

- `GET /upstream/eim`: safe eIM system information.
- `GET /upstream/orders`: cross-facility `/rest` view.
- `GET /upstream/work`: current `/work` view.
- `GET /upstream/orders/{facility}`: all order IDs, following keyset pagination.
- `GET /upstream/orders/{facility}/{resourceId}`: one order lookup.
- `DELETE /upstream/orders/{facility}/{resourceId}`: delete only the order
  record, with explicit confirmation. The backend refuses deletion in `work`
  because the card-side change could complete after its result record vanished.

## Operations

- `GET /operations/{operation_id}`: normalized state plus safe raw outcome.
- `GET /operations?eid=&status=&type=`: filtered paginated history.
- `POST /operations/{operation_id}/reconcile`: privileged manual reconciliation
  for `submission_unknown` or unexpected timeout; it must not blindly resubmit.

## Device commands

- `POST /devices/{device_id}/commands/diagnostics`
  - publishes a diagnostic command;
  - returns HTTP 202 and `commandId`.
- `GET /device-commands/{command_id}`: status and normalized result.

## Common error format

```json
{
  "error": {
    "code": "operation_conflict",
    "message": "Another profile-changing operation is active for this eUICC",
    "correlationId": "uuid",
    "details": {}
  }
}
```

Do not return stack traces, upstream authorization headers, activation codes or
database connection details.

## Idempotency

Mutating operator calls accept `Idempotency-Key`. The backend stores the key,
actor, canonical request hash and result. Reuse with a different request returns
HTTP 409. This local mechanism does not imply the Onomondo beta API itself is
idempotent.

## Safety boundary

The backend implements and validates the complete currently documented request
surface, but implementation is not authorization to exercise every operation on
a live card. Profile/eIM deletion, eIM trust changes, default SM-DP+ changes,
automatic enable, and eUICC master-data changes require an operator-approved
runbook. Device MQTT topics never accept raw Onomondo JSON.

