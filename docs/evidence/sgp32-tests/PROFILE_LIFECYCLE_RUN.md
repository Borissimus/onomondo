# SGP.32 test-profile lifecycle execution log

This file records the exact project-script commands and concise results. API
keys and activation-code contents are intentionally referenced by file path.
Repeated polling responses are reduced to status transitions and the final
response.

## Environment

```text
Base URL: https://app.esim-iot.onomondo.com/api
API key: .local/sgp32-live/onomondo_api_key
Activation codes: .local/sgp32-live/test-profiles/
Target EID suffix: 876379
Baseline ICCID suffix: 623769
```

## 1. Baseline

Modem summary before the API test:

```text
SIM: READY
Operator: 255-06, automatic selection
EPS registration: roaming (CEREG 0,5)
Packet attached: yes
PDP context: active
Radio: LTE Band 7
Signal: CSQ 21,99
```

Create a read-only profile inventory order:

```bash
$ onomondo-api/run.sh psmo list-profiles \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379
{
  "resourceId": "01a212bc-3a40-79ea-9826-d936000d1e49",
  "lookup": "/api/orders/psmo/01a212bc-3a40-79ea-9826-d936000d1e49"
}
```

First lookup while waiting for IPAe polling:

```bash
$ onomondo-api/run.sh psmo lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a212bc-3a40-79ea-9826-d936000d1e49
{
  "status": "new",
  "timestamp": "2026-11-25T12:44:15.296Z",
  "outcome": []
}
```

The repeated unchanged `new` responses are omitted.

Final baseline lookup:

```bash
$ onomondo-api/run.sh psmo lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a212bc-3a40-79ea-9826-d936000d1e49
status: new -> work -> done
listProfileInfoResult.finalResult: successResult
profiles:
  - ICCID ...623769, enabled, operational, Onomondo
```

## 2. First download of Profile A

```bash
$ onomondo-api/run.sh download create \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379 \
    --activation-code-file .local/sgp32-live/test-profiles/profile-a.activation-code
{
  "resourceId": "01a212bf-f038-7d93-a364-4e4bccc58b7e",
  "lookup": "/api/orders/download/01a212bf-f038-7d93-a364-4e4bccc58b7e"
}
```

```bash
$ onomondo-api/run.sh download lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a212bf-f038-7d93-a364-4e4bccc58b7e
status: new -> work -> done
profileInstallationResult:
  iccid: 89457300000059591167
  finalResult: successResult
```

The response echoed the activation code; it is omitted from this tracked
evidence file. The opaque `debuginfo` value is also omitted.

## 3. Verify Profile A before enable

```bash
$ onomondo-api/run.sh psmo list-profiles \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379
{
  "resourceId": "01a212c6-4dbe-7141-9e26-36352898208d",
  "lookup": "/api/orders/psmo/01a212c6-4dbe-7141-9e26-36352898208d"
}
```

```bash
$ onomondo-api/run.sh psmo lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a212c6-4dbe-7141-9e26-36352898208d
status: new -> done
listProfileInfoResult.finalResult: successResult
profiles:
  - ICCID ...591167, disabled, operational, Onomondo
  - ICCID ...623769, enabled, operational, Onomondo
```

## 4. Enable Profile A with rollback

```bash
$ onomondo-api/run.sh psmo enable \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379 \
    --iccid 89457300000059591167 \
    --rollback true \
    --confirm-profile-change
{
  "resourceId": "01a212c8-d95a-72e7-977b-81a7225e954d",
  "lookup": "/api/orders/psmo/01a212c8-d95a-72e7-977b-81a7225e954d"
}
```

Observed modem state during execution:

```text
Profile A became active: ICCID ...591167
Network registration was rejected: CEREG 0,3
Packet attachment was lost: CGATT 0
IPAe later restored the baseline ICCID ...623769 autonomously
Baseline network registration recovered: CEREG 0,5; CGATT 1
```

```bash
$ onomondo-api/run.sh psmo lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a212c8-d95a-72e7-977b-81a7225e954d
status: new -> work -> done
outcome:
  - enableResult: ok
  - rollbackResult: ok
```

The order entered `work` at approximately 15:00:44 and reached `done` at
15:13:26 local time. The test confirms autonomous IPAe rollback when the newly
enabled profile cannot provide connectivity to the eIM.

## 5. Verify rollback result

```bash
$ onomondo-api/run.sh psmo list-profiles \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379
{
  "resourceId": "01a212d7-09fd-7fab-a25c-b1ce243e93f7",
  "lookup": "/api/orders/psmo/01a212d7-09fd-7fab-a25c-b1ce243e93f7"
}
```

```bash
$ onomondo-api/run.sh psmo lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a212d7-09fd-7fab-a25c-b1ce243e93f7
status: new -> done
profiles:
  - ICCID ...591167, disabled
  - ICCID ...623769, enabled
```

## 6. Delete disabled Profile A

