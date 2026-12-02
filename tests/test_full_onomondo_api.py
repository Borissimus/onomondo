import json
import time

import httpx
import pytest
from sgp32.onomondo import Onomondo
from sgp32.operations import InvalidOrder, validate_order
from sgp32.storage import Euicc, Operation, Profile
from sgp32.worker import Worker
from sqlalchemy import select

from tests.conftest import EID, ICCID

READ_ONLY_ORDERS = [
    ("psmo", {"psmo": [{"listProfileInfo": {}}]}, "list_profile_info"),
    ("psmo", {"psmo": [{"getRAT": {}}]}, "get_rat"),
    ("eco", {"eco": [{"listEim": {}}]}, "list_eim"),
    ("edr", {"edr": {"tagList": "80BF20"}}, "euicc_data_request"),
]

MUTATING_ORDERS = [
    ("download", {"download": {"activationCode": "LPA:1$rsp.example$CODE"}}),
    ("psmo", {"psmo": [{"enable": {"iccid": ICCID, "rollback": True}}]}),
    ("psmo", {"psmo": [{"disable": {"iccid": ICCID}}]}),
    ("psmo", {"psmo": [{"delete": {"iccid": ICCID}}]}),
    (
        "psmo",
        {"psmo": [{"configureAutoEnable": {"autoEnableFlag": True, "smdpAddress": "rsp.example"}}]},
    ),
    ("psmo", {"psmo": [{"setFallbackAttribute": {"iccid": ICCID}}]}),
    ("psmo", {"psmo": [{"unsetFallbackAttribute": {}}]}),
    ("psmo", {"psmo": [{"setDefaultDpAddress": {"defaultDpAddress": "rsp.example"}}]}),
    ("eco", {"eco": [{"addEim": {"eimConfigurationData": "A0FF"}}]}),
    ("eco", {"eco": [{"updateEim": {"eimConfigurationData": "A0FF"}}]}),
    ("eco", {"eco": [{"deleteEim": {"eimId": "test-eim"}}]}),
    (
        "euicc",
        {
            "euicc": [
                {"counterValue": 2},
                {"consumerEuicc": False},
                {"associationToken": 2},
                {"signAlgo": "prime256v1"},
                {"signPubKey": "04AABB"},
            ]
        },
    ),
]


@pytest.mark.parametrize(("facility", "order", "operation_type"), READ_ONLY_ORDERS)
def test_read_only_orders_run_through_backend_queue(
    backend, db, settings, facility, order, operation_type
):
    api, fake, upstream = backend
    outcomes = {
        "list_profile_info": fake.states[-1],
        "get_rat": {"status": "done", "outcome": [{"getRATResult": []}]},
        "list_eim": {
            "status": "done",
            "outcome": [{"listEimResult": {"finalResult": "successResult", "eimIdList": []}}],
        },
        "euicc_data_request": {
            "status": "done",
            "outcome": [{"euiccDataResult": {"edrResult": "ok", "euiccData": {}}}],
        },
    }
    fake.states[-1] = outcomes[operation_type]
    assert api.post("/api/v1/euiccs/sync").status_code == 200
    response = api.post(
        f"/api/v1/euiccs/{EID}/orders/{facility}",
        json={"order": order},
        headers={"Idempotency-Key": f"test-{facility}-{operation_type}"},
    )
    assert response.status_code == 202
    assert response.json()["operationType"] == operation_type
    worker, now = Worker(db, upstream, settings), time.time()
    for index in range(4):
        worker.tick(now + index * 15)
    operation = api.get("/api/v1/operations/" + response.json()["operationId"]).json()
    assert operation["state"] == "succeeded"
    post = next(call for call in fake.calls if call.method == "POST")
    assert post.url.path == f"/api/orders/{facility}"
    assert json.loads(post.content) == {"eidValue": EID, "order": order}


@pytest.mark.parametrize(("facility", "order"), MUTATING_ORDERS)
def test_mutating_orders_are_allowlisted_but_require_confirmation(backend, db, facility, order):
    api, _, _ = backend
    api.post("/api/v1/euiccs/sync")
    if facility == "psmo" and any(
        set(item) & {"enable", "disable", "delete"} for item in order.get("psmo", [])
    ):
        with db.session() as session:
            card = session.get(Euicc, EID)
            card.profiles_observed_at = time.time()
            session.add(
                Profile(
                    eid=EID,
                    iccid=ICCID,
                    state="disabled",
                    name="test",
                    provider="test",
                    profile_class="operational",
                    fallback=False,
                )
            )
            session.add(
                Profile(
                    eid=EID,
                    iccid="8945000000000000027",
                    state="enabled",
                    name="base",
                    provider="test",
                    profile_class="operational",
                    fallback=False,
                )
            )
    path = f"/api/v1/euiccs/{EID}/orders/{facility}"
    assert api.post(path, json={"order": order}).status_code == 409
    accepted = api.post(
        path,
        json={"order": order, "confirm": True},
        headers={"Idempotency-Key": f"confirmed-{facility}-{len(json.dumps(order))}"},
    )
    assert accepted.status_code == 202


