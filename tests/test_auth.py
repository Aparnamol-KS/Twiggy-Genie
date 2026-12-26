from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from pwdlib import PasswordHash

from app.core.config import settings
from app.db.models import Base, Diet, User
from app.db.session import get_db
from app.main import app
from app.api.routes.eval import DEMO_DELIVERY_COORDINATES


TEST_SECRET = "test-secret-key-long-enough-for-hmac-sha256-12345"
PASSWORD_HASHER = PasswordHash.recommended()


@pytest.fixture
def auth_client(monkeypatch: pytest.MonkeyPatch):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        session: Session = test_session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr(settings, "jwt_secret_key", TEST_SECRET)
    monkeypatch.setattr(settings, "jwt_access_token_expire_minutes", 30)
    monkeypatch.setattr(settings, "evaluation_preflight_secret", "evaluation-preflight-test-secret")
    with TestClient(app) as client:
        yield client, test_session_factory
    app.dependency_overrides.clear()
    engine.dispose()


def registration_payload(email: str = "person@example.com") -> dict:
    return {
        "name": "Test Person",
        "email": email,
        "password": "correct-horse-battery-staple",
        "city": "Pune",
        "address": "1 Example Road",
        "diet": "veg",
        "allergens": ["peanut"],
        "budget": 600,
    }


def evaluator_payload(diet: str = "veg") -> dict:
    return {"diet": diet, "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}


def test_registration_hashes_password_and_returns_safe_profile(auth_client) -> None:
    client, session_factory = auth_client

    response = client.post("/api/auth/register", json=registration_payload())

    assert response.status_code == 201
    body = response.json()
    assert body["user"]["email"] == "person@example.com"
    assert body["user"]["city"] == "Pune"
    assert "password_hash" not in body["user"]
    assert body["access_token"]
    with session_factory() as session:
        user = session.scalar(select(User).where(User.email == "person@example.com"))
        assert user is not None
        assert user.password_hash is not None
        assert user.password_hash.startswith("$argon2id$")
        assert user.password_hash != registration_payload()["password"]
        assert PASSWORD_HASHER.verify(registration_payload()["password"], user.password_hash)


def test_duplicate_registration_returns_conflict(auth_client) -> None:
    client, _ = auth_client
    client.post("/api/auth/register", json=registration_payload())

    response = client.post("/api/auth/register", json=registration_payload())

    assert response.status_code == 409


def test_login_succeeds_and_invalid_credentials_fail(auth_client) -> None:
    client, _ = auth_client
    client.post("/api/auth/register", json=registration_payload())

    valid = client.post(
        "/api/auth/login",
        json={"email": "person@example.com", "password": "correct-horse-battery-staple"},
    )
    invalid = client.post(
        "/api/auth/login",
        json={"email": "person@example.com", "password": "wrong-password"},
    )
    missing = client.post(
        "/api/auth/login",
        json={"email": "unknown@example.com", "password": "wrong-password"},
    )

    assert valid.status_code == 200
    assert valid.json()["access_token"]
    assert invalid.status_code == 401
    assert missing.status_code == 401


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
def test_evaluator_token_creates_a_fresh_user_and_authenticates_as_them(auth_client, diet: str) -> None:
    client, session_factory = auth_client

    response = client.post("/api/eval/token", json=evaluator_payload(diet))

    assert response.status_code == 200
    assert set(response.json()) == {"token"}
    profile = client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {response.json()['token']}"}
    )
    assert profile.status_code == 200
    assert profile.json()["diet"] == diet
    assert profile.json()["email"] is None
    assert profile.json()["name"] is None
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(User)) == 1
        user = session.scalar(select(User))
        assert user is not None
        assert user.address is None
        assert user.password_hash is None
        assert float(user.delivery_latitude) == DEMO_DELIVERY_COORDINATES["bengaluru"][0]


@pytest.mark.parametrize("city", ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"])
def test_evaluator_city_coordinates_are_deterministic(auth_client, city: str) -> None:
    client, session_factory = auth_client
    payload = evaluator_payload()
    payload["city"] = city
    first = client.post("/api/eval/token", json=payload)
    second = client.post("/api/eval/token", json=payload)
    assert first.status_code == second.status_code == 200
    assert set(first.json()) == {"token"}
    with session_factory() as session:
        users = session.scalars(select(User).order_by(User.created_at, User.id)).all()
        expected = DEMO_DELIVERY_COORDINATES[city.casefold()]
        assert len(users) == 2
        assert [(float(user.delivery_latitude), float(user.delivery_longitude)) for user in users] == [expected, expected]


@pytest.mark.parametrize(
    "payload",
    [
        {"diet": "omnivore", "allergens": [], "city": "Pune", "budget": 500},
        {"diet": "veg", "allergens": "peanut", "city": "Pune", "budget": 500},
        {"diet": "veg", "allergens": [], "city": "", "budget": 500},
        {"diet": "veg", "allergens": [], "city": "Pune", "budget": -1},
    ],
)
def test_invalid_evaluator_profile_is_rejected_without_creating_user(auth_client, payload: dict) -> None:
    client, session_factory = auth_client

    response = client.post("/api/eval/token", json=payload)

    assert response.status_code == 422
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(User)) == 0


