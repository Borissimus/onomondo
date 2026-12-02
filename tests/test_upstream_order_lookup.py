import httpx
import pytest

from tools.onomondo_order_lookup import LookupFailure, lookup

RESOURCE_ID = "01a115f5-9472-75f9-b1a0-bd8b9cedbb25"


def test_lookup_sanitizes_resource_outcome_and_debug_info() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == f"/api/orders/psmo/{RESOURCE_ID}"
        return httpx.Response(
            200,
            json={
                "status": "done",
                "timestamp": "2026-10-08T10:00:00Z",
                "resource": {
                    "eidValue": "secret-eid",
                    "order": {"psmo": [{"getRAT": {}}]},
                },
                "outcome": [{"getRATResult": [{"secret": "value"}]}],
                "debuginfo": "secret-debug-info",
            },
        )

    with httpx.Client(
        base_url="https://example.test", transport=httpx.MockTransport(handler)
    ) as client:
        result = lookup(client, "psmo", RESOURCE_ID)

    assert result["operations"] == ["getRAT"]
    assert result["outcomeKeys"] == [["getRATResult"]]
    assert result["hasDebugInfo"] is True
    assert "secret" not in str(result)


def test_lookup_accepts_absent_as_a_terminal_missing_order() -> None:
    with httpx.Client(
        base_url="https://example.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"status": "absent"})),
    ) as client:
        result = lookup(client, "edr", RESOURCE_ID)
    assert result["status"] == "absent"
    assert result["outcomeKeys"] == []


def test_lookup_rejects_unknown_status() -> None:
    with httpx.Client(
        base_url="https://example.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"status": "deleted"})),
    ) as client:
        with pytest.raises(LookupFailure, match="unknown_order_status"):
            lookup(client, "psmo", RESOURCE_ID)
