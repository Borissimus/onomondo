from pathlib import Path
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sgp32_common.security import register_secret


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore", hide_input_in_errors=True)
    database_url_file: Path | None = None
    database_url: SecretStr = SecretStr("sqlite:///./data/sgp32.db")
    operator_username: str = "admin"
    operator_password_hash: SecretStr | None = None
    operator_password_hash_file: Path | None = None
    onomondo_api_url: str = "https://app.esim-iot.onomondo.com/api"
    onomondo_api_key: SecretStr | None = None
    onomondo_api_key_file: Path | None = None
    onomondo_schema_confirmed: bool = False
    onomondo_ca_file: Path | None = None
    operation_encryption_key: SecretStr | None = None
    operation_encryption_key_file: Path | None = None
    poll_interval: float = Field(default=15, ge=10)
    operation_timeout: float = Field(default=1800, ge=60)
    profile_inventory_max_age: float = Field(default=900, ge=60)
    outbox_retention: float = Field(default=7 * 24 * 3600, ge=3600)
    observation_retention: float = Field(default=30 * 24 * 3600, ge=3600)
    cleanup_interval: float = Field(default=3600, ge=60)

    @model_validator(mode="after")
    def validate_secrets(self) -> "Settings":
        for field in (
            "operator_password_hash",
            "onomondo_api_key",
            "database_url",
            "operation_encryption_key",
        ):
            path = getattr(self, field + "_file")
            if path:
                if path.name == "api-keys.md":
                    raise ValueError("Forbidden secret source")
                resolved = path.resolve()
                if resolved.name == "api-keys.md":
                    raise ValueError("Forbidden secret source")
                try:
                    value = resolved.read_text().strip()
                except OSError:
                    raise ValueError("Required secret file unavailable") from None
                setattr(self, field, SecretStr(value))
            secret = getattr(self, field)
            if field == "operation_encryption_key" and not secret:
                continue
            if (
                not secret
                or not secret.get_secret_value()
                or "REPLACE_ME" in secret.get_secret_value()
            ):
                raise ValueError("Required secret missing")
            register_secret(secret.get_secret_value())
        assert self.operator_password_hash
        if not self.operator_password_hash.get_secret_value().startswith("$argon2id$"):
            raise ValueError("Operator password must be an Argon2id hash")
        if self.operation_encryption_key:
            try:
                Fernet(self.operation_encryption_key.get_secret_value().encode())
            except (TypeError, ValueError):
                raise ValueError("Operation encryption key must be a Fernet key") from None
        url = urlsplit(self.onomondo_api_url)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
        ):
            raise ValueError("Onomondo URL must be a credential-free HTTPS URL")
        return self
