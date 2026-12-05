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


# Authenticated dataset import tests.

from app.models import Account, ImportRun, ImportIssue
from app.services.imports.orchestration import (
    MAX_UPLOAD_BYTES,
)


IMPORT_URL = "/api/imports"

ACCOUNT_CSV = (
    b"account_id,hospital_name,city,state\n"
    b"H001,Example Hospital,Plano,TX\n"
)


def import_headers(filename="accounts.csv"):
    return {
        **HEADERS,
        "Content-Type": "text/csv",
        "X-Filename": filename,
    }


def authenticate_import_client(client, factory):
    # Use the isolated test database's existing analyst.
    from app.services.authentication import issue_session

    with factory() as db:
        with db.begin():
            user = db.scalar(
                select(User).where(
                    User.is_active.is_(True)
                )
            )

            issued = issue_session(
                db,
                user_id=user.id,
            )

    client.cookies.set(COOKIE, issued.token)


def test_import_requires_authentication(api_environment):
    client, _, _ = api_environment

    response = client.post(
        f"{IMPORT_URL}/accounts",
        headers=import_headers(),
        content=ACCOUNT_CSV,
    )

    assert response.status_code == 401


def test_import_history_requires_authentication(api_environment):
    client, _, _ = api_environment

    assert client.get(IMPORT_URL).status_code == 401

    assert client.get(
        f"{IMPORT_URL}/1/issues"
    ).status_code == 401


def test_import_success_and_repeat(api_environment):
    client, factory, _ = api_environment

    authenticate_import_client(client, factory)

    first = client.post(
        f"{IMPORT_URL}/accounts",
        headers=import_headers(),
        content=ACCOUNT_CSV,
    )

    assert first.status_code == 201
    assert first.json()["status"] == "completed"
    assert first.json()["inserted_rows"] == 1

    second = client.post(
        f"{IMPORT_URL}/accounts",
        headers=import_headers(),
        content=ACCOUNT_CSV,
    )

    assert second.status_code == 201
    assert second.json()["skipped_rows"] == 1
    assert second.json()["inserted_rows"] == 0

    history = client.get(IMPORT_URL)

    assert history.status_code == 200
    assert len(history.json()) == 2

    with factory() as db:
        assert db.scalar(
            select(func.count()).select_from(Account)
        ) == 1

        assert db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.action == "IMPORT_COMPLETED")
        ) == 2


def test_invalid_csv_import(api_environment):
    client, factory, _ = api_environment

    authenticate_import_client(client, factory)

    response = client.post(
        f"{IMPORT_URL}/accounts",
        headers=import_headers(),
        content=b"wrong,headers\n1,2\n",
    )

    assert response.status_code == 201
    assert response.json()["status"] == "failed"

    run_id = response.json()["id"]

    issues = client.get(
        f"{IMPORT_URL}/{run_id}/issues"
    )

    assert issues.status_code == 200
    assert issues.json()[0]["error_code"] == "INVALID_CSV"

    assert "source_payload" not in issues.json()[0]


def test_import_with_row_issues(api_environment):
    client, factory, _ = api_environment

    authenticate_import_client(client, factory)

    response = client.post(
        f"{IMPORT_URL}/accounts",
        headers=import_headers(),
        content=(
            ACCOUNT_CSV
            + b"H002,,Dallas,TX\n"
        ),
    )

    assert response.status_code == 201

    result = response.json()

    assert result["status"] == "completed_with_issues"
    assert result["inserted_rows"] == 1
    assert result["rejected_rows"] == 1
    assert result["total_rows"] == 2

    issues = client.get(
        f"{IMPORT_URL}/{result['id']}/issues"
    ).json()

    assert len(issues) == 1
    assert "source_payload" not in issues[0]


def test_import_origin_protection(api_environment):
    client, factory, _ = api_environment

    authenticate_import_client(client, factory)

    headers = import_headers()
    headers["Origin"] = "https://untrusted.example.com"

    response = client.post(
        f"{IMPORT_URL}/accounts",
        headers=headers,
        content=ACCOUNT_CSV,
    )

    assert response.status_code == 403


