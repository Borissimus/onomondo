"""Shared, security-sensitive helpers for operator command-line tools."""

import argparse
import getpass
import json
import os
from pathlib import Path
from typing import Any

import httpx

DEFAULT_ONOMONDO_URL = "https://app.esim-iot.onomondo.com"
FACILITIES = ("download", "psmo", "eco", "edr", "euicc")


def read_api_key(args: argparse.Namespace, error_type: type[RuntimeError]) -> str:
    path = getattr(args, "api_key_file", None)
    if path:
        value = Path(path).read_text(encoding="utf-8").strip()
    elif os.environ.get("ONOMONDO_API_KEY"):
        value = os.environ["ONOMONDO_API_KEY"].strip()
    else:
        value = getpass.getpass("Onomondo API key: ").strip()
    if not value or any(char.isspace() for char in value):
        raise error_type("missing_or_invalid_api_key")
    return value


def onomondo_client(base_url: str, key: str, user_agent: str) -> httpx.Client:
    return httpx.Client(
        base_url=base_url.rstrip("/"),
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {key}",
            "User-Agent": user_agent,
        },
        timeout=httpx.Timeout(30, connect=10),
        follow_redirects=False,
    )


def write_private_json(path: Path, value: Any, *, exclusive: bool = False) -> None:
    flags = os.O_WRONLY | os.O_CREAT | (os.O_EXCL if exclusive else os.O_TRUNC)
    descriptor = os.open(path, flags, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
    except Exception:
        if exclusive:
            path.unlink(missing_ok=True)
        raise
    os.chmod(path, 0o600)
