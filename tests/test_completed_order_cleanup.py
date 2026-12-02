from pathlib import Path
from typing import Any

import httpx
import pytest

from tools.onomondo_completed_order_cleanup import (
    CONFIRMATION,
    CleanupFailure,
    run,
)

RESOURCE_ID = "01a11b6e-0631-7b07-908b-9555b7367e55"


def client(handler: Any) -> httpx.Client:
    return httpx.Client(base_url="https://example.test", transport=httpx.MockTransport(handler))


def test_cleanup_archives_then_validates_delete_lifecycle(tmp_path: Path) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        if calls == ["GET"]:
            return httpx.Response(200, json={"status": "done", "outcome": []})
        if calls == ["GET", "DELETE"]:
            return httpx.Response(200, json={"status": "deleted"})
        return httpx.Response(200, json={"status": "absent"})

    archive = tmp_path / "order.json"
    with client(handler) as api:
        result = run(api, "psmo", RESOURCE_ID, archive, CONFIRMATION)
    assert calls == ["GET", "DELETE", "GET", "DELETE"]
    assert result["status"] == "passed"
    assert '"status": "done"' in archive.read_text()


def test_cleanup_requires_confirmation_and_done_state(tmp_path: Path) -> None:
    archive = tmp_path / "order.json"
    with client(lambda _: httpx.Response(200, json={"status": "new"})) as api:
        with pytest.raises(CleanupFailure, match="explicit_confirmation_required"):
            run(api, "psmo", RESOURCE_ID, archive, "no")
        with pytest.raises(CleanupFailure, match="order_is_not_done"):
            run(api, "psmo", RESOURCE_ID, archive, CONFIRMATION)
    assert not archive.exists()
