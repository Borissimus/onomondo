# Test 10: Read profile policy rules with getRAT

Status: completed
Profile impact: read-only PSMO
Operation: `getRAT`

## Objective

Read the profile policy rules exposed by SGP.32 `getRAT`, including PPR flags,
allowed operators and consent requirements. Despite the name, this result is a
policy-rule table and must not be confused with the modem's currently selected
radio access technology.

## Confirmed request

```http
POST /api/orders/psmo
```

```json
{
  "eidValue": "<EID>",
  "order": {
    "psmo": [
      { "getRAT": {} }
    ]
  }
}
```

The expected outcome key is `getRATResult`. Each entry may contain
`pprUpdateControl`, `ppr1`, `ppr2`, `allowedOperators`, and `consentRequired`.
`ppr1` means profile disabling is not allowed; `ppr2` means profile deletion is
not allowed.

## Procedure

1. Confirm the card is online and no order is active for its EID.
2. Record the initial `counter_value` and current PLMN from the modem.
3. Submit exactly one `getRAT` PSMO.
4. Poll every 15 seconds to a terminal state.
5. Require `status == done`, no `procedureError`, and a `getRATResult` array.
6. Decode only documented fields; preserve raw MCC/MNC hex separately.
7. Compare `allowedOperators` with the modem's `AT+COPS=?` scan without
   assuming it controls Onomondo roaming steering.
8. Confirm that profile state and ICCID did not change.

## Evidence

```text
Date:
Masked EID:
Initial counter_value:
resourceId:
Duration:
pprUpdateControl:
ppr1:
ppr2:
consentRequired:
allowedOperators:
Final counter_value:
Profile state unchanged:
```

## Result

The first live order was submitted on 2026-10-08:

```text
Masked EID: ***876379
Initial counter_value: 9
resourceId: 01a11b14-5cf6-7c5d-a803-420357a0dfbf
Created UTC: 2026-10-08T10:34:41.782Z
Last observed status: new
```

The order remained `new` while macOS reported no USB-UART device. Local polling
was stopped without deleting or cancelling the upstream order. After UART and
modem connectivity were restored, the same order was resumed without another
POST and completed successfully.

```text
Resume observed UTC: 2026-10-08T10:45:09.143528Z
Done observed UTC: 2026-10-08T10:48:11.979077Z
Upstream timestamp: 2026-10-08T10:48:01.627Z
Final status: done
Tool result: passed
pprUpdateControl: false
ppr1: true
ppr2: true
consentRequired: false
allowedOperators[0].mccMnc: EEEEEE
allowedOperators[0].gid1: empty
allowedOperators[0].gid2: empty
Final counter_value: 10
Profile state changed: no evidence of change
```

The policy explicitly reports that disabling (`ppr1`) and deleting (`ppr2`)
this profile are not allowed. `EEEEEE` is retained as the raw encoded policy
value; this test does not assign it a PLMN or wildcard meaning without a
normative decoding reference or Onomondo confirmation.

## Conclusion

`getRAT` is confirmed as a working read-only PSMO on the physical beta eUICC.
The transaction advanced `counter_value` from 9 to 10. A queued order can be
resumed by `resourceId` without resubmission after the modem returns online.
