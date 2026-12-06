"""Tests for hosted demonstration upload restrictions."""

import pytest

from fastapi import HTTPException

from app.core.demo_policy import (
    DATA_DIR,
    demo_mode_enabled,
    validate_demo_upload,
)
from app.core.enums import DatasetType


def test_demo_mode_disabled_by_default(monkeypatch):
    monkeypatch.delenv(
        "CLAIMFLOW_DEMO_MODE",
        raising=False,
    )

    assert demo_mode_enabled() is False


def test_local_upload_remains_unrestricted(monkeypatch):
    monkeypatch.setenv("CLAIMFLOW_DEMO_MODE", "false")

    validate_demo_upload(
        DatasetType.CLAIMS,
        b"custom,test,data",
    )


@pytest.mark.parametrize("dataset", list(DatasetType))
def test_original_sample_accepted(monkeypatch, dataset):
    monkeypatch.setenv("CLAIMFLOW_DEMO_MODE", "true")

    content = (
        DATA_DIR / f"{dataset.value}.csv"
    ).read_bytes()

    validate_demo_upload(dataset, content)


@pytest.mark.parametrize("dataset", list(DatasetType))
def test_modified_sample_rejected(monkeypatch, dataset):
    monkeypatch.setenv("CLAIMFLOW_DEMO_MODE", "true")

    content = (
        DATA_DIR / f"{dataset.value}.csv"
    ).read_bytes()

    with pytest.raises(HTTPException) as exc:
        validate_demo_upload(dataset, content + b"\n")

    assert exc.value.status_code == 403


def test_wrong_dataset_rejected(monkeypatch):
    monkeypatch.setenv("CLAIMFLOW_DEMO_MODE", "true")

    content = (DATA_DIR / "accounts.csv").read_bytes()

    with pytest.raises(HTTPException) as exc:
        validate_demo_upload(
            DatasetType.CLAIMS,
            content,
        )

    assert exc.value.status_code == 403


def test_missing_sample_fails_closed(
    monkeypatch,
    tmp_path,
):
    monkeypatch.setenv("CLAIMFLOW_DEMO_MODE", "true")

    monkeypatch.setattr(
        "app.core.demo_policy.DATA_DIR",
        tmp_path,
    )

    with pytest.raises(HTTPException) as exc:
        validate_demo_upload(
            DatasetType.CLAIMS,
            b"test",
        )

    assert exc.value.status_code == 503
