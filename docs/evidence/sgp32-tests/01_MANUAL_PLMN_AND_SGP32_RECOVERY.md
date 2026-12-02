# Test 01: Manual PLMN selection and SGP.32 recovery

Date: 2026-10-07
Location: Ukraine
Test status: completed, read-only at the eUICC profile level

## Purpose

This experiment evaluated whether the modem could manually select each visible
Ukrainian LTE network while using the Onomondo operational profile, and whether
the SGP.32 `listProfileInfo` path continued to work after the resulting network
and SIM refresh events.

No profile download, enable, disable, deletion, eIM configuration, or SM-DP+
configuration operation was performed.

## Test equipment

- Modem: SIMCom A7670E-FASE
- Modem revision: `A7670M7_V1.11.1`
- Firmware identifier: `A011B07A7670M7_F`
- Physical Onomondo SGP.32 beta eUICC
- eUICC EID: masked as `***876379`
- UART: `/dev/cu.usbserial-A50285BI` at 115200 baud
- Onomondo API calls originated from the protected VPS; the API key was not
  copied to the device or operator workstation.

## Initial state

The modem was healthy and registered automatically on lifecell:

```text
AT+CPIN?    -> READY
AT+CFUN?    -> 1
AT+COPS?    -> 0,2,"25506",7
AT+CEREG?   -> 0,5
AT+CGREG?   -> 0,5
AT+CGATT?   -> 1
AT+CGACT?   -> 1,1
AT+CPSI?    -> LTE,Online,255-06,...
```

Interpretation:

- operator selection mode was automatic;
- the modem was roaming-registered on PLMN `25506` (lifecell);
- packet attachment and PDP context 1 were active;
- DNS resolution over the cellular data connection succeeded.

## Available-network scan

The following read-only scan was executed:

```text
AT+COPS=?
```

It completed in approximately 35 seconds and reported:

| PLMN | Operator | RATs reported by the scan |
| --- | --- | --- |
| `25506` | lifecell | LTE and GSM |
| `25501` | Vodafone Ukraine | LTE and GSM |
| `25503` | Kyivstar | LTE and GSM |

At scan time, lifecell LTE was marked as the current network. Vodafone and
Kyivstar were visible as available networks.

## Vodafone manual-selection attempt

The first strict manual-selection attempt was:

```text
AT+COPS=1,2,"25501",7
```

It did not produce a stable Vodafone registration. The modem emitted
`*ATREADY`, `+CPIN: READY`, multiple `+MSTK` exchanges, and PDP activation
events. It then returned to automatic selection on lifecell.

A second attempt used manual selection with automatic fallback:

```text
AT+COPS=4,2,"25501",7
```

This caused the same observable sequence:

1. modem/AT stack restart indication;
2. SIM became ready again;
3. SIM Toolkit traffic was emitted through `+MSTK` unsolicited results;
4. packet data was reactivated;
5. the modem returned to automatic selection on `25506`.

The stable post-attempt state was:

```text
AT+COPS?   -> 0,2,"25506",7
AT+CEREG?  -> 0,5
AT+CGATT?  -> 1
AT+CGACT?  -> 1,1
AT+CPSI?   -> LTE,Online,255-06,...
```

Vodafone therefore did not become the active PLMN.

## First SGP.32 verification

After the Vodafone attempt and a controlled RF cycle, a new read-only
`listProfileInfo` PSMO order was created.

```text
resourceId: 01a115f5-9472-75f9-b1a0-bd8b9cedbb25
first observed: 10:42:58 UTC, status=new
completed:      10:49:35 UTC polling observation
server result timestamp: 2026-10-07T10:49:33.517Z
approximate elapsed time: 6 minutes 35 seconds
```

The terminal outcome was:

```text
status: done
finalResult: successResult
profileName: Onomondo
profileClass: operational
profileState: enabled
serviceProviderName: Onomondo
```

This confirmed recovery of the complete eIM/IPAe/eUICC read-only path after
the unsuccessful Vodafone selection attempt.

## Controlled RF-cycle observation

While the first order was still `new`, the modem was given:

```text
AT+CFUN=0
```

