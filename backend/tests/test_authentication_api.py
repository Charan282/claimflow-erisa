"""HTTP integration tests for analyst authentication."""

from dataclasses import replace
from datetime import timedelta
from http.cookies import SimpleCookie

import pytest

from fastapi.testclient import TestClient

from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

import app.api.session_cookies as cookie_module
import app.api.rate_limit as rate_limit_module

from app.core.config import settings

from app.core.session_tokens import (
    generate_session_token,
    hash_session_token,
)

from app.db.base import Base

from app.db.session import (
    create_database_engine,
    get_db,
)

from app.db.types import utc_now

from app.main import app

from app.models import (
    AuditLog,
    AuthSession,
    User,
)

from app.services.analysts import create_analyst


EMAIL = "analyst@example.com"
PASSWORD = "ClaimFlow-Test-Password-2026"

LOGIN = "/api/auth/login"
ME = "/api/auth/me"
LOGOUT = "/api/auth/logout"

COOKIE = settings.auth_cookie_name

HEADERS = {
    "Origin": settings.auth_allowed_origin,
}


@pytest.fixture
def api_environment(tmp_path, monkeypatch):
    """Create an isolated database and override get_db."""

    engine = create_database_engine(
        f"sqlite:///{tmp_path / 'auth_api.db'}"
    )

    Base.metadata.create_all(engine)

    factory = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )

    with factory() as db:
        analyst = create_analyst(
            db,
            email=EMAIL,
            full_name="Test Analyst",
            password=PASSWORD,
        )

    def override_get_db():
        with factory() as db:
            try:
                yield db
            except Exception:
                db.rollback()
                raise

    monkeypatch.setattr(
        cookie_module,
        "settings",
        replace(
            settings,
            auth_cookie_secure=False,
        ),
    )

    monkeypatch.setattr(
        rate_limit_module,
        "login_rate_limiter",
        rate_limit_module.SlidingWindowRateLimiter(),
    )

    previous_overrides = dict(
        app.dependency_overrides
    )

    app.dependency_overrides[get_db] = (
        override_get_db
    )

    try:
        with TestClient(app) as client:
            yield client, factory, analyst.id

    finally:
        app.dependency_overrides.clear()

        app.dependency_overrides.update(
            previous_overrides
        )

        engine.dispose()


def sign_in(client):
    response = client.post(
        LOGIN,
        json={
            "email": EMAIL,
            "password": PASSWORD,
        },
        headers=HEADERS,
    )

    assert response.status_code == 200

    return response


def parse_cookie(response):
    cookies = SimpleCookie()

    cookies.load(
        response.headers["set-cookie"]
    )

    return cookies[COOKIE]


def test_successful_login(api_environment):
    client, factory, analyst_id = api_environment

    response = sign_in(client)

    payload = response.json()

    assert set(payload) == {
        "analyst",
        "expires_at",
    }

    assert payload["analyst"] == {
        "id": analyst_id,
        "email": EMAIL,
        "full_name": "Test Analyst",
        "is_active": True,
    }

    cookie = parse_cookie(response)

    assert cookie["httponly"]
    assert cookie["samesite"].lower() == "lax"
    assert cookie["path"] == "/api"
    assert not cookie["domain"]
    assert not cookie["secure"]

    assert 0 < int(cookie["max-age"]) <= (
        settings.auth_session_ttl_seconds
    )

    assert response.headers["cache-control"] == (
        "no-store"
    )

    token = cookie.value

    with factory() as db:
        session = db.scalar(
            select(AuthSession).where(
                AuthSession.token_hash
                == hash_session_token(token)
            )
        )

        assert session is not None
        assert session.user_id == analyst_id

        user = db.get(User, analyst_id)

        for secret in (
            PASSWORD,
            token,
            user.password_hash,
            session.token_hash,
        ):
            assert secret not in response.text


@pytest.mark.parametrize(
    "email,password",
    [
        (EMAIL, "incorrect-password"),
        ("unknown@example.com", PASSWORD),
        ("invalid-email", PASSWORD),
    ],
)
def test_invalid_credentials(
    api_environment,
    email,
    password,
):
    client, factory, _ = api_environment

    response = client.post(
        LOGIN,
        json={
            "email": email,
            "password": password,
        },
        headers=HEADERS,
    )

    assert response.status_code == 401

    assert response.json() == {
        "detail": "Invalid email or password",
    }

    assert "set-cookie" not in response.headers

    with factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(AuthSession)
        ) == 0

        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.action
                == "AUTH_LOGIN_FAILED"
            )
        )

        assert audit is not None
        assert audit.user_id is None


