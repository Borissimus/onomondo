import httpx
import pytest

from tools.onomondo_api_inventory import InventoryFailure, ReadOnlyInventory


def test_inventory_collects_pages_and_redacts_eids() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        cursor = request.url.params.get("next_page")
        if path == "/api/eim":
            return httpx.Response(200, json={"vsn": "1.2.3", "eimCert": "secret"})
        if path == "/api/euicc":
            if cursor is None:
                return httpx.Response(
                    200,
                    json={
                        "data": [
                            {
                                "eid_value": "89033085000000000000000000876379",
                                "counter_value": 10,
                            }
                        ],
                        "pagination": {"has_more": True, "next_page": "cursor-1"},
                    },
                )
            assert cursor == "cursor-1"
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "eid_value": "89033085000000000000000000876476",
                            "counter_value": 1,
                        }
                    ],
                    "pagination": {"has_more": False, "next_page": None},
                },
            )
        if path == "/api/rest":
            return httpx.Response(
                200,
                json={
                    "data": [{"facility": "psmo", "status": "done"}],
                    "pagination": {"has_more": False, "next_page": None},
                },
            )
        return httpx.Response(
            200,
            json={"data": [], "pagination": {"has_more": False, "next_page": None}},
        )

    with httpx.Client(
        base_url="https://example.test", transport=httpx.MockTransport(handler)
    ) as client:
        result = ReadOnlyInventory(client).run()

    assert [row["eid"] for row in result["euiccs"]] == ["***876379", "***876476"]
    assert result["all_orders"]["by_status"] == {"done": 1}
    assert result["eim"]["returned_fields"] == ["eimCert", "vsn"]
    assert "secret" not in str(result)


def test_inventory_blocks_order_lookup_paths() -> None:
    with httpx.Client(base_url="https://example.test") as client:
        with pytest.raises(InventoryFailure, match="unsafe_or_unknown_endpoint_blocked"):
            ReadOnlyInventory(client).get("/api/orders/psmo/some-resource-id")
