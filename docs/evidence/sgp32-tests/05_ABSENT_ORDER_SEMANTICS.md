# Test 05: Absent-order semantics

Status: completed
Profile impact: none; GET request only

## Objective

Confirm that an unknown order ID returns HTTP 200 with `status: absent`, and
verify that the local service distinguishes this from authentication, transport
and server failures.

## Preconditions

- [ ] Generate a fresh random UUID that has never been submitted as an order.
- [ ] Use an authenticated request and normal polling rate.

## Procedure

1. Generate and record a random UUID.
2. Request `GET /api/orders/psmo/{randomUuid}` once.
3. Record HTTP status, content type and response body.
4. Verify that no local operation is created and no POST request is emitted.
5. Verify local normalization of `absent` as a terminal missing-order state,
   not as success and not as HTTP 404.

## Evidence

```text
Date: 2026-10-08
Random UUID: 0ea38493-bca6-48a4-91bb-fe3ad719a236
HTTP status: 200
SGP.32 status: absent
Timestamp: null
Operations: empty
Outcome keys: empty
Debug info: absent
Unexpected side effects: none
```

## Acceptance criteria

- HTTP response is `200`.
- Response contains `status: absent`.
- No profile or order-changing request is sent.
- The local service does not report a successful profile refresh.

## Result

Passed. `tools/onomondo_order_lookup.py` normalized the HTTP 200 response as
`absent` without creating a local or upstream order and without treating the
response as a successful profile operation.
