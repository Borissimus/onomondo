# Test 14: Filtered and concurrent read-only PSMOs

Status: completed
Profile impact: read-only PSMO

## Objective

Validate `listProfileInfo` search criteria and observe how the eIM/IPAe handles
two read-only PSMO orders created concurrently for the same EID.

## Wave 1 requests

Order A filters by operational profile class:

```json
{
  "eidValue": "<EID>",
  "order": {
    "psmo": [
      {"listProfileInfo": {"searchCriteria": {"profileClass": 2}}}
    ]
  }
}
```

Order B filters by exact printed-form ICCID:

```json
{
  "eidValue": "<EID>",
  "order": {
    "psmo": [
      {"listProfileInfo": {"searchCriteria": {"iccid": "<ICCID>"}}}
    ]
  }
}
```

## Safety bounds

- Only two concurrent orders are submitted.
- Both operations are read-only.
- No further order is created until both reach a terminal state.
- Stop on `procedureError`, counter mismatch, prolonged `work`, modem reset, or
  an unexpected profile state.
- `/work` is monitored using GET requests at a 10-second interval.

## Evidence

```text
Date: 2026-10-08
Masked EID: ***876379
Initial counter_value: 11
Operational-filter resourceId: 01a11b52-603b-7321-ab28-4fb89a5af879
ICCID-filter resourceId: 01a11b52-6056-7202-99b3-ccde35e60745
Created-time difference: approximately 23 milliseconds
Operational-filter result: successResult; one enabled operational Onomondo profile
ICCID-filter result: successResult; the same expected profile
Observed /work ordering: only order A appeared in /work; order B remained new,
  then completed about 5 seconds after order A. No overlap was observed.
Counter after Wave 1: 13 (+2)
```

## Acceptance criteria

- Each order independently reaches `done` with
  `listProfileInfoResult.finalResult=successResult`.
- Each result contains only the expected operational Onomondo profile.
- No profile state changes.
- No order remains indefinitely in `work`.
- Counter behaviour is recorded without assuming whether increments are per
  order, per package, or per successful result.

## Wave 2

Execute only if Wave 1 succeeds without concurrency-related errors:

1. `listProfileInfo` with OpenAPI `tagList=5A9F709192`.
2. One PSMO order containing operational `listProfileInfo` followed by
   `getRAT`, validating two ordered outcomes.

```text
Tag-list resourceId: 01a11b58-c678-7df8-99a7-3f0cb8f294d8
Combined resourceId: 01a11b58-c690-716a-8115-21a9241f6312
Created-time difference: approximately 23 milliseconds
Tag-list result: successResult; ICCID, profileName, profileState, and
  serviceProviderName returned; isdpAid and profileClass omitted as requested
Combined result: successResult; listProfileInfo outcome first, getRAT outcome
  second
Observed /work ordering: only the tag-list order was observed in /work; the
  combined order completed about 5 seconds later
Final counter_value: 15 (+2 in Wave 2, +4 over the complete experiment)
```

## Result

Passed. The REST API accepted each pair of orders concurrently, while the eIM
and eUICC processed work for this EID serially. All four orders completed
successfully, the installed Onomondo profile remained enabled, and no overlap,
procedure error, modem reset, or stuck work item was observed.

`tagList=5A9F709192` reduced the profile response to the requested fields. A
single order containing two read-only PSMOs returned two outcomes in request
order. The eUICC counter advanced once per completed order, including the order
that contained two PSMOs.

The completed tag-list order was later used as the disposable record in Test
16. Its response was archived before its API record was deleted.
