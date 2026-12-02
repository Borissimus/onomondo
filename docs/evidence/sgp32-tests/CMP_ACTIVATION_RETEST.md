# Test-profile retest after CMP activation

## Context

Onomondo confirmed that the disposable profiles had not initially been
registered in its Connectivity Management Platform (CMP). They added the
profiles to the account under the `eIM Test Profiles` tag, and connectivity was
enabled in the CMP before this retest.

All profile-changing orders below used `rollback=true` and were executed
strictly one at a time for the same EID.

## Profile A

```bash
$ onomondo-api/run.sh psmo enable \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379 \
    --iccid 89457300000059591167 \
    --rollback true \
    --confirm-profile-change
{
  "resourceId": "01a21d16-e7eb-7070-8012-a3d723b13a10",
  "lookup": "/api/orders/psmo/01a21d16-e7eb-7070-8012-a3d723b13a10"
}
```

Observed modem result:

```text
ICCID: ...591167
EPS registration: roaming
Operator: 255-03 (Kyivstar)
Radio: LTE
Packet attached: yes
PDP IPv4: assigned
```

```bash
$ onomondo-api/run.sh psmo lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a21d16-e7eb-7070-8012-a3d723b13a10
status: new -> work -> done
outcome:
  - enableResult: ok
```

No `rollbackResult` was present because the new profile successfully reached
the eIM.

## Profile B

```bash
$ onomondo-api/run.sh psmo enable \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379 \
    --iccid 89457300000059591274 \
    --rollback true \
    --confirm-profile-change
{
  "resourceId": "01a21d1a-a393-7a75-9976-7f9d3bbd4dc3",
  "lookup": "/api/orders/psmo/01a21d1a-a393-7a75-9976-7f9d3bbd4dc3"
}
```

Observed modem result:

```text
ICCID: ...591274
Initial state: short network search with NO SERVICE
Final EPS registration: roaming
Operator: 255-03 (Kyivstar)
Radio: LTE
Packet attached: yes
PDP IPv4: assigned
DNS for app.esim-iot.onomondo.com: successful
```

```bash
$ onomondo-api/run.sh psmo lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a21d1a-a393-7a75-9976-7f9d3bbd4dc3
status: new -> work -> done
outcome:
  - enableResult: ok
```

## Profile C

```bash
$ onomondo-api/run.sh psmo enable \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379 \
    --iccid 89457300000059590987 \
    --rollback true \
    --confirm-profile-change
{
  "resourceId": "01a21d1f-3830-7b83-97bc-86bf922a7298",
  "lookup": "/api/orders/psmo/01a21d1f-3830-7b83-97bc-86bf922a7298"
}
```

Observed modem result:

```text
ICCID: ...590987
Initial state: short network search with NO SERVICE
Final EPS registration: roaming
Operator: 255-06
Radio: LTE
Packet attached: yes
PDP IPv4: assigned
DNS for app.esim-iot.onomondo.com: successful
```

```bash
$ onomondo-api/run.sh psmo lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a21d1f-3830-7b83-97bc-86bf922a7298
status: new -> work -> done
outcome:
  - enableResult: ok
```

## Restore baseline profile

```bash
$ onomondo-api/run.sh psmo enable \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379 \
    --iccid 89457300000045623769 \
    --rollback true \
    --confirm-profile-change
{
  "resourceId": "01a21d23-fc09-7c6d-bc98-b6dbf9a4be4e",
  "lookup": "/api/orders/psmo/01a21d23-fc09-7c6d-bc98-b6dbf9a4be4e"
}
```

```bash
$ onomondo-api/run.sh psmo lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a21d23-fc09-7c6d-bc98-b6dbf9a4be4e
status: new -> work -> done
outcome:
  - enableResult: ok
```

Final baseline modem state:

```text
ICCID: ...623769
EPS registration: roaming
Operator: 255-06
Radio: LTE
Packet attached: yes
PDP IPv4: assigned
```

## Final profile inventory

```bash
$ onomondo-api/run.sh psmo list-profiles \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379
{
  "resourceId": "01a21d27-ce98-76eb-8f6e-59de6850085a",
  "lookup": "/api/orders/psmo/01a21d27-ce98-76eb-8f6e-59de6850085a"
}
```

```bash
$ onomondo-api/run.sh psmo lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a21d27-ce98-76eb-8f6e-59de6850085a
status: new -> done
profiles:
  - ICCID ...591167, disabled
  - ICCID ...623769, enabled
  - ICCID ...591274, disabled
  - ICCID ...590987, disabled
```

## Conclusion

After CMP registration and connectivity activation, all three disposable
profiles successfully registered on Ukrainian LTE networks, obtained packet
data connectivity, and reached the eIM. Every enable order completed with
`enableResult: ok` and without rollback. The earlier registration failures were
therefore caused by missing CMP/subscription activation, not by the modem,
eUICC, IPAe, or SGP.32 profile-management procedure.
