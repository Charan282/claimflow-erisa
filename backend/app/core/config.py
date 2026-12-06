"""Central application configuration."""

import os
import re

from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


BACKEND_DIR = Path(__file__).resolve().parents[2]

PROJECT_ROOT = BACKEND_DIR.parent

load_dotenv(PROJECT_ROOT / ".env", override=False)

DEFAULT_DATABASE_PATH = BACKEND_DIR / "claimflow.db"


def read_bool_env(name: str, default: bool) -> bool:
    """Read a boolean environment variable."""

    value = os.getenv(name)

    if value is None:
        return default

    normalized = value.strip().lower()

    if normalized in {"true", "1", "yes"}:
        return True

    if normalized in {"false", "0", "no"}:
        return False

    raise ValueError(
        f"{name} must contain a valid boolean value"
    )


def read_int_env(name: str, default: int) -> int:
    """Read an integer environment variable."""

    value = os.getenv(name)

    if value is None:
        return default

    try:
        return int(value)

    except ValueError:
        raise ValueError(
            f"{name} must contain an integer"
        ) from None


@dataclass(frozen=True)
class Settings:
    """Central application configuration."""

    app_name: str = "ClaimFlow"

    app_version: str = "0.1.0"

    database_url: str = field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL",
            f"sqlite:///{DEFAULT_DATABASE_PATH.as_posix()}",
        )
    )

    auth_session_ttl_seconds: int = field(
        default_factory=lambda: read_int_env(
            "AUTH_SESSION_TTL_SECONDS",
            28800,
        )
    )

    auth_cookie_name: str = field(
        default_factory=lambda: os.getenv(
            "AUTH_COOKIE_NAME",
            "claimflow_session",
        )
    )

    auth_cookie_secure: bool = field(
        default_factory=lambda: read_bool_env(
            "AUTH_COOKIE_SECURE",
            False,
        )
    )

    auth_allowed_origin: str = field(
        default_factory=lambda: os.getenv(
            "AUTH_ALLOWED_ORIGIN",
            "http://127.0.0.1:5173",
        )
    )

    def __post_init__(self) -> None:
        """Reject invalid authentication configuration."""

        if not 300 <= self.auth_session_ttl_seconds <= 86400:
            raise ValueError(
                "Session lifetime must be between "
                "300 and 86400 seconds"
            )

        if not re.fullmatch(
            r"[A-Za-z0-9_-]+",
            self.auth_cookie_name,
        ):
            raise ValueError(
                "Invalid authentication cookie name"
            )

        if not self.auth_allowed_origin.strip():
            raise ValueError(
                "Authentication allowed origin is required"
            )


settings = Settings()
