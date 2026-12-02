# Test 13: Order views and keyset pagination

Status: completed
Device interaction: none; GET requests only

## Objective

Validate read-only order inventory across facility-specific lists, `/rest`, and
`/work`, including keyset pagination and the visibility of active work.

## Endpoints

```text
GET /api/orders/download
GET /api/orders/psmo
GET /api/orders/eco
GET /api/orders/edr
GET /api/orders/euicc
GET /api/rest
GET /api/work
```

## Procedure

1. Read every facility list with a small limit and record only resource IDs.
2. Traverse pages using `pagination.next_page`, never as an offset.
3. Confirm that ordering is stable and no ID is duplicated across pages.
4. Read `/rest` and correlate each known resource ID with its facility, EID and
   status. Sanitize stored order bodies and outcomes.
5. During a later active read-only order, observe `/work` from pickup until
   completion and record its appearance/disappearance times.
6. Confirm authentication and organization scoping without intentionally
   exhausting the rate limit.

## Evidence

```text
Date:
Facility counts:
REST row count:
Pagination page size:
Duplicate ids:
Missing known ids:
Active resourceId observed in /work:
Work first seen UTC:
Work disappeared UTC:
```

## Result

Initial baseline executed on 2026-10-08 using
`tools/onomondo_api_inventory.py`.

```text
Date: 2026-10-08
eUICC count: 5
Facility counts: download=0, psmo=4, eco=0, edr=0, euicc=0
REST row count: 4
REST by facility: psmo=4
REST by status: done=4
Active work count: 0
Duplicate ids: none observed
```

All returned pages had a valid pagination envelope. The current data set fit in
one page at `limit=100`, so multi-page cursor traversal remains unverified.
Visibility of a live item in `/work` will be checked during the next read-only
device operation before this test is marked completed.

After Test 10, the views showed five PSMO orders, all in `done`. The polling
interval did not overlap the short `work` window, so `/work` visibility remains
open for a later operation.

After Tests 09 and 11, the final view contained seven completed orders:

```text
psmo: 5
edr: 1
eco: 1
download: 0
euicc config: 0
done: 7
active work: 0
```

The inventory was repeated with `limit=2`. All facility lists and `/rest` were
successfully traversed through their `pagination.next_page` cursors. Seven
unique order rows were collected without duplicate IDs or pagination-loop
errors. Multi-page keyset pagination is therefore verified. `/work` visibility
during the short execution window remains the only open part of this test.

Test 14 observed resource
`01a11b52-603b-7321-ab28-4fb89a5af879` in `/work` while its status was `work`.
The item disappeared after completion, and the second concurrently created
order was not observed there until the first had finished. Test 15 subsequently
traversed every list endpoint at `limit=1`, including 13 `/rest` pages and 11
PSMO pages, without duplicate IDs or cursor loops. All acceptance criteria are
therefore satisfied.
