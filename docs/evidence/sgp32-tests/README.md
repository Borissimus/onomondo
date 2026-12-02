# SGP.32 live-test evidence

This directory contains sanitized records from physical Onomondo beta eUICCs.
Files record observations, not normative API behavior; current design and
operational guidance live in the parent documentation and `onomondo-api/`.

## Evidence rules

- Keep the organization API key only in an ignored mode-`0600` file or VPS
  secret store; never include it or an activation code in evidence.
- Mask EID, ICCID, IMSI and IMEI unless an explicitly private artifact requires
  the full value.
- Serialize SGP.32 work per EID and retain each `resourceId` and terminal result.
- Treat `done` as terminal, not successful; validate the typed outcome.
- Preserve a known working baseline profile during state-changing tests.
- Do not rewrite unexpected results to match later successful retests.

## Recorded campaigns

| Record | Result |
| --- | --- |
| [Manual PLMN and recovery](01_MANUAL_PLMN_AND_SGP32_RECOVERY.md) | Completed |
| [Counter progression](03_COUNTER_VALUE_PROGRESSION.md) | Completed |
| [Completed-order retention](04_COMPLETED_ORDER_RETENTION.md) | Observation captured; policy remains upstream-controlled |
| [Absent-order semantics](05_ABSENT_ORDER_SEMANTICS.md) | Completed |
| [EDR](09_EDR_READ_ONLY.md) | Completed |
| [getRAT](10_GET_RAT_READ_ONLY.md) | Completed |
| [listEim](11_LIST_EIMS_READ_ONLY.md) | Completed |
| [eIM information](12_EIM_INFO_READ_ONLY.md) | Completed |
| [Order views and pagination](13_ORDER_VIEWS_AND_PAGINATION.md) | Completed |
| [Filtered/concurrent PSMO](14_FILTERED_AND_CONCURRENT_PSMO.md) | Completed |
| [API rejection paths](15_API_CONTRACT_EDGE_CASES.md) | Completed |
| [Completed-order deletion](16_COMPLETED_ORDER_DELETION.md) | Completed |
| [Profile filter edge cases](17_PROFILE_FILTER_EDGE_CASES.md) | Completed |
| [Disposable-profile lifecycle](PROFILE_LIFECYCLE_RUN.md) | Download, rollback, delete, reuse and capacity lower bound completed |
| [Pre-CMP network diagnostics](TEST_PROFILE_NETWORK_DIAGNOSTICS.md) | Registration failures and autonomous rollback captured |
| [Post-CMP activation retest](CMP_ACTIVATION_RETEST.md) | Three test profiles registered and carried packet data |

Unexecuted planning templates were removed. Add a new evidence file only when a
test is actually scheduled and retain its final result whether it passes or
fails.
