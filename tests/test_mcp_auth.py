from datetime import datetime, timedelta, timezone
from uuid import uuid4

import anyio
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import get_db
from app.core.config import settings
from app.core.security import create_access_token
from app.db.models import Base, Diet, User
from app.main import app
from app.mcp.auth import MCPBearerAuthMiddleware, get_current_mcp_user_id


TEST_SECRET = "mcp-auth-test-secret-that-is-long-enough-123456"


@pytest.fixture
def mcp_auth_client(monkeypatch: pytest.MonkeyPatch):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with factory() as session:
        first = User(diet=Diet.VEG, allergens=[], city="Pune")
        second = User(diet=Diet.JAIN, allergens=[], city="Mumbai")
        session.add_all([first, second])
        session.commit()
        first_id, second_id = first.id, second.id

    def override_get_db():
        session: Session = factory()
        try:
            yield session
        finally:
            session.close()

    monkeypatch.setattr(settings, "jwt_secret_key", TEST_SECRET)
    monkeypatch.setattr("app.mcp.auth.SessionLocal", factory)
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, factory, first_id, second_id
    app.dependency_overrides.clear()
    engine.dispose()


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_mcp_rejects_missing_and_malformed_bearer_headers(mcp_auth_client) -> None:
    client, _, _, _ = mcp_auth_client

    assert client.get("/mcp").status_code == 401
    assert client.get("/mcp", headers={"Authorization": "Bearer"}).status_code == 401
    assert client.get("/mcp", headers={"Authorization": "Basic abc"}).status_code == 401
    assert client.get("/mcp", headers={"Authorization": "Bearer one two"}).status_code == 401


def test_mcp_rejects_invalid_expired_and_unknown_user_tokens(mcp_auth_client) -> None:
    client, _, _, _ = mcp_auth_client
    invalid = "not-a-jwt"
    expired = jwt.encode(
        {"sub": str(uuid4()), "iat": datetime.now(timezone.utc) - timedelta(hours=1),
         "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        TEST_SECRET,
        algorithm="HS256",
    )
    unknown_user = create_access_token(uuid4())

    assert client.get("/mcp", headers=_headers(invalid)).status_code == 401
    assert client.get("/mcp", headers=_headers(expired)).status_code == 401
    assert client.get("/mcp", headers=_headers(unknown_user)).status_code == 401


def test_mcp_accepts_existing_jwt_and_rest_auth_still_works(mcp_auth_client) -> None:
    client, _, first_id, _ = mcp_auth_client
    token = create_access_token(first_id)

    # GET without the protocol's Accept/initialization headers may receive an
    # MCP protocol error, but authentication must allow it past the 401 gate.
    assert client.get("/mcp", headers=_headers(token)).status_code != 401
    profile = client.get("/api/auth/me", headers=_headers(token))
    assert profile.status_code == 200
    assert profile.json()["id"] == str(first_id)


def test_mcp_auth_context_is_isolated_between_simultaneous_users(mcp_auth_client) -> None:
    _, _, first_id, second_id = mcp_auth_client
    observed: dict[str, object] = {}

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(_message):
        return None

    async def inner_app(_scope, _receive, _send):
        first_read = get_current_mcp_user_id()
        await anyio.sleep(0.01)
        second_read = get_current_mcp_user_id()
        observed[str(first_read)] = second_read

    middleware = MCPBearerAuthMiddleware(inner_app)

    async def authenticated_call(user_id):
        token = create_access_token(user_id)
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/mcp",
            "headers": [(b"authorization", f"Bearer {token}".encode("ascii"))],
        }
        await middleware(scope, receive, send)

    async def run_calls():
        async with anyio.create_task_group() as task_group:
            task_group.start_soon(authenticated_call, first_id)
            task_group.start_soon(authenticated_call, second_id)

    anyio.run(run_calls)

    assert observed == {str(first_id): first_id, str(second_id): second_id}
    with pytest.raises(RuntimeError, match="No authenticated MCP user"):
        get_current_mcp_user_id()
