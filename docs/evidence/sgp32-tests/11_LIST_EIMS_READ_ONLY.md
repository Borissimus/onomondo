# Test 11: List configured eIMs

Status: completed
Profile impact: read-only eCO
Operation: `listEim`

## Objective

Read the identifiers of eIMs currently configured on the eUICC without adding,
updating or deleting any eIM association.

## Confirmed request

```http
POST /api/orders/eco
```

```json
{
  "eidValue": "<EID>",
  "order": {
    "eco": [
      { "listEim": {} }
    ]
  }
}
```

The successful result is `listEimResult.finalResult == successResult` with an
`eimIdList`. Never substitute `addEim`, `updateEim`, or `deleteEim` in this test.

## Procedure

1. Record initial inventory, profile state and `counter_value`.
2. Submit exactly one `listEim` eCO.
3. Preserve its `resourceId` and poll every 15 seconds.
4. Validate the exact outcome type and `successResult`.
5. Store eIM IDs as protected evidence; publish only masked identifiers and
   `eimIdType` values.
6. Re-run `listProfileInfo` only if needed to confirm no profile-state change.

## Evidence

```text
Date:
Masked EID:
Initial counter_value:
resourceId:
Duration:
finalResult:
Number of configured eIMs:
Masked eIM IDs and types:
Final counter_value:
Unexpected side effects:
```

## Result

Executed successfully on 2026-10-08.

```text
Masked EID: ***876379
Initial counter_value: 10
resourceId: 01a11b2e-ffda-72df-be05-c95036aad619
Created UTC: 2026-10-08T11:03:47.418Z
Done observed UTC: 2026-10-08T11:18:31.801031Z
Upstream timestamp: 2026-10-08T11:18:25.736Z
Approximate duration: 14 minutes 44 seconds
finalResult: successResult
Configured eIM count: 1
Masked eIM ID: ***-eim-0
eimIdType: null / not returned
Final counter_value: 11
Unexpected side effects: none observed
```

## Conclusion

`listEim` is confirmed as a working read-only eCO on the physical beta eUICC.
It returned one configured eIM and advanced API-visible `counter_value` from 10
to 11. No add, update, or delete eIM operation was submitted.
