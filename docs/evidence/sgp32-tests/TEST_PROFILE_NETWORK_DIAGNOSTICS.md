# Test-profile network diagnostics

## Purpose

Determine whether the failed registration observed with disposable Profile A
was profile-specific or likely caused by the modem. Profiles B and C were
enabled separately with `rollback=true`; no state-changing orders overlapped.

## Modem baseline

Commands executed over UART before profile switching:

```text
ATE0
AT+CEREG=5
AT+CGREG=2
AT+CREG=2
ATI
AT+GMR
AT+CNMP?
AT+CMNB?
AT+CICCID
AT+COPS?
AT+CEREG?
AT+CGREG?
AT+CREG?
AT+CPSI?
AT+CGATT?
AT+CEER
```

Relevant baseline result:

```text
Modem: SIMCom A7670E-FASE
Firmware: A011B07A7670M7_F / A7670M7_V1.11.1
AT+CNMP?: 2 (automatic)
AT+CEREG=5: operation not supported
AT+CMNB?: ERROR
Maximum usable registration reporting: CEREG=2, CGREG=2, CREG=2
Baseline ICCID: ...623769
Baseline operator: 255-06, LTE
Baseline EPS registration: roaming
Baseline packet attachment: active
AT+CEER: "0 Unknown"
```

Full IMSIs were observed locally to prove that each profile supplied a distinct
subscription, but they are intentionally omitted from this evidence file.

## Profile B

Create the enable order:

```bash
$ onomondo-api/run.sh psmo enable \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379 \
    --iccid 89457300000059591274 \
    --rollback true \
    --confirm-profile-change
{
  "resourceId": "01a21366-985a-7157-bc8b-2f39700ccfba",
  "lookup": "/api/orders/psmo/01a21366-985a-7157-bc8b-2f39700ccfba"
}
```

Observed UART sequence:

```text
Baseline: ICCID ...623769, registered on 255-06, CGATT 1
SIM REFRESH received
Profile B active: ICCID ...591274, distinct IMSI
Network selected/found: 255-01 (Vodafone Ukraine)
CEREG/CGREG/CREG: 3 (registration denied)
CPSI: NO SERVICE
CGATT: 0
AT+CEER: "0 Unknown"
IPAe later restored ICCID ...623769
Baseline registration restored on 255-06, CGATT 1
```

Read the final order outcome:

```bash
$ onomondo-api/run.sh psmo lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a21366-985a-7157-bc8b-2f39700ccfba
status: new -> work -> done
outcome:
  - enableResult: ok
  - rollbackResult: ok
```

The order entered `work` at approximately 17:53:18 and reached `done` at
18:04:26 local time.

## Profile C

Create the enable order:

```bash
$ onomondo-api/run.sh psmo enable \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379 \
    --iccid 89457300000059590987 \
    --rollback true \
    --confirm-profile-change
{
  "resourceId": "01a21373-ceba-710b-b17a-7588b0e94778",
  "lookup": "/api/orders/psmo/01a21373-ceba-710b-b17a-7588b0e94778"
}
```

Observed UART sequence:

```text
Baseline: ICCID ...623769, registered on 255-06, CGATT 1
SIM REFRESH received
Profile C active: ICCID ...590987, distinct IMSI
Network selected/found: 255-01 (Vodafone Ukraine)
CEREG/CGREG/CREG: 3 (registration denied)
CPSI: NO SERVICE
CGATT: 0
AT+CEER: "0 Unknown"
IPAe later restored ICCID ...623769
Baseline registration restored on 255-06, CGATT 1
```

Read the final order outcome:

```bash
$ onomondo-api/run.sh psmo lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a21373-ceba-710b-b17a-7588b0e94778
status: new -> work -> done
outcome:
  - enableResult: ok
  - rollbackResult: ok
```

The order entered `work` at approximately 18:07:28 and reached `done` at
18:17:35 local time.

## Final inventory

```bash
$ onomondo-api/run.sh psmo list-profiles \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --eid 89033085000000000000000000876379
{
  "resourceId": "01a2137f-a9ef-77d0-b1f2-97175a149d08",
  "lookup": "/api/orders/psmo/01a2137f-a9ef-77d0-b1f2-97175a149d08"
}
```

```bash
$ onomondo-api/run.sh psmo lookup \
    --base-url https://app.esim-iot.onomondo.com/api \
    --api-key-file .local/sgp32-live/onomondo_api_key \
    --resource-id 01a2137f-a9ef-77d0-b1f2-97175a149d08
status: new -> done
profiles:
  - ICCID ...591167, disabled
  - ICCID ...623769, enabled
  - ICCID ...591274, disabled
  - ICCID ...590987, disabled
```

## Conclusion

All three disposable profiles were installed and enabled successfully at the
eUICC level, but all failed cellular registration. Profiles B and C explicitly
found Vodafone Ukraine (`255-01`) and received registration-denied status `3`.
The modem remained functional throughout, processed SIM REFRESH, exposed the
new ICCID and IMSI, searched for service, and recovered immediately after IPAe
rollback. The baseline profile then registered normally on `255-06`.

The repeatable result across three distinct profiles makes a modem hardware or
radio-signal failure unlikely. The evidence points to network authorization,
roaming entitlement, activation state, or another common subscription setting
of the disposable profiles. The exact EMM reject cause could not be extracted
because this modem firmware reports only `AT+CEER: "0 Unknown"` and does not
support `CEREG=5`.
