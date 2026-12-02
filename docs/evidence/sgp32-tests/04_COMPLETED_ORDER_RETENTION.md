# Test 04: Completed-order retention

Status: in progress
Profile impact: none; GET requests only
Operation: lookup of an already completed PSMO order

## Objective

Measure how long a completed order remains available and verify that repeated
lookups return a stable terminal outcome until Onomondo clears the record.

## Preconditions

- [ ] A previously completed `listProfileInfo` `resourceId` is available.
- [ ] Its successful terminal response has already been stored locally.
- [ ] No order deletion request will be sent.

## Procedure

1. Select one completed `resourceId` and record its original terminal response
   hash after removing volatile transport headers.
2. Read the order without resubmitting it.
3. Repeat at agreed intervals, for example 1 hour, 6 hours, 24 hours and then
   daily, without aggressive polling.
4. For every lookup, record HTTP status, SGP.32 status, timestamp, outcome hash
   and whether the payload changed.
5. Stop after the first `absent` response and retain the locally stored result.

## Evidence

```text
resourceId:
Original completion UTC:
Original terminal-response hash:
First absent UTC:
Observed retention duration:
```

| Lookup UTC | HTTP | Status | Outcome hash | Changed? |
| --- | --- | --- | --- | --- |
| 2026-10-08 | 200 | done | Outcome keys: `listProfileInfoResult` | No structural change observed |
| 2026-10-08 | 200 | done | Outcome keys: `listEimResult` | Baseline |

## Result

The PSMO order `01a115f5-9472-75f9-b1a0-bd8b9cedbb25`, completed at
`2026-10-07T10:49:33.517Z`, remained available more than 24 hours later with
status `done`, the same timestamp and the expected `listProfileInfoResult`
outcome key. A newly completed eCO order was also readable and stable.

## Conclusion

In progress. The observed retention already contradicts any assumption that a
completed result disappears immediately. Continue periodic low-frequency
lookups until the order becomes `absent`, or Onomondo confirms that API version
2.0.0 no longer performs automatic reaping.