def test_enable_defaults_to_rollback_and_lifecycle_policy_fails_closed(backend, db):
    api, _, _ = backend
    api.post("/api/v1/euiccs/sync")
    path = f"/api/v1/euiccs/{EID}/orders/psmo"
    enable = {"psmo": [{"enable": {"iccid": ICCID}}]}
    assert api.post(path, json={"order": enable, "confirm": True}).status_code == 409

    with db.session() as session:
        card = session.get(Euicc, EID)
        card.profiles_observed_at = time.time()
        session.add(
            Profile(
                eid=EID,
                iccid=ICCID,
                state="enabled",
                name="base",
                provider="test",
                profile_class="operational",
                fallback=False,
            )
        )

    assert api.post(path, json={"order": enable, "confirm": True}).status_code == 202
    operation_id = api.post(
        path,
        json={"order": {"psmo": [{"disable": {"iccid": ICCID}}]}, "confirm": True},
    )
    # The enable operation holds the EID lock; policy is nevertheless covered below directly
    # after clearing the queued test operation.
    assert operation_id.status_code == 409
    with db.session() as session:
        queued = session.scalar(select(Operation).where(Operation.active_eid == EID))
        session.delete(queued)
    response = api.post(
        path,
        json={"order": {"psmo": [{"disable": {"iccid": ICCID}}]}, "confirm": True},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "cannot_disable_only_enabled_profile"


def test_lifecycle_policy_rejects_stale_inventory(backend, db, settings):
    api, _, _ = backend
    api.post("/api/v1/euiccs/sync")
    with db.session() as session:
        card = session.get(Euicc, EID)
        card.profiles_observed_at = time.time() - settings.profile_inventory_max_age - 1
        session.add(
            Profile(
                eid=EID,
                iccid=ICCID,
                state="disabled",
                name="test",
                provider="test",
                profile_class="operational",
                fallback=False,
            )
        )
    response = api.post(
        f"/api/v1/euiccs/{EID}/orders/psmo",
        json={
            "order": {"psmo": [{"enable": {"iccid": ICCID}}]},
            "confirm": True,
        },
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "profile_inventory_stale"


def test_known_bad_smdp_oid_and_unknown_payloads_are_blocked(backend):
    api, _, _ = backend
    api.post("/api/v1/euiccs/sync")
    response = api.post(
        f"/api/v1/euiccs/{EID}/orders/psmo",
        json={
            "confirm": True,
            "order": {
                "psmo": [{"configureAutoEnable": {"autoEnableFlag": True, "smdpOid": "1.2.3"}}]
            },
        },
    )
    assert response.status_code == 422
    with pytest.raises(InvalidOrder):
        validate_order("psmo", {"psmo": [{"rawApdu": {}}]})


def test_download_activation_code_is_encrypted_at_rest_and_redacted(backend, db):
    api, _, _ = backend
    api.post("/api/v1/euiccs/sync")
    code = "LPA:1$rsp.example$SENSITIVE-CODE"
    response = api.post(
        f"/api/v1/euiccs/{EID}/orders/download",
        json={"confirm": True, "order": {"download": {"activationCode": code}}},
    )
    assert response.status_code == 202
    operation_id = response.json()["operationId"]
    with db.session() as session:
        stored = session.get(Operation, operation_id).request
        assert set(stored) == {"sealed"}
        assert code not in json.dumps(stored)
    visible = api.get("/api/v1/operations/" + operation_id).text
    assert code not in visible


def test_complete_read_views_and_keyset_pagination(settings):
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(
            request.url.path + ("?" + request.url.query.decode() if request.url.query else "")
        )
        if request.url.path == "/api/eim":
            return httpx.Response(200, json={"eimId": "test-eim"})
        if request.url.path == "/api/rest":
            if request.url.params.get("next_page"):
                return httpx.Response(
                    200,
                    json={
                        "data": [{"resource_id": "b"}],
                        "pagination": {"has_more": False, "next_page": None},
                    },
                )
            return httpx.Response(
                200,
                json={
                    "data": [{"resource_id": "a"}],
                    "pagination": {"has_more": True, "next_page": "cursor-a"},
                },
            )
        if request.url.path == "/api/work":
            return httpx.Response(
                200,
                json={"data": [], "pagination": {"has_more": False, "next_page": None}},
            )
        if request.url.path == "/api/orders/psmo":
            return httpx.Response(
                200,
                json={
                    "data": ["order-a"],
                    "pagination": {"has_more": False, "next_page": None},
                },
            )
        raise AssertionError(request.url)

    upstream = Onomondo(settings, httpx.MockTransport(handler))
    assert upstream.eim_info()["eimId"] == "test-eim"
    assert [row["resource_id"] for row in upstream.all_orders()] == ["a", "b"]
    assert upstream.work() == []
    assert upstream.list_orders("psmo") == ["order-a"]
    assert "/api/rest?limit=100&next_page=cursor-a" in calls


def test_order_record_delete_refuses_work(backend):
    api, fake, _ = backend
    fake.states = [{"status": "work"}]
    response = api.request(
        "DELETE",
        "/api/v1/upstream/orders/psmo/resource-1",
        json={"confirm": True},
        headers={"Idempotency-Key": "delete-work"},
    )
    assert response.status_code == 409
    assert not any(call.method == "DELETE" for call in fake.calls)