def test_import_size_limit(api_environment):
    client, factory, _ = api_environment

    authenticate_import_client(client, factory)

    response = client.post(
        f"{IMPORT_URL}/accounts",
        headers=import_headers(),
        content=b"x" * (MAX_UPLOAD_BYTES + 1),
    )

    assert response.status_code == 413


def test_import_content_type(api_environment):
    client, factory, _ = api_environment

    authenticate_import_client(client, factory)

    headers = import_headers()
    headers["Content-Type"] = "application/json"

    response = client.post(
        f"{IMPORT_URL}/accounts",
        headers=headers,
        content=ACCOUNT_CSV,
    )

    assert response.status_code == 415


def test_import_invalid_filename(api_environment):
    client, factory, _ = api_environment

    authenticate_import_client(client, factory)

    response = client.post(
        f"{IMPORT_URL}/accounts",
        headers=import_headers("accounts.exe"),
        content=ACCOUNT_CSV,
    )

    assert response.status_code == 400


def test_import_unknown_dataset(api_environment):
    client, factory, _ = api_environment

    authenticate_import_client(client, factory)

    response = client.post(
        f"{IMPORT_URL}/unknown",
        headers=import_headers(),
        content=ACCOUNT_CSV,
    )

    assert response.status_code == 422


def test_import_unknown_run(api_environment):
    client, factory, _ = api_environment

    authenticate_import_client(client, factory)

    response = client.get(
        f"{IMPORT_URL}/999999/issues"
    )

    assert response.status_code == 404


def test_import_pagination_validation(api_environment):
    client, factory, _ = api_environment

    authenticate_import_client(client, factory)

    assert client.get(
        f"{IMPORT_URL}?limit=101"
    ).status_code == 422

    assert client.get(
        f"{IMPORT_URL}?offset=-1"
    ).status_code == 422


def test_import_unexpected_failure_rollback(
    api_environment,
    monkeypatch,
):
    client, factory, _ = api_environment

    authenticate_import_client(client, factory)

    from app.core.enums import DatasetType
    from app.services.imports import orchestration
    from app.services.imports.accounts import import_account

    def failing_importer(db, *, row, import_run_id):
        if row.values["account_id"] == "H002":
            raise RuntimeError("Synthetic test failure")

        return import_account(
            db,
            row=row,
            import_run_id=import_run_id,
        )

    monkeypatch.setitem(
        orchestration.IMPORTERS,
        DatasetType.ACCOUNTS,
        failing_importer,
    )

    response = client.post(
        f"{IMPORT_URL}/accounts",
        headers=import_headers(),
        content=(
            ACCOUNT_CSV
            + b"H002,Second Hospital,Dallas,TX\n"
        ),
    )

    assert response.status_code == 201
    assert response.json()["status"] == "failed"

    with factory() as db:
        assert db.scalar(
            select(func.count()).select_from(Account)
        ) == 0

        assert db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.action == "IMPORT_FAILED")
        ) == 1


# Claims queue integration tests

QUEUE_URL = "/api/claims/queue"


@pytest.fixture
def populated_queue(api_environment):
    from datetime import date
    from app.models import Account, Claim

    client, factory, analyst_id = api_environment

    today = date.today()

    with factory.begin() as db:
        db.add(
            Account(
                account_id="QUEUE-H001",
                hospital_name="Example Regional Hospital",
                city="Plano",
                state="TX",
            )
        )

        db.flush()

        for number, status, amount, remaining in [
            ("000001", "New", 100000, -1),
            ("000002", "Appealed", 300000, 5),
            ("000003", "New", 200000, 5),
            ("000004", "Paid", 400000, None),
            ("000005", "Denied - Final", 500000, 1),
            ("000006", "New", 0, 1),
        ]:
            receipt = (
                today + timedelta(days=remaining - 180)
                if remaining is not None
                else None
            )

            db.add(
                Claim(
                    account_id="QUEUE-H001",
                    claim_number=number,
                    patient_ref="SYNTHETIC-PATIENT",
                    payer_name="Example Payer",
                    date_of_service=today - timedelta(days=365),
                    billed_amount_cents=amount,
                    expected_amount_cents=amount,
                    denial_date=today - timedelta(days=300),
                    denial_received_date=receipt,
                    denial_reason="Synthetic test denial",
                    source_status=status,
                    status=status,
                    source_created_at=utc_now(),
                )
            )

    sign_in(client)

    return client