```bash
$ onomondo-api/run.sh psmo delete-profile \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379 \
    --iccid 89457300000059591167 \
    --confirm-profile-change
{
  "resourceId": "01a212d9-f544-7b33-9e67-4c595952bbcc",
  "lookup": "/api/orders/psmo/01a212d9-f544-7b33-9e67-4c595952bbcc"
}
```

```bash
$ onomondo-api/run.sh psmo lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a212d9-f544-7b33-9e67-4c595952bbcc
status: new -> done
outcome:
  - deleteResult: ok
```

## 7. Confirm Profile A is absent

```bash
$ onomondo-api/run.sh psmo list-profiles \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379
{
  "resourceId": "01a212dc-8561-746e-bb86-6e32d688da66",
  "lookup": "/api/orders/psmo/01a212dc-8561-746e-bb86-6e32d688da66"
}
```

```bash
$ onomondo-api/run.sh psmo lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a212dc-8561-746e-bb86-6e32d688da66
status: new -> work -> done
profiles:
  - ICCID ...623769, enabled
```

## 8. Reuse the same activation code

```bash
$ onomondo-api/run.sh download create \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379 \
    --activation-code-file .local/sgp32-live/test-profiles/profile-a.activation-code
{
  "resourceId": "01a212df-4f68-77d8-86ae-71d69e813a6a",
  "lookup": "/api/orders/download/01a212df-4f68-77d8-86ae-71d69e813a6a"
}
```

```bash
$ onomondo-api/run.sh download lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a212df-4f68-77d8-86ae-71d69e813a6a
status: new -> work -> done
profileInstallationResult:
  iccid: 89457300000059591167
  finalResult: successResult
```

```bash
$ onomondo-api/run.sh psmo list-profiles \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379
{
  "resourceId": "01a212e2-abe8-7289-ba4d-6ac9bcc0e7cc",
  "lookup": "/api/orders/psmo/01a212e2-abe8-7289-ba4d-6ac9bcc0e7cc"
}
```

```bash
$ onomondo-api/run.sh psmo lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a212e2-abe8-7289-ba4d-6ac9bcc0e7cc
status: new -> done
profiles:
  - ICCID ...591167, disabled
  - ICCID ...623769, enabled
```

The same activation code was successfully reused after deletion and unbinding.

## 9. Install Profiles B and C for the capacity lower bound

Profile B:

```bash
$ onomondo-api/run.sh download create \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379 \
    --activation-code-file .local/sgp32-live/test-profiles/profile-b.activation-code
{
  "resourceId": "01a212e5-7766-797a-b28d-f54000a4a0ce",
  "lookup": "/api/orders/download/01a212e5-7766-797a-b28d-f54000a4a0ce"
}
```

```bash
$ onomondo-api/run.sh download lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a212e5-7766-797a-b28d-f54000a4a0ce
status: new -> work -> done
profileInstallationResult:
  iccid: 89457300000059591274
  finalResult: successResult
```

Profile C:

```bash
$ onomondo-api/run.sh download create \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379 \
    --activation-code-file .local/sgp32-live/test-profiles/profile-c.activation-code
{
  "resourceId": "01a212e8-c512-7789-810d-44cf8d185d33",
  "lookup": "/api/orders/download/01a212e8-c512-7789-810d-44cf8d185d33"
}
```

```bash
$ onomondo-api/run.sh download lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a212e8-c512-7789-810d-44cf8d185d33
status: new -> work -> done
profileInstallationResult:
  iccid: 89457300000059590987
  finalResult: successResult
```

## 10. Final inventory and modem state

```bash
$ onomondo-api/run.sh psmo list-profiles \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379
{
  "resourceId": "01a212ec-0f15-7d78-a010-f42819700aa7",
  "lookup": "/api/orders/psmo/01a212ec-0f15-7d78-a010-f42819700aa7"
}
```

```bash
$ onomondo-api/run.sh psmo lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a212ec-0f15-7d78-a010-f42819700aa7
status: new -> done
profiles:
  - ICCID ...591167, disabled, ISD-P ...1100
  - ICCID ...623769, enabled,  ISD-P ...1200
  - ICCID ...591274, disabled, ISD-P ...1300
  - ICCID ...590987, disabled, ISD-P ...1400
```

Final modem check:

```text
Active ICCID: ...623769
EPS registration: roaming (CEREG 0,5)
Packet attached: yes
PDP context 1: active, IPv4 assigned
DNS resolution for app.esim-iot.onomondo.com: successful
```

## Result

- Profile download: passed.
- Profile enable: command accepted and applied.
- Autonomous rollback after loss of network/eIM connectivity: passed.
- Safe deletion of a disabled test profile: passed.
- Reuse of the same activation code after delete/unbind: passed.
- Concurrent installed-profile count: at least four profiles confirmed.
- Absolute capacity: not determined; it depends on profile sizes and available
  eUICC memory and requires additional disposable profiles or a vendor-provided
  memory/capacity figure.
- Final safety state: baseline profile enabled; all three test profiles disabled.
