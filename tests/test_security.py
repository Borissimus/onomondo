import pytest
from argon2 import PasswordHasher
from cryptography.fernet import Fernet
from pydantic import ValidationError
from sgp32.config import Settings
from sgp32_common.security import scrub


def test_fail_closed(monkeypatch):
    for name in (
        "ONOMONDO_API_KEY",
        "ONOMONDO_API_KEY_FILE",
        "OPERATOR_PASSWORD_HASH",
        "OPERATOR_PASSWORD_HASH_FILE",
    ):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(ValidationError):
        Settings()


def test_redaction():
    value = {
        "Authorization": "Bearer private",
        "activationCode": "1$host$secret",
        "nested": {
            "imsi": "001010123456789",
            "iccid": "8945000000000000001",
            "eid": "89000000000000000000000000000001",
        },
        "text": "Bearer private 001010123456789 password=hunter2 1$host$secret",
    }
    rendered = str(scrub(value))
    for secret in (
        "private",
        "hunter2",
        "001010123456789",
        "8945000000000000001",
        "89000000000000000000000000000001",
        "1$host$secret",
    ):
        assert secret not in rendered


def test_only_explicitly_configured_secret_files_are_loaded(tmp_path):
    local = tmp_path / ".local"
    local.mkdir()
    api_key = local / "api-keys.md"
    operator_hash = local / "operator_argon2id"
    encryption_key = local / "operation_encryption_key"
    api_key.write_text("explicit-test-key")
    operator_hash.write_text(PasswordHasher(time_cost=1, memory_cost=8192).hash("test"))
    encryption_key.write_text(Fernet.generate_key().decode())

    settings = Settings(
        onomondo_api_key_file=api_key,
        operator_password_hash_file=operator_hash,
        operation_encryption_key_file=encryption_key,
    )

    assert settings.onomondo_api_key.get_secret_value() == "explicit-test-key"


def test_registered_secrets_redacted_in_arbitrary_fields(settings):
    value = scrub({"unexpected": settings.onomondo_api_key.get_secret_value()}, identifiers=False)
    assert value["unexpected"] == "[REDACTED]"


def test_device_package_has_no_backend_secret_dependency():
    from pathlib import Path

    for path in Path("device-agent/sgp32_agent").glob("*.py"):
        source = path.read_text()
        assert "ONOMONDO_API_KEY" not in source
        assert "from sgp32." not in source


def test_https_and_poll_minimum(settings):
    value = settings.model_dump()
    for update in ({"onomondo_api_url": "http://example.invalid/api"}, {"poll_interval": 9}):
        with pytest.raises(ValidationError):
            Settings(**{**value, **update})
