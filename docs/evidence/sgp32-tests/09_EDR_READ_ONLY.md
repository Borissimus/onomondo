# Test 09: Read-only EDR retrieval

Status: completed
Profile impact: read-only data request

## Objective

Retrieve eUICC data through the EDR facility and validate its asynchronous order
lifecycle without modifying profile, eIM, or SM-DP+ state.

## Confirmed API contract

```http
POST /api/orders/edr
GET /api/orders/edr/{resourceId}
```

```json
{
  "eidValue": "<EID>",
  "order": {
    "edr": {
      "tagList": "80BF20BF228384A5A688A9BF2B"
    }
  }
}
```

The OpenAPI 2.0.0 contract describes the tag list as a concatenation of BER-TLV
tags and documents `euiccDataResult.edrResult` as one of `ok`,
`incorrectTagList`, `euiccCiPKIdNotFound`, or `undefinedError`.

Potential returned fields are `defaultSmdpAddress`, `euiccInfo1`, `euiccInfo2`,
`rootSmdsAddress`, `associationToken`, `eumCertificate`, `euiccCertificate`,
`ipaCapabilities`, `deviceInfo`, and `notificationsList`. Certificates and
opaque ASN.1 values must be treated as sensitive technical evidence and not
published verbatim.

## Procedure

1. Record the OpenAPI version and the exact tag list.
2. Record the initial inventory and `counter_value`.
3. Submit exactly one EDR order using the documented example tag list.
5. Preserve its `resourceId` and poll every 15 seconds.
6. Validate the terminal status and documented success result.
7. Store only sanitized, non-secret evidence.
8. Re-read inventory and profile state to confirm no change.
9. Record whether `counter_value` changed.

## Confirmed schema

```text
Endpoint: POST /api/orders/edr
Lookup: GET /api/orders/edr/{resourceId}
Tag list: 80BF20BF228384A5A688A9BF2B
Success result: euiccDataResult.edrResult == ok
Expected impact: read-only eUICC data retrieval
```

## Result

Executed successfully on 2026-10-08 with the documented example tag list.

```text
Masked EID: ***876379
Initial counter_value: 10
resourceId: 01a11b21-1425-7dac-865c-0f4a81f53450
Created UTC: 2026-10-08T10:48:35.109Z
Done observed UTC: 2026-10-08T11:03:19.158399Z
Upstream timestamp: 2026-10-08T11:03:13.851Z
Approximate duration: 14 minutes 44 seconds
edrResult: ok
Final counter_value: 10
Unexpected side effects: none observed
```

Returned fields and sanitized lengths:

| Field | Length |
| --- | ---: |
| `associationToken` | integer; length not applicable |
| `deviceInfo` | 40 |
| `euiccCertificate` | 1050 |
| `euiccInfo1` | 112 |
| `euiccInfo2` | 268 |
| `eumCertificate` | 1438 |
| `rootSmdsAddress` | 15 |

No returned value, certificate, address or ASN.1 payload was written to the
sanitized report. The API's `counter_value` remained 10 after EDR completion.

## Conclusion

The documented EDR request is confirmed to work as a read-only operation on the
physical beta eUICC. Unlike the preceding `getRAT` PSMO, this observed EDR did
not advance the API-visible `counter_value`.

## Evidence

```text
Date:
Masked EID:
Initial counter_value:
resourceId:
Created UTC:
Work UTC:
Done UTC:
edrResult:
Returned field names:
Final counter_value:
Unexpected side effects:
```