def test_queue_requires_authentication(api_environment):
    client, _, _ = api_environment

    response = client.get(QUEUE_URL)

    assert response.status_code == 401


def test_authenticated_queue(populated_queue):
    response = populated_queue.get(QUEUE_URL)

    assert response.status_code == 200

    payload = response.json()

    assert payload["total"] == 4

    assert payload["summary"]["eligible_claims"] == 4

    assert (
        payload["summary"]["outstanding_amount_cents"]
        == 1000000
    )

    assert [
        item["claim_number"]
        for item in payload["items"]
    ] == [
        "000001",
        "000002",
        "000003",
        "000004",
    ]


def test_queue_excludes_unnecessary_patient_data(
    populated_queue,
):
    response = populated_queue.get(QUEUE_URL)

    assert response.status_code == 200

    for item in response.json()["items"]:
        assert "patient_ref" not in item
        assert "denial_reason" not in item

    assert "SYNTHETIC-PATIENT" not in response.text


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"search": "000002"}, 1),
        ({"search": "regional hospital"}, 4),
        ({"search": "example payer"}, 4),
        ({"search": "nonexistent"}, 0),
        ({"status": "Appealed"}, 1),
        ({"status": "Paid"}, 1),
        ({"deadline_bucket": "overdue"}, 1),
        ({"deadline_bucket": "unknown"}, 1),
        ({"deadline_bucket": "due_soon"}, 2),
        ({"account_id": "QUEUE-H001"}, 4),
        ({"account_id": "UNKNOWN"}, 0),
    ],
)
def test_queue_filters(
    populated_queue,
    params,
    expected,
):
    response = populated_queue.get(
        QUEUE_URL,
        params=params,
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["total"] == expected

    # Summary represents the entire eligible queue.
    assert payload["summary"]["eligible_claims"] == 4


def test_queue_pagination(populated_queue):
    first = populated_queue.get(
        QUEUE_URL,
        params={"limit": 2, "offset": 0},
    ).json()

    second = populated_queue.get(
        QUEUE_URL,
        params={"limit": 2, "offset": 2},
    ).json()

    assert first["total"] == 4
    assert second["total"] == 4

    assert len(first["items"]) == 2
    assert len(second["items"]) == 2

    first_ids = {
        item["claim_id"]
        for item in first["items"]
    }

    second_ids = {
        item["claim_id"]
        for item in second["items"]
    }

    assert first_ids.isdisjoint(second_ids)


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"deadline_bucket": "invalid"},
        {"status": "invalid"},
        {"search": "x" * 201},
    ],
)
def test_queue_invalid_query_parameters(
    populated_queue,
    params,
):
    response = populated_queue.get(
        QUEUE_URL,
        params=params,
    )

    assert response.status_code == 422


def test_queue_response_is_not_cached(populated_queue):
    response = populated_queue.get(QUEUE_URL)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"


# Claim detail integration tests

CLAIMS_URL = "/api/claims"


