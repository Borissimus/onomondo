# Test 15: API contract and edge cases

Status: completed
Device interaction: none for rejection and pagination checks

## Objective

Validate authentication, request validation, absent-resource semantics and
keyset pagination without creating a valid device order or exhausting the rate
limit.

## Execution

Executed on 2026-10-08 with
`tools/onomondo_api_contract_test.py`. Independent checks were bounded to four
concurrent HTTP workers.

## Result

Passed:

- Missing and invalid authentication returned HTTP 401.
- Invalid limits (`0`, `101`, non-integer) returned HTTP 400.
- A malformed pagination cursor returned HTTP 400.
- A malformed ICCID was rejected with HTTP 400 before order creation.
- Empty PSMO, eCO, and eUICC-config arrays were rejected with HTTP 400.
- Malformed ISD-P AID and profile `tagList` values were rejected with HTTP 400.
- Missing EDR `tagList` and download activation code were rejected with HTTP
  400.
- A valid-format EID outside the organization returned HTTP 404 before order
  creation.
- An unknown order UUID returned HTTP 200 with `status=absent`.
- Pagination with `limit=1` traversed all list endpoints without repeated
  cursors or duplicate IDs.

Observed pagination counts:

```text
/api/euicc: 5 pages, 5 rows
/api/orders/download: 1 page, 0 rows
/api/orders/eco: 1 page, 1 row
/api/orders/edr: 1 page, 1 row
/api/orders/euicc: 1 page, 0 rows
/api/orders/psmo: 11 pages, 11 rows
/api/rest: 13 pages, 13 rows
/api/work: 1 page, 0 rows
```

The rate-limit boundary was intentionally not forced: deliberately causing 429
would consume the organization-wide request budget and is not required to
validate normal client behaviour.

The expanded 15-case rejection suite was repeated after Tests 16 and 17. Every
response again matched the documented status code. Pagination then reflected
the deleted disposable order and newly completed filter orders (`psmo=10`,
`rest=12`), demonstrating that the views remained internally consistent.