@pytest.mark.parametrize(
    "payload",
    [
        {"password": PASSWORD},
        {"email": EMAIL},
        {"email": 123, "password": PASSWORD},
        {"email": EMAIL, "password": ""},
        {"email": EMAIL, "password": "A" * 129},
        {
            "email": EMAIL,
            "password": PASSWORD,
            "is_admin": True,
        },
    ],
)
def test_safe_validation_errors(
    api_environment,
    payload,
):
    client, _, _ = api_environment

    response = client.post(
        LOGIN,
        json=payload,
        headers=HEADERS,
    )

    assert response.status_code == 422

    assert response.json() == {
        "detail": "Invalid request data",
    }

    assert PASSWORD not in response.text

    assert "set-cookie" not in response.headers

    assert response.headers["cache-control"] == (
        "no-store"
    )


@pytest.mark.parametrize(
    "origin",
    [
        None,
        "null",
        "https://untrusted.example.com",
    ],
)
def test_login_origin_protection(
    api_environment,
    origin,
):
    client, factory, _ = api_environment

    headers = (
        {} if origin is None
        else {"Origin": origin}
    )

    response = client.post(
        LOGIN,
        json={
            "email": EMAIL,
            "password": PASSWORD,
        },
        headers=headers,
    )

    assert response.status_code == 403

    with factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(AuthSession)
        ) == 0


def test_current_user_restoration(api_environment):
    client, factory, _ = api_environment

    login_response = sign_in(client)

    for _ in range(3):
        response = client.get(ME)

        assert response.status_code == 200

        assert response.json() == (
            login_response.json()
        )

        assert "set-cookie" not in response.headers

        assert response.headers["cache-control"] == (
            "no-store"
        )

    with factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(AuthSession)
        ) == 1

        assert db.scalar(
            select(func.count())
            .select_from(AuditLog)
        ) == 2


@pytest.mark.parametrize(
    "token",
    [
        None,
        "",
        "invalid-token",
        generate_session_token(),
        "a" * 64,
    ],
)
def test_invalid_session(
    api_environment,
    token,
):
    client, _, _ = api_environment

    headers = (
        {} if token is None
        else {"Cookie": f"{COOKIE}={token}"}
    )

    response = client.get(
        ME,
        headers=headers,
    )

    assert response.status_code == 401

    assert response.json() == {
        "detail": "Invalid or expired session",
    }

    assert response.headers["cache-control"] == (
        "no-store"
    )


def test_expired_session(
    api_environment,
    monkeypatch,
):
    client, factory, _ = api_environment

    sign_in(client)

    with factory() as db:
        session = db.scalar(
            select(AuthSession)
        )

        expiration = session.expires_at

    monkeypatch.setattr(
        "app.services.authentication.utc_now",
        lambda: expiration,
    )

    assert client.get(ME).status_code == 401

    response = client.post(
        LOGOUT,
        headers=HEADERS,
    )

    assert response.status_code == 204

    assert client.cookies.get(COOKIE) is None

    with factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(
                AuditLog.action == "AUTH_LOGOUT"
            )
        ) == 0


def test_inactive_analyst(api_environment):
    client, factory, analyst_id = api_environment

    sign_in(client)

    with factory() as db:
        with db.begin():
            user = db.get(User, analyst_id)
            user.is_active = False

    assert client.get(ME).status_code == 401

    response = client.post(
        LOGIN,
        json={
            "email": EMAIL,
            "password": PASSWORD,
        },
        headers=HEADERS,
    )

    assert response.status_code == 401


