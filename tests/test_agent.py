from types import SimpleNamespace

import anyio
import httpx
import pytest
from fastapi.testclient import TestClient
from groq import APIConnectionError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.security import create_access_token
from app.db.models import Base, Diet, User
from app.db.session import get_db
from app.main import app
from app.services import agent


@pytest.fixture
def agent_client(monkeypatch: pytest.MonkeyPatch):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with factory() as session:
        user = User(diet=Diet.VEG, allergens=[], city="Pune")
        session.add(user)
        session.commit()
        user_id = user.id

    def override_get_db():
        session: Session = factory()
        try:
            yield session
        finally:
            session.close()

    monkeypatch.setattr(settings, "jwt_secret_key", "agent-test-secret-long-enough-for-hmac-12345")
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, create_access_token(user_id)
    app.dependency_overrides.clear()
    engine.dispose()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_authenticated_chat_returns_model_reply(agent_client, monkeypatch: pytest.MonkeyPatch) -> None:
    client, token = agent_client
    received: list[str] = []

    async def fake_send_message(message: str, bearer_token: str) -> str:
        received.extend([message, bearer_token])
        return "Hello! Welcome to Twiggy Genie."

    monkeypatch.setattr("app.api.routes.agent.send_message_with_tools", fake_send_message)
    response = client.post("/api/agent/chat", headers=_auth(token), json={"message": "Hello Genie!"})

    assert response.status_code == 200
    assert response.json() == {"reply": "Hello! Welcome to Twiggy Genie."}
    assert received == ["Hello Genie!", token]


@pytest.mark.parametrize("message", ["", "   ", "\n\t"])
def test_chat_rejects_empty_or_whitespace_message(agent_client, message: str) -> None:
    client, token = agent_client

    response = client.post("/api/agent/chat", headers=_auth(token), json={"message": message})

    assert response.status_code == 422


def test_chat_rejects_excessively_long_message(agent_client) -> None:
    client, token = agent_client

    response = client.post("/api/agent/chat", headers=_auth(token), json={"message": "x" * 4001})

    assert response.status_code == 422


def test_chat_requires_authentication(agent_client) -> None:
    client, _ = agent_client

    response = client.post("/api/agent/chat", json={"message": "Hello Genie!"})

    assert response.status_code == 401


def test_chat_rejects_invalid_authentication(agent_client) -> None:
    client, _ = agent_client

    response = client.post(
        "/api/agent/chat",
        headers=_auth("not-a-valid-jwt"),
        json={"message": "Hello Genie!"},
    )

    assert response.status_code == 401


def test_provider_failure_returns_safe_application_error(agent_client, monkeypatch: pytest.MonkeyPatch) -> None:
    client, token = agent_client

    async def failed_message(_message: str, _bearer_token: str) -> str:
        raise agent.AgentProviderError("Genie is temporarily unavailable")

    monkeypatch.setattr("app.api.routes.agent.send_message_with_tools", failed_message)
    response = client.post("/api/agent/chat", headers=_auth(token), json={"message": "Hello Genie!"})

    assert response.status_code == 502
    assert response.json() == {"detail": "Genie is temporarily unavailable"}


def test_groq_client_initializes_from_config(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, str] = {}

    class FakeGroqClient:
        def __init__(self, *, api_key: str):
            captured["api_key"] = api_key

    monkeypatch.setattr(settings, "groq_api_key", "test-only-groq-key")
    monkeypatch.setattr(agent, "AsyncGroq", FakeGroqClient)

    client = agent.create_groq_client()

    assert isinstance(client, FakeGroqClient)
    assert captured["api_key"] == "test-only-groq-key"


def test_service_sends_message_with_configured_model_and_closes_client(monkeypatch: pytest.MonkeyPatch) -> None:
    received: dict[str, object] = {}

    class FakeClient:
        def __init__(self):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create_completion))
            self.closed = False

        async def create_completion(self, *, model: str, messages: list[dict[str, str]]):
            received["model"] = model
            received["messages"] = messages
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Hi!"))])

        async def close(self):
            self.closed = True

    client = FakeClient()
    monkeypatch.setattr(agent, "create_groq_client", lambda: client)
    monkeypatch.setattr(settings, "groq_model", "test/model")

    reply = anyio.run(agent.send_message, "Hello Genie!")

    assert reply == "Hi!"
    assert received == {"model": "test/model", "messages": [{"role": "user", "content": "Hello Genie!"}]}
    assert client.closed is True


def test_groq_sdk_errors_are_sanitized(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeClient:
        def __init__(self):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.fail))

        async def fail(self, **_kwargs):
            request = httpx.Request("POST", "https://api.groq.com")
            raise APIConnectionError(message="sensitive provider details", request=request)

        async def close(self):
            return None

    monkeypatch.setattr(agent, "create_groq_client", FakeClient)

    with pytest.raises(agent.AgentProviderError) as error:
        anyio.run(agent.send_message, "Hello Genie!")

    assert str(error.value) == "Genie is temporarily unavailable"
    assert error.value.__cause__ is None


def test_missing_groq_configuration_is_reported_without_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "groq_api_key", None)

    with pytest.raises(agent.AgentConfigurationError, match="not configured"):
        agent.create_groq_client()
