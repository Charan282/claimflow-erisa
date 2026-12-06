"""Security restrictions for the hosted demonstration."""

import os
from pathlib import Path

from fastapi import HTTPException

from app.core.enums import DatasetType


DATA_DIR = Path(__file__).resolve().parents[3] / "data"


def demo_mode_enabled() -> bool:
    return (
        os.getenv("CLAIMFLOW_DEMO_MODE", "false")
        .strip()
        .lower()
        == "true"
    )


def validate_demo_upload(
    dataset: DatasetType,
    content: bytes,
) -> None:
    """Permit only original sample datasets in demo mode."""

    if not demo_mode_enabled():
        return

    sample = DATA_DIR / f"{dataset.value}.csv"

    if not sample.is_file():
        raise HTTPException(
            status_code=503,
            detail="Demo sample dataset is unavailable",
        )

    if content != sample.read_bytes():
        raise HTTPException(
            status_code=403,
            detail=(
                "Hosted demo accepts only the original "
                "fictional sample datasets."
            ),
        )