@pytest.fixture
def populated_claim_details(api_environment):
    from datetime import date
    from app.models import (
        Account,
        Claim,
        Payment,
        Activity,
        ClaimVersion,
        ActivityCorrection,
        ImportRun,
    )

    client, factory, analyst_id = api_environment
    now = utc_now()
    today = date.today()

    with factory.begin() as db:
        for account_id, hospital in [
            ("DETAIL-H001", "North Hospital"),
            ("DETAIL-H002", "South Hospital"),
        ]:
            db.add(Account(
                account_id=account_id,
                hospital_name=hospital,
                city="Plano",
                state="TX",
            ))

        db.flush()

        run = ImportRun(
            dataset_type="claims",
            filename="synthetic.csv",
            file_hash="a" * 64,
            imported_by=analyst_id,
        )

        db.add(run)
        db.flush()

        def create_claim(
            account_id,
            number,
            status,
            expected,
            receipt,
            payer="Example Payer",
        ):
            claim = Claim(
                account_id=account_id,
                claim_number=number,
                patient_ref="SYNTHETIC-DETAIL-PATIENT",
                payer_name=payer,
                date_of_service=today - timedelta(days=300),
                billed_amount_cents=expected + 50000,
                expected_amount_cents=expected,
                denial_date=today - timedelta(days=200),
                denial_received_date=receipt,
                denial_reason="Synthetic denial",
                source_status=status,
                status=status,
                source_created_at=now,
            )

            db.add(claim)
            db.flush()
            return claim

        primary = create_claim(
            "DETAIL-H001",
            "000123",
            "Appealed",
            100000,
            today - timedelta(days=175),
        )

        secondary = create_claim(
            "DETAIL-H002",
            "000123",
            "Denied - Final",
            200000,
            today - timedelta(days=150),
        )

        discrepancy = create_claim(
            "DETAIL-H001",
            "000124",
            "Paid",
            300000,
            None,
            payer=None,
        )

        inconsistent = create_claim(
            "DETAIL-H001",
            "000125",
            "New",
            50000,
            today - timedelta(days=210),
        )

        overpaid = create_claim(
            "DETAIL-H001",
            "000126",
            "Paid",
            10000,
            today - timedelta(days=150),
        )

        for claim, amount, reference, days in [
            (primary, 20000, "PAY-001", 10),
            (primary, 15000, "PAY-002", 5),
            (secondary, 5000, "PAY-003", 2),
            (overpaid, 15000, "PAY-004", 1),
        ]:
            db.add(Payment(
                claim_id=claim.id,
                payment_date=today - timedelta(days=days),
                amount_cents=amount,
                reference=reference,
                import_run_id=run.id,
            ))

        activity = Activity(
            claim_id=primary.id,
            activity_date=today,
            activity_type="Call",
            author_name="Test Analyst",
            user_id=analyst_id,
            note="Payer promised payment.",
        )

        db.add(activity)

        db.add(Activity(
            claim_id=secondary.id,
            activity_date=today,
            activity_type="Note",
            author_name="Test Analyst",
            user_id=analyst_id,
            note="Separate claim activity.",
        ))

        db.flush()

        db.add(ActivityCorrection(
            activity_id=activity.id,
            previous_values={
                "note": "Payer promised payment.",
            },
            corrected_values={
                "note": "Payment remains unconfirmed.",
            },
            reason="Clarified payer statement",
            corrected_by=analyst_id,
        ))

        db.add_all([
            ClaimVersion(
                claim_id=primary.id,
                source_created_at=now - timedelta(days=1),
                snapshot={"status": "New"},
                content_hash="b" * 64,
                import_run_id=run.id,
            ),
            ClaimVersion(
                claim_id=primary.id,
                source_created_at=now,
                snapshot={"status": "Appealed"},
                content_hash="c" * 64,
                import_run_id=run.id,
            ),
            ClaimVersion(
                claim_id=secondary.id,
                source_created_at=now,
                snapshot={"status": "Denied - Final"},
                content_hash="d" * 64,
                import_run_id=run.id,
            ),
        ])

        ids = {
            "primary": primary.id,
            "secondary": secondary.id,
            "discrepancy": discrepancy.id,
            "inconsistent": inconsistent.id,
            "overpaid": overpaid.id,
        }

    sign_in(client)

    return client, ids


@pytest.mark.parametrize("suffix", [
    "",
    "/1",
    "/1/payments",
    "/1/activities",
    "/1/versions",
])
def test_claim_detail_requires_authentication(
    api_environment,
    suffix,
):
    client, _, _ = api_environment

    assert client.get(
        CLAIMS_URL + suffix
    ).status_code == 401


def test_all_claims_includes_closed_claims(
    populated_claim_details,
):
    client, _ = populated_claim_details

    response = client.get(CLAIMS_URL)

    assert response.status_code == 200
    assert response.json()["total"] == 5

    statuses = {
        item["status"]
        for item in response.json()["items"]
    }

    assert "Denied - Final" in statuses
    assert "Paid" in statuses


