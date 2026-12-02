"""Validated HTTP request schemas for the management API."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class BindDevice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    name: str = Field(min_length=1, max_length=128)
    eid: str = Field(pattern=r"^\d{32}$")


class Reconcile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resourceId: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$")


class OrderSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order: dict[str, Any]
    confirm: bool = False


class DeleteConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: bool = False
