# Test 12: Read eIM deployment information

Status: completed
Device interaction: none expected
Operation: `GET /api/eim`

## Objective

Validate the API's read-only eIM information endpoint and identify which fields
are safe for normal operational use. This is not an eUICC order and should not
require an IPAe check-in.

## Procedure

1. Call `GET /api/eim` once using the organization-owned API key on the VPS.
2. Record HTTP status, latency and returned field names.
3. Do not publish PEM certificates, ASN.1 configuration values, IP addresses,
   hostnames or identifiers verbatim.
4. Confirm that no order appears in `/rest` and no work item appears in `/work`.
5. Confirm that the selected eUICC's `counter_value` is unchanged.

## Evidence

```text
Date:
HTTP status:
Latency:
Returned field names:
eIM version (if safe to retain):
Order created: yes/no
Counter changed: yes/no
```

## Result

Executed on 2026-10-08 using `tools/onomondo_api_inventory.py` and the protected
organization-owned API key. The endpoint returned HTTP 200 and the tool
completed with `status: passed`.

```text
Date: 2026-10-08
HTTP status: 200
Returned field count: 15
eIM version: 0.0.1
consumerEuicc: false
counterValue: 1
Order created: no
Target eUICC counter changed: no (remained 9)
```

Returned field names were recorded, but certificates, host/network details and
ASN.1 configuration values were intentionally excluded from the report.

## Conclusion

`GET /api/eim` is a synchronous read-only deployment-information call. It did
not create an order, did not produce a `/work` item and did not change the
target eUICC counter.
