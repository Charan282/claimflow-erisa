
import os
from dataclasses import dataclass, field
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2]

DEFAULT_DATABASE_PATH = BACKEND_DIR / "claimflow.db"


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


settings = Settings()
