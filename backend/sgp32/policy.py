"""Domain safety policy for state-changing eUICC operations."""

import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from sgp32.storage import Euicc, Profile


class PolicyViolation(ValueError):
    """A stable policy error suitable for an API error code and audit record."""


def enforce_profile_policy(
    session: Session,
    eid: str,
    order: dict[str, Any],
    *,
    inventory_max_age: float,
    now: float | None = None,
) -> None:
    """Validate a lifecycle PSMO against a recent inventory, including batch effects."""
    items = order.get("psmo")
    if not isinstance(items, list):
        return
    lifecycle = [
        item
        for item in items
        if isinstance(item, dict) and set(item) & {"enable", "disable", "delete"}
    ]
    if not lifecycle:
        return
    card = session.get(Euicc, eid)
    if card is None:
        raise PolicyViolation("unknown_euicc")
    profiles = list(session.scalars(select(Profile).where(Profile.eid == eid)))
    observed_at = card.profiles_observed_at
    current_time = time.time() if now is None else now
    if observed_at is None or not profiles:
        raise PolicyViolation("profile_inventory_required")
    if observed_at > current_time + 30 or current_time - observed_at > inventory_max_age:
        raise PolicyViolation("profile_inventory_stale")

    states = {profile.iccid: profile.state for profile in profiles}
    for item in lifecycle:
        name, params = next(iter(item.items()))
        iccid = params["iccid"]
        if iccid not in states:
            raise PolicyViolation("profile_not_in_observed_inventory")
        if name == "enable":
            for known in states:
                states[known] = "disabled"
            states[iccid] = "enabled"
        elif name == "disable":
            if states[iccid] == "enabled" and sum(x == "enabled" for x in states.values()) <= 1:
                raise PolicyViolation("cannot_disable_only_enabled_profile")
            states[iccid] = "disabled"
        else:
            if states[iccid] == "enabled":
                raise PolicyViolation("cannot_delete_enabled_profile")
            if len(states) <= 1:
                raise PolicyViolation("cannot_delete_last_profile")
            del states[iccid]
