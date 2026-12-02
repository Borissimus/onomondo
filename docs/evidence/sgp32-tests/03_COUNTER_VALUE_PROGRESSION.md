# Test 03: eUICC counter-value progression

Status: completed
Profile impact: read-only
Operation: inventory reads and `listProfileInfo`

## Objective

Determine how the Onomondo `counter_value` changes relative to a successful
eIM transaction and whether the observed value remains consistent across the
Onomondo API and the local synchronized inventory.

## Preconditions

- [ ] No active order exists for the selected EID.
- [ ] The modem is online and stable in automatic PLMN-selection mode.
- [ ] Only one test process can submit an order for this EID.

## Procedure

1. Call `GET /api/euicc` and record the selected card's initial value.
2. Synchronize the local inventory and record its value and observation time.
3. Submit exactly one `listProfileInfo` order.
4. Preserve the `resourceId` and poll to a validated successful outcome.
5. Call `GET /api/euicc` again immediately after completion.
6. Repeat the inventory read after 1 minute and after 5 minutes without
   creating another order.
7. Compare upstream and locally synchronized values.

## Evidence

| Observation | UTC | `counter_value` | Notes |
| --- | --- | --- | --- |
| Before `getRAT` | 2026-10-08T10:34:41Z | 9 | Baseline |
| After successful `getRAT` | 2026-10-08T10:47:57.609Z | 10 | PSMO advanced by 1 |
| After successful EDR | 2026-10-08T11:03:13.851Z | 10 | No visible increment |
| After successful `listEim` | 2026-10-08T11:18:21.698Z | 11 | eCO advanced by 1 |
| After four filtered PSMO orders | 2026-10-08T12:04:03.208Z | 15 | Advanced once per order; one order contained two PSMOs |
| After AID and absent-ICCID PSMOs | 2026-10-08T12:19:15.979Z | 17 | Advanced once per order |

```text
Masked EID: ***876379
getRAT resourceId: 01a11b14-5cf6-7c5d-a803-420357a0dfbf
EDR resourceId: 01a11b21-1425-7dac-865c-0f4a81f53450
listEim resourceId: 01a11b2e-ffda-72df-be05-c95036aad619
Final status: all done
Final result: all validated successfully
Observed aggregate delta: +8
```

## Result

Nine read-only orders have been correlated with the upstream inventory.

## Conclusion

In this sample every successful PSMO and eCO order advanced the API-visible
signature counter once per order, including a PSMO order containing two
operations. EDR did not visibly advance it. This is a consistent observation,
not a guarantee for untested operation types; confirm the formal counter rule
with Onomondo before using it as a client-side invariant.