def test_claim_lookup_preserves_composite_identity(
    populated_claim_details,
):
    client, _ = populated_claim_details

    response = client.get(
        CLAIMS_URL,
        params={"search": "000123"},
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["total"] == 2

    assert {
        item["account_id"]
        for item in payload["items"]
    } == {"DETAIL-H001", "DETAIL-H002"}

    assert len({
        item["claim_id"]
        for item in payload["items"]
    }) == 2


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"search": "north hospital"}, 4),
        ({"search": "south hospital"}, 1),
        ({"search": "example payer"}, 4),
        ({"search": "nonexistent"}, 0),
        ({"search": "%"}, 0),
        ({"status": "Denied - Final"}, 1),
        ({"status": "Paid"}, 2),
    ],
)
def test_claim_lookup_filters(
    populated_claim_details,
    params,
    expected,
):
    client, _ = populated_claim_details

    response = client.get(CLAIMS_URL, params=params)

    assert response.status_code == 200
    assert response.json()["total"] == expected


def test_claim_lookup_pagination(
    populated_claim_details,
):
    client, _ = populated_claim_details

    first = client.get(
        CLAIMS_URL,
        params={"limit": 2},
    ).json()

    second = client.get(
        CLAIMS_URL,
        params={"limit": 2, "offset": 2},
    ).json()

    assert first["total"] == second["total"] == 5
    assert len(first["items"]) == 2
    assert len(second["items"]) == 2

    assert {
        item["claim_id"] for item in first["items"]
    }.isdisjoint({
        item["claim_id"] for item in second["items"]
    })


def test_claim_lookup_minimizes_patient_data(
    populated_claim_details,
):
    client, _ = populated_claim_details

    response = client.get(CLAIMS_URL)

    assert response.status_code == 200
    assert "SYNTHETIC-DETAIL-PATIENT" not in response.text

    for item in response.json()["items"]:
        assert "patient_ref" not in item
        assert "denial_reason" not in item


def test_claim_detail_financial_accuracy(
    populated_claim_details,
):
    client, ids = populated_claim_details

    response = client.get(
        f"{CLAIMS_URL}/{ids['primary']}"
    )

    assert response.status_code == 200

    payload = response.json()
    financial = payload["financial"]

    assert payload["claim_id"] == ids["primary"]
    assert payload["status"] == "Appealed"
    assert financial["expected_amount_cents"] == 100000
    assert financial["recovered_amount_cents"] == 35000
    assert financial["outstanding_amount_cents"] == 65000
    assert financial["payment_count"] == 2
    assert payload["activity_count"] == 1
    assert payload["version_count"] == 2

    assert payload["appeal_deadline"] is not None
    assert payload["deadline_requires_review"] is False

    assert response.headers["cache-control"] == "no-store"