def test_logout_lifecycle(api_environment):
    client, factory, analyst_id = api_environment

    sign_in(client)

    token = client.cookies.get(COOKIE)

    response = client.post(
        LOGOUT,
        headers=HEADERS,
    )

    assert response.status_code == 204
    assert response.content == b""

    cookie = parse_cookie(response)

    assert cookie.value == ""
    assert cookie["max-age"] == "0"
    assert cookie["path"] == "/api"
    assert cookie["httponly"]

    assert client.cookies.get(COOKIE) is None

    assert client.get(ME).status_code == 401

    replay_headers = {
        "Cookie": f"{COOKIE}={token}",
    }

    assert client.get(
        ME,
        headers=replay_headers,
    ).status_code == 401

    response = client.post(
        LOGOUT,
        headers={
            **HEADERS,
            **replay_headers,
        },
    )

    assert response.status_code == 204

    with factory() as db:
        session = db.scalar(
            select(AuthSession)
        )

        assert session.revoked_at is not None
        assert session.revocation_reason == "logout"

        audits = db.scalars(
            select(AuditLog).where(
                AuditLog.action == "AUTH_LOGOUT"
            )
        ).all()

        assert len(audits) == 1
        assert audits[0].user_id == analyst_id


def test_logout_origin_protection(api_environment):
    client, _, _ = api_environment

    sign_in(client)

    response = client.post(LOGOUT)

    assert response.status_code == 403

    response = client.post(
        LOGOUT,
        headers={
            "Origin": "https://untrusted.example.com",
        },
    )

    assert response.status_code == 403

    assert client.get(ME).status_code == 200


@pytest.mark.parametrize(
    "token",
    [
        None,
        "invalid-token",
        generate_session_token(),
    ],
)
def test_idempotent_logout(
    api_environment,
    token,
):
    client, factory, _ = api_environment

    headers = dict(HEADERS)

    if token is not None:
        headers["Cookie"] = f"{COOKIE}={token}"

    response = client.post(
        LOGOUT,
        headers=headers,
    )

    assert response.status_code == 204
    assert response.content == b""

    assert parse_cookie(response)["max-age"] == "0"

    with factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(
                AuditLog.action == "AUTH_LOGOUT"
            )
        ) == 0


def test_independent_sessions(api_environment):
    client, _, _ = api_environment

    sign_in(client)

    first_token = client.cookies.get(COOKIE)

    with TestClient(app) as second:
        sign_in(second)

        second_token = second.cookies.get(COOKIE)

        assert first_token != second_token

        assert client.post(
            LOGOUT,
            headers=HEADERS,
        ).status_code == 204

        assert second.get(ME).status_code == 200


def test_secure_cookie_configuration(
    api_environment,
    monkeypatch,
):
    _, _, _ = api_environment

    monkeypatch.setattr(
        cookie_module,
        "settings",
        replace(
            settings,
            auth_cookie_secure=True,
        ),
    )

    with TestClient(
        app,
        base_url="https://testserver",
    ) as client:

        response = sign_in(client)

        assert parse_cookie(response)["secure"]

        assert client.get(ME).status_code == 200

        response = client.post(
            LOGOUT,
            headers=HEADERS,
        )

        assert response.status_code == 204

        assert parse_cookie(response)["secure"]

        assert client.cookies.get(COOKIE) is None


def test_public_health_endpoint(api_environment):
    client, _, _ = api_environment

    response = client.get("/api/health")

    assert response.status_code == 200

    assert response.json()["status"] == "healthy"


def test_login_rate_limit(
    api_environment,
    monkeypatch,
):
    client, factory, _ = api_environment

    monkeypatch.setattr(
        rate_limit_module,
        "login_rate_limiter",
        rate_limit_module.SlidingWindowRateLimiter(
            max_attempts=3,
            window_seconds=60,
        ),
    )

    payload = {
        "email": EMAIL,
        "password": "incorrect-password",
    }

    for _ in range(3):
        response = client.post(
            LOGIN,
            json=payload,
            headers=HEADERS,
        )

        assert response.status_code == 401

    response = client.post(
        LOGIN,
        json={
            "email": EMAIL,
            "password": PASSWORD,
        },
        headers=HEADERS,
    )

    assert response.status_code == 429

    assert 1 <= int(
        response.headers["Retry-After"]
    ) <= 60

    assert response.headers[
        "Cache-Control"
    ] == "no-store"

    assert "set-cookie" not in response.headers

    with factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(AuthSession)
        ) == 0

        assert db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(
                AuditLog.action == "AUTH_LOGIN_FAILED"
            )
        ) == 3
