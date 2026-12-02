# Test 17: Profile-filter edge cases and client polling resume

Status: completed
Profile impact: read-only PSMO

## Objective

Validate `listProfileInfo` lookup by ISD-P AID, the empty-result behaviour for
a valid but absent ICCID, and resuming polling by `resourceId` without creating
a duplicate order.

## Requests

```text
ISD-P AID filter resourceId: 01a11b6e-1a89-7d66-ac08-d5a156c2b3d2
Missing ICCID filter resourceId: 01a11b6e-0631-7b07-908b-9555b7367e55
```

The AID and ICCID values are intentionally omitted from repository evidence.
The missing ICCID passed the API's printed-form prefix and Luhn validation but
does not identify a profile on the selected eUICC.

## Polling-resume check

The initial local poller for the AID order was interrupted while upstream
status was `new`. A replacement process was started with `--resource-id` and
reported `resumed; no order submitted`. The facility list will be checked to
confirm that only the original two resource IDs exist for this test.

## Expected results

- AID filter: one enabled operational Onomondo profile.
- Missing ICCID filter: `successResult` with an empty profile list.
- Both orders reach a terminal state without a procedure error.
- Resuming polling does not create another order.

## Result

Passed on 2026-10-08:

- AID lookup returned the expected enabled operational Onomondo profile.
- Missing-ICCID lookup returned `successResult` with an empty profile list.
- The interrupted AID poller resumed the original resource ID and completed it.
- `/rest` contained exactly the two expected resource IDs, both `done`; no
  duplicate order was created by resume.
- `/work` was empty after completion.
- The API-visible eUICC counter advanced from 15 to 17, once per order.
