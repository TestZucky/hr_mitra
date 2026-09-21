from typing import Literal

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigurationError(Exception):
    """The environment does not hold a valid configuration."""


class Settings(BaseSettings):
    """Application configuration, read from the environment (and `.env` locally).

    Defaults must be the production-safe ones. A setting without a safe default
    has no default at all, so a missing value stops the app at startup.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Used by `python -m app`. Loopback unless told otherwise; a container sets HOST=0.0.0.0.
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)

    docs_enabled: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"


def load_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as exc:
        # Name the variable and the problem, never the rejected value: it may be a secret.
        problems = "; ".join(
            f"{'.'.join(str(part) for part in error['loc']).upper()}: {error['msg']}"
            for error in exc.errors()
        )
        raise ConfigurationError(f"Invalid configuration — {problems}") from None