@pytest.mark.parametrize(
    "authorization",
    [None, "Bearer not-a-jwt"],
)
def test_missing_and_invalid_tokens_are_rejected(auth_client, authorization: str | None) -> None:
    client, _ = auth_client
    headers = {} if authorization is None else {"Authorization": authorization}

    response = client.get("/api/auth/me", headers=headers)

    assert response.status_code == 401


def test_expired_token_is_rejected(auth_client) -> None:
    client, _ = auth_client
    expired = jwt.encode(
        {"sub": str(uuid4()), "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        TEST_SECRET,
        algorithm="HS256",
    )

    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"})

    assert response.status_code == 401


def test_nonexistent_or_deleted_user_token_is_rejected(auth_client) -> None:
    client, session_factory = auth_client
    response = client.post("/api/eval/token", json=evaluator_payload())
    token = response.json()["token"]
    with session_factory() as session:
        user = session.scalar(select(User))
        assert user is not None
        session.delete(user)
        session.commit()

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert me.status_code == 401


def test_profile_retrieval_update_and_validation(auth_client) -> None:
    client, _ = auth_client
    registration = client.post("/api/auth/register", json=registration_payload())
    token = registration.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    before = client.get("/api/auth/me", headers=headers)
    updated = client.patch(
        "/api/auth/me",
        headers=headers,
        json={"name": "Updated Name", "diet": "jain", "allergens": ["sesame"], "budget": 750},
    )
    invalid = client.patch("/api/auth/me", headers=headers, json={"city": None})
    forbidden = client.patch("/api/auth/me", headers=headers, json={"email": "other@example.com"})

    assert before.status_code == 200
    assert before.json()["name"] == "Test Person"
    assert updated.status_code == 200
    assert updated.json()["name"] == "Updated Name"
    assert updated.json()["diet"] == "jain"
    assert updated.json()["allergens"] == ["sesame"]
    assert updated.json()["budget"] == 750
    assert invalid.status_code == 422
    assert forbidden.status_code == 422


def test_one_users_token_only_returns_that_users_profile(auth_client) -> None:
    client, _ = auth_client
    first = client.post("/api/eval/token", json=evaluator_payload("veg")).json()["token"]
    second_payload = evaluator_payload("nonveg")
    second_payload["city"] = "Mumbai"
    second = client.post("/api/eval/token", json=second_payload).json()["token"]

    first_profile = client.get("/api/auth/me", headers={"Authorization": f"Bearer {first}"}).json()
    second_profile = client.get("/api/auth/me", headers={"Authorization": f"Bearer {second}"}).json()

    assert first_profile["id"] != second_profile["id"]
    assert first_profile["diet"] == "veg"
    assert first_profile["city"] == "Bengaluru"
    assert second_profile["diet"] == "nonveg"
    assert second_profile["city"] == "Mumbai"


def test_database_identity_preflight_uses_read_only_connected_session(auth_client, monkeypatch):
    client, _ = auth_client
    calls = []

    class Result:
        def mappings(self):
            return self

        def one(self):
            return {"database_name": "twiggy_eval", "cluster_identifier": "cluster-test-01"}

    def execute(_session, statement, *args, **kwargs):
        calls.append(str(statement))
        return Result()

    monkeypatch.setattr(Session, "execute", execute)
    response = client.get(
        "/api/eval/database-identity",
        headers={"X-Evaluation-Preflight-Secret": "evaluation-preflight-test-secret"},
    )

    assert response.status_code == 200
    assert set(response.json()) == {"identity_fingerprint"}
    assert len(response.json()["identity_fingerprint"]) == 64
    assert len(calls) == 1
    assert calls[0].lstrip().upper().startswith("SELECT")
    assert not any(word in calls[0].upper() for word in ("INSERT", "UPDATE", "DELETE", "CREATE", "DROP"))


@pytest.mark.parametrize("header,status", [(None, 401), ("wrong-secret", 401)])
def test_database_identity_rejects_unauthenticated_or_invalid_secret(auth_client, header, status, monkeypatch):
    client, _ = auth_client
    calls = []

    def execute(*args, **kwargs):
        calls.append(args)
        raise AssertionError("database query must not run without valid preflight authentication")

    monkeypatch.setattr(Session, "execute", execute)
    headers = {} if header is None else {"X-Evaluation-Preflight-Secret": header}
    response = client.get("/api/eval/database-identity", headers=headers)

    assert response.status_code == status
    assert "evaluation-preflight-test-secret" not in response.text
    assert calls == []


def test_database_identity_fails_closed_when_api_secret_missing(auth_client, monkeypatch):
    client, _ = auth_client
    monkeypatch.setattr(settings, "evaluation_preflight_secret", None)
    response = client.get(
        "/api/eval/database-identity",
        headers={"X-Evaluation-Preflight-Secret": "evaluation-preflight-test-secret"},
    )

    assert response.status_code == 503
    assert "evaluation-preflight-test-secret" not in response.text


def test_database_identity_query_failure_is_sanitized(auth_client, monkeypatch):
    client, _ = auth_client

    def execute(*args, **kwargs):
        raise RuntimeError("postgresql://user:private@host/database")

    monkeypatch.setattr(Session, "execute", execute)
    response = client.get(
        "/api/eval/database-identity",
        headers={"X-Evaluation-Preflight-Secret": "evaluation-preflight-test-secret"},
    )

    assert response.status_code == 503
    assert "private" not in response.text
    assert "postgresql://" not in response.text
