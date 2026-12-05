"""Automated tests for the interactive analyst CLI."""

import getpass
import importlib
import warnings

import pytest

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.db.session import create_database_engine
from app.models import AuditLog, User


cli = importlib.import_module(
    "app.cli.create_analyst"
)

TEST_PASSWORD = "ClaimFlow-Test-Password-2026"


@pytest.fixture
def cli_database(tmp_path, monkeypatch):
    database_path = tmp_path / "analyst_cli.db"

    engine = create_database_engine(
        f"sqlite:///{database_path.as_posix()}"
    )

    Base.metadata.create_all(engine)

    session_factory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    monkeypatch.setattr(
        cli,
        "SessionLocal",
        session_factory,
    )

    try:
        yield session_factory
    finally:
        engine.dispose()


def simulate_input(
    monkeypatch,
    *,
    email="analyst@example.com",
    full_name="Test Analyst",
    password=TEST_PASSWORD,
    confirmation=TEST_PASSWORD,
):
    normal_inputs = iter([email, full_name])
    secret_inputs = iter([password, confirmation])

    monkeypatch.setattr(
        cli.sys.stdin,
        "isatty",
        lambda: True,
    )

    monkeypatch.setattr(
        "builtins.input",
        lambda prompt: next(normal_inputs),
    )

    monkeypatch.setattr(
        cli.getpass,
        "getpass",
        lambda prompt: next(secret_inputs),
    )


def counts(session_factory):
    with session_factory() as db:
        return (
            db.scalar(
                select(func.count()).select_from(User)
            ),
            db.scalar(
                select(func.count()).select_from(AuditLog)
            ),
        )


def test_successful_cli_creation(
    monkeypatch,
    capsys,
    cli_database,
):
    simulate_input(monkeypatch)

    assert cli.main() == 0

    output = capsys.readouterr()

    assert "created successfully" in output.out
    assert "analyst@example.com" in output.out
    assert "Status: Active" in output.out
    assert output.err == ""

    assert counts(cli_database) == (1, 1)


def test_cli_never_prints_password(
    monkeypatch,
    capsys,
    cli_database,
):
    simulate_input(monkeypatch)

    assert cli.main() == 0

    output = capsys.readouterr()

    assert TEST_PASSWORD not in output.out
    assert TEST_PASSWORD not in output.err
    assert "$argon2id$" not in output.out
    assert "$argon2id$" not in output.err


def test_noninteractive_terminal_rejected(
    monkeypatch,
    capsys,
    cli_database,
):
    monkeypatch.setattr(
        cli.sys.stdin,
        "isatty",
        lambda: False,
    )

    def unexpected_input(*args):
        pytest.fail("CLI must not prompt for input")

    monkeypatch.setattr(
        "builtins.input",
        unexpected_input,
    )

    assert cli.main() == 1

    assert "interactive terminal is required" in (
        capsys.readouterr().err
    )

    assert counts(cli_database) == (0, 0)


@pytest.mark.parametrize(
    "overrides",
    [
        {"email": "invalid-email"},
        {"full_name": ""},
        {"password": "short", "confirmation": "short"},
        {"confirmation": "Different-Test-Password-2026"},
    ],
)
def test_invalid_input_rejected(
    monkeypatch,
    capsys,
    cli_database,
    overrides,
):
    simulate_input(monkeypatch, **overrides)

    assert cli.main() == 1

    assert "Validation error" in (
        capsys.readouterr().err
    )

    assert counts(cli_database) == (0, 0)


def test_duplicate_account_rejected(
    monkeypatch,
    capsys,
    cli_database,
):
    simulate_input(monkeypatch)
    assert cli.main() == 0

    capsys.readouterr()

    simulate_input(monkeypatch)
    assert cli.main() == 1

    assert "already exists" in (
        capsys.readouterr().err
    )

    assert counts(cli_database) == (1, 1)


@pytest.mark.parametrize(
    "exception_type",
    [KeyboardInterrupt, EOFError],
)
def test_input_cancellation(
    monkeypatch,
    capsys,
    cli_database,
    exception_type,
):
    simulate_input(monkeypatch)

    def cancel_input(prompt):
        raise exception_type()

    monkeypatch.setattr(
        "builtins.input",
        cancel_input,
    )

    assert cli.main() == 130

    assert "Account creation cancelled" in (
        capsys.readouterr().err
    )

    assert counts(cli_database) == (0, 0)


def test_password_entry_cancellation(
    monkeypatch,
    capsys,
    cli_database,
):
    simulate_input(monkeypatch)

    def cancel_password(prompt):
        raise KeyboardInterrupt()

    monkeypatch.setattr(
        cli.getpass,
        "getpass",
        cancel_password,
    )

    assert cli.main() == 130

    assert "Account creation cancelled" in (
        capsys.readouterr().err
    )

    assert counts(cli_database) == (0, 0)


def test_insecure_password_fallback_rejected(
    monkeypatch,
    capsys,
    cli_database,
):
    simulate_input(monkeypatch)

    def insecure_password_input(prompt):
        warnings.warn(
            "Password input would be visible",
            getpass.GetPassWarning,
        )

        pytest.fail("Insecure fallback must not continue")

    monkeypatch.setattr(
        cli.getpass,
        "getpass",
        insecure_password_input,
    )

    assert cli.main() == 1

    assert "Secure password input is unavailable" in (
        capsys.readouterr().err
    )

    assert counts(cli_database) == (0, 0)


def test_database_error_is_sanitized(
    monkeypatch,
    capsys,
    cli_database,
):
    simulate_input(monkeypatch)

    def fail_creation(*args, **kwargs):
        raise SQLAlchemyError(
            "Sensitive internal database details"
        )

    monkeypatch.setattr(
        cli,
        "create_analyst",
        fail_creation,
    )

    assert cli.main() == 1

    output = capsys.readouterr()

    assert "Database error" in output.err

    assert "Sensitive internal database details" not in (
        output.err
    )

    assert TEST_PASSWORD not in output.err

    assert counts(cli_database) == (0, 0)