Instead of remaining observably in minimum-functionality mode, the modem
reported temporary SIM unavailability, emitted another `*ATREADY`/SIM Toolkit
sequence, and brought packet data back. `AT+CFUN=1` was then issued explicitly.

The modem recovered immediately to roaming registration, packet attachment,
and an active PDP context on lifecell. The SGP.32 order did not transition
immediately, demonstrating that packet connectivity and IPAe order pickup are
separate events.

## Kyivstar manual-selection attempt

Kyivstar LTE was requested using manual selection with automatic fallback:

```text
AT+COPS=4,2,"25503",7
```

The modem emitted two `*ATREADY` sequences, repeated SIM readiness and SIM
Toolkit activity, reactivated packet data, and returned to automatic lifecell
selection. The stable state remained:

```text
AT+COPS?   -> 0,2,"25506",7
AT+CEREG?  -> 0,5
AT+CGATT?  -> 1
AT+CGACT?  -> 1,1
AT+CPSI?   -> LTE,Online,255-06,...
```

Kyivstar therefore did not become the active PLMN.

## Second SGP.32 verification

After the Kyivstar attempt, another read-only `listProfileInfo` order was
created:

```text
resourceId: 01a115ff-5ac4-7fa7-aede-770b09b1becb
first observed: 10:53:39 UTC, status=new
completed:      11:07:37 UTC
server result timestamp: 2026-10-07T11:07:37.504Z
approximate elapsed time: 13 minutes 58 seconds
```

Its outcome was also successful:

```text
status: done
finalResult: successResult
profileName: Onomondo
profileClass: operational
profileState: enabled
serviceProviderName: Onomondo
```

## Findings

Verified on hardware:

1. The modem can see lifecell, Vodafone Ukraine, and Kyivstar LTE networks.
2. The Onomondo profile automatically registers on lifecell in the tested
   location.
3. Manual Vodafone and Kyivstar selection did not persist, including with
   `COPS=4` automatic fallback mode.
4. Both manual-selection attempts initiated modem/SIM refresh behaviour and
   substantial SIM Toolkit exchanges.
5. LTE packet attachment and the PDP context recovered automatically.
6. The installed Onomondo operational profile remained enabled.
7. `listProfileInfo` succeeded after both operator-selection experiments.
8. Immediate LTE data recovery does not imply immediate IPAe order pickup.
9. Restarting or cycling the modem radio did not force an immediate SGP.32
   check-in.
10. Observed read-only SGP.32 completion times were approximately 6.5 and 14
    minutes.

Not established by this experiment:

- whether Vodafone or Kyivstar rejected registration;
- whether Onomondo network steering explicitly overrode `AT+COPS`;
- whether the IPAe or another SIM Toolkit application requested the refresh;
- whether another location, roaming policy, or Onomondo network-list setting
  would produce a different result;
- the configured IPAe check-in timer or backoff algorithm.

The association between `AT+COPS`, the observed SIM Toolkit traffic, and the
return to lifecell is strongly correlated but does not by itself prove which
component made the steering decision.

## Operational recommendation

Do not use manual `AT+COPS` as an unattended production mechanism with this
eUICC until Onomondo confirms the supported PLMN-selection procedure. Keep the
modem in automatic mode:

```text
AT+COPS=0
```

Serialise SGP.32 operations per EID, preserve every `resourceId`, and allow a
polling deadline comfortably longer than 15 minutes. Do not infer IPAe
availability solely from LTE registration or working packet data.

## Questions for Onomondo

1. Does the IPAe, SIM Toolkit application, or Onomondo network-steering policy
   override manual `AT+COPS` selection?
2. Is manual PLMN selection supported for these SGP.32 beta eUICCs?
3. Why does a manual `AT+COPS` attempt produce `*ATREADY`, SIM readiness, and
   an extended `+MSTK` exchange?
4. Can the Onomondo API or dashboard configure a preferred PLMN or roaming
   network list independently of SGP.32 profile management?
5. What controls the IPAe check-in timer and backoff, and should modem/SIM
   refresh or packet reattachment trigger an immediate check-in?
6. Are completion times between approximately 6 and 14 minutes expected for
   an online, packet-attached device?
