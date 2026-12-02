from typing import Any
from uuid import UUID

import httpx
import pytest

from tools.onomondo_readonly_order import ReadOnlyOrder, ReadOnlyOrderFailure

EID = "89033085000000000000000000876379"
RESOURCE_ID = "01a115f5-9472-75f9-b1a0-bd8b9cedbb25"


def client(handler: Any) -> httpx.Client:
    return httpx.Client(base_url="https://example.test", transport=httpx.MockTransport(handler))


def test_get_rat_uses_exact_allowlisted_payload_and_sanitizes_result() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "POST":
            assert request.url.path == "/api/orders/psmo"
            assert request.read().decode() == (
                '{"eidValue":"89033085000000000000000000876379","order":{"psmo":[{"getRAT":{}}]}}'
            )
            return httpx.Response(201, json={"resourceId": RESOURCE_ID, "lookup": "unused"})
        assert request.url.path == f"/api/orders/psmo/{RESOURCE_ID}"
        return httpx.Response(
            200,
            json={
                "status": "done",
                "timestamp": "2026-10-08T10:00:00Z",
                "outcome": [
                    {
                        "getRATResult": [
                            {
                                "pprUpdateControl": False,
                                "ppr1": True,
                                "ppr2": True,
                                "allowedOperators": [{"mccMnc": "52F510"}],
                                "consentRequired": False,
                            }
                        ]
                    }
                ],
            },
        )

    with client(handler) as api:
        result = ReadOnlyOrder(api, "get-rat", EID, sleep=lambda _: None).run()

    UUID(result["resourceId"])
    assert result["status"] == "passed"
    assert result["eid"] == "***876379"
    assert result["result"]["entries"][0]["ppr1"] is True
    assert len(requests) == 2


def test_resume_does_not_submit_an_order() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        return httpx.Response(
            200,
            json={
                "status": "done",
                "outcome": [{"euiccDataResult": {"edrResult": "ok", "euiccData": {}}}],
            },
        )

    with client(handler) as api:
        result = ReadOnlyOrder(api, "edr", EID, sleep=lambda _: None).run(RESOURCE_ID)
    assert result["result"] == {"edrResult": "ok", "returnedFields": [], "valueLengths": {}}


def test_unknown_or_mutated_request_is_blocked() -> None:
    with client(lambda _: httpx.Response(500)) as api:
        order = ReadOnlyOrder(api, "get-rat", EID)
        with pytest.raises(ReadOnlyOrderFailure, match="unsafe_or_unknown_request_blocked"):
            order.request(
                "POST",
                "/api/orders/psmo",
                {"eidValue": EID, "order": {"psmo": [{"disable": {"iccid": "x"}}]}},
            )


def test_list_iccid_requires_and_uses_a_printed_form_iccid() -> None:
    with client(lambda _: httpx.Response(500)) as api:
        with pytest.raises(ValueError, match="requires a valid printed-form ICCID"):
            ReadOnlyOrder(api, "list-iccid", EID)
        order = ReadOnlyOrder(api, "list-iccid", EID, iccid="89457300000045623769")
        assert order.order_spec() == (
            "psmo",
            {"psmo": [{"listProfileInfo": {"searchCriteria": {"iccid": "89457300000045623769"}}}]},
        )


def test_list_aid_requires_and_uses_an_uppercase_hex_aid() -> None:
    with client(lambda _: httpx.Response(500)) as api:
        with pytest.raises(ValueError, match="requires an uppercase hexadecimal ISD-P AID"):
            ReadOnlyOrder(api, "list-aid", EID)
        order = ReadOnlyOrder(
            api,
            "list-aid",
            EID,
            isdp_aid="A0000005591010FFFFFFFF8900001200",
        )
        assert order.order_spec() == (
            "psmo",
            {
                "psmo": [
                    {
                        "listProfileInfo": {
                            "searchCriteria": {"isdpAid": "A0000005591010FFFFFFFF8900001200"}
                        }
                    }
                ]
            },
        )


def test_procedure_error_fails_closed() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"status": "done", "outcome": [{"procedureError": "badPsmo"}]},
        )

    with client(handler) as api:
        with pytest.raises(ReadOnlyOrderFailure, match="procedure_error: badPsmo"):
            ReadOnlyOrder(api, "get-rat", EID).run(RESOURCE_ID)