def test_closed_claim_remains_accessible(
    populated_claim_details,
):
    client, ids = populated_claim_details

    response = client.get(
        f"{CLAIMS_URL}/{ids['secondary']}"
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["is_finally_denied"] is True
    assert payload["financial"]["recovered_amount_cents"] == 5000


def test_paid_status_does_not_create_recovery(
    populated_claim_details,
):
    client, ids = populated_claim_details

    response = client.get(
        f"{CLAIMS_URL}/{ids['discrepancy']}"
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["financial"]["recovered_amount_cents"] == 0
    assert payload["financial"]["outstanding_amount_cents"] == 300000

    assert {
        "MISSING_PAYER",
        "UNKNOWN_APPEAL_DEADLINE",
        "PAID_STATUS_DISCREPANCY",
    }.issubset(payload["warnings"])

    assert payload["appeal_deadline"] is None
    assert payload["deadline_requires_review"] is True


def test_inconsistent_denial_dates_require_review(
    populated_claim_details,
):
    client, ids = populated_claim_details

    response = client.get(
        f"{CLAIMS_URL}/{ids['inconsistent']}"
    )

    assert response.status_code == 200

    payload = response.json()

    assert "INCONSISTENT_DENIAL_DATES" in payload["warnings"]
    assert payload["appeal_deadline"] is None
    assert payload["days_remaining"] is None
    assert payload["deadline_requires_review"] is True


def test_claim_detail_overpayment(
    populated_claim_details,
):
    client, ids = populated_claim_details

    response = client.get(
        f"{CLAIMS_URL}/{ids['overpaid']}"
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["financial"]["recovered_amount_cents"] == 15000
    assert payload["financial"]["outstanding_amount_cents"] == 0
    assert payload["financial"]["overpayment_amount_cents"] == 5000
    assert "OVERPAYMENT" in payload["warnings"]


def test_payment_history_isolated_and_ordered(
    populated_claim_details,
):
    client, ids = populated_claim_details

    response = client.get(
        f"{CLAIMS_URL}/{ids['primary']}/payments"
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["total"] == 2

    assert [
        item["amount_cents"]
        for item in payload["items"]
    ] == [15000, 20000]


def test_payment_history_pagination(
    populated_claim_details,
):
    client, ids = populated_claim_details

    url = f"{CLAIMS_URL}/{ids['primary']}/payments"

    first = client.get(
        url, params={"limit": 1}
    ).json()

    second = client.get(
        url, params={"limit": 1, "offset": 1}
    ).json()

    assert first["total"] == second["total"] == 2
    assert len(first["items"]) == len(second["items"]) == 1

    assert first["items"][0]["id"] != second["items"][0]["id"]


def test_activity_history_preserves_original(
    populated_claim_details,
):
    client, ids = populated_claim_details

    response = client.get(
        f"{CLAIMS_URL}/{ids['primary']}/activities"
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["total"] == 1

    activity = payload["items"][0]

    assert activity["note"] == "Payer promised payment."
    assert len(activity["corrections"]) == 1

    correction = activity["corrections"][0]

    assert correction["previous_values"]["note"] == (
        "Payer promised payment."
    )

    assert correction["corrected_values"]["note"] == (
        "Payment remains unconfirmed."
    )

    assert "Separate claim activity." not in response.text


def test_claim_version_history(
    populated_claim_details,
):
    client, ids = populated_claim_details

    response = client.get(
        f"{CLAIMS_URL}/{ids['primary']}/versions"
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["total"] == 2

    current, previous = payload["items"]

    assert current["is_current"] is True
    assert previous["is_current"] is False

    assert current["snapshot"]["status"] == "Appealed"
    assert previous["snapshot"]["status"] == "New"


@pytest.mark.parametrize(
    "suffix",
    ["/payments", "/activities", "/versions"],
)
def test_empty_claim_history(
    populated_claim_details,
    suffix,
):
    client, ids = populated_claim_details

    response = client.get(
        f"{CLAIMS_URL}/{ids['discrepancy']}{suffix}"
    )

    assert response.status_code == 200
    assert response.json()["total"] == 0
    assert response.json()["items"] == []


@pytest.mark.parametrize(
    "suffix",
    ["", "/payments", "/activities", "/versions"],
)
def test_missing_claim_returns_404(
    populated_claim_details,
    suffix,
):
    client, _ = populated_claim_details

    response = client.get(
        f"{CLAIMS_URL}/999999999{suffix}"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Claim not found"


@pytest.mark.parametrize(
    "suffix",
    ["/0", "/-1", "/invalid", "/0/payments"],
)
def test_invalid_claim_identifier(
    populated_claim_details,
    suffix,
):
    client, _ = populated_claim_details

    assert client.get(
        CLAIMS_URL + suffix
    ).status_code == 422


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"status": "invalid"},
        {"search": "x" * 201},
    ],
)
def test_claim_lookup_invalid_parameters(
    populated_claim_details,
    params,
):
    client, _ = populated_claim_details

    response = client.get(CLAIMS_URL, params=params)

    assert response.status_code == 422


@pytest.mark.parametrize(
    "suffix",
    ["/payments", "/activities", "/versions"],
)
@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 101}, {"offset": -1}],
)
def test_claim_history_invalid_pagination(
    populated_claim_details,
    suffix,
    params,
):
    client, ids = populated_claim_details

    response = client.get(
        f"{CLAIMS_URL}/{ids['primary']}{suffix}",
        params=params,
    )

    assert response.status_code == 422
