from types import SimpleNamespace
from uuid import UUID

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
from app.db.models import Base, Conversation, ConversationMessage, Diet, User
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
        user = User(diet=Diet.VEG, allergens=["peanut"], city="Pune", default_budget=400)
        session.add(user)
        session.commit()
        user_id = user.id
        other = User(diet=Diet.VEG, allergens=[], city="Pune")
        session.add(other)
        session.commit()
        other_id = other.id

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


@pytest.fixture
def conversation_client(monkeypatch: pytest.MonkeyPatch):
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with factory() as session:
        users = [User(diet=Diet.VEG, allergens=[], city="Pune") for _ in range(2)]
        session.add_all(users)
        session.commit()
        ids = [user.id for user in users]
    def override_get_db():
        session: Session = factory()
        try:
            yield session
        finally:
            session.close()
    monkeypatch.setattr(settings, "jwt_secret_key", "agent-test-secret-long-enough-for-hmac-12345")
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, create_access_token(ids[0]), create_access_token(ids[1]), factory
    app.dependency_overrides.clear()
    engine.dispose()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_authenticated_chat_returns_model_reply(agent_client, monkeypatch: pytest.MonkeyPatch) -> None:
    client, token = agent_client
    received: dict[str, object] = {}

    async def fake_send_message(message: str, bearer_token: str, *, profile=None) -> str:
        received.update(message=message, bearer_token=bearer_token, profile=profile)
        return "Hello! Welcome to Twiggy Genie."

    monkeypatch.setattr("app.api.routes.agent.send_message_with_tools", fake_send_message)
    response = client.post("/api/agent/chat", headers=_auth(token), json={"message": "Hello Genie!"})

    assert response.status_code == 200
    assert response.json() == {"reply": "Hello! Welcome to Twiggy Genie."}
    assert received == {
        "message": "Hello Genie!",
        "bearer_token": token,
        "profile": {"city": "Pune", "diet": "veg", "allergens": ["peanut"], "default_budget": 400.0},
    }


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

    async def failed_message(_message: str, _bearer_token: str, **_kwargs) -> str:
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


def test_conversation_lifecycle_is_user_scoped_and_does_not_call_agent(conversation_client, monkeypatch):
    client, token, other_token, factory = conversation_client
    def forbidden(*_args, **_kwargs):
        pytest.fail("Groq/MCP must not be called")
    monkeypatch.setattr("app.api.routes.agent.send_message_with_tools", forbidden)
    created = client.post("/api/agent/conversations", headers=_auth(token))
    assert created.status_code == 201
    conversation_id = created.json()["id"]
    assert created.json()["message_count"] == 0
    assert [item["id"] for item in client.get("/api/agent/conversations", headers=_auth(token)).json()["items"]] == [conversation_id]
    assert client.get("/api/agent/conversations", headers=_auth(other_token)).json()["items"] == []
    first = client.post(f"/api/agent/conversations/{conversation_id}/messages", headers=_auth(token), json={"content": "first"})
    second = client.post(f"/api/agent/conversations/{conversation_id}/messages", headers=_auth(token), json={"content": "second"})
    assert first.json()["sequence"] == 1
    assert second.json()["sequence"] == 2
    detail = client.get(f"/api/agent/conversations/{conversation_id}", headers=_auth(token)).json()
    assert [m["content"] for m in detail["messages"]] == ["first", "second"]
    for method, url, kwargs in [("get", f"/api/agent/conversations/{conversation_id}", {}), ("post", f"/api/agent/conversations/{conversation_id}/messages", {"json": {"content": "no"}}), ("delete", f"/api/agent/conversations/{conversation_id}", {})]:
        assert getattr(client, method)(url, headers=_auth(other_token), **kwargs).status_code == 404
    assert client.delete(f"/api/agent/conversations/{conversation_id}", headers=_auth(token)).status_code == 204
    with factory() as session:
        assert session.query(ConversationMessage).filter_by(conversation_id=UUID(conversation_id)).count() == 0
        assert session.get(Conversation, UUID(conversation_id)) is None


@pytest.mark.parametrize("content", ["", "  \n", "x" * 4001])
def test_conversation_message_validation(conversation_client, content):
    client, token, _, _ = conversation_client
    conversation_id = client.post("/api/agent/conversations", headers=_auth(token)).json()["id"]
    assert client.post(f"/api/agent/conversations/{conversation_id}/messages", headers=_auth(token), json={"content": content}).status_code == 422


@pytest.mark.parametrize("method,path,kwargs", [("post", "/api/agent/conversations", {}), ("get", "/api/agent/conversations", {}), ("get", "/api/agent/conversations/not-a-uuid", {}), ("delete", "/api/agent/conversations/not-a-uuid", {})])
def test_conversation_routes_require_authentication(conversation_client, method, path, kwargs):
    client, *_ = conversation_client
    assert getattr(client, method)(path, **kwargs).status_code == 401


def test_conversation_chat_loads_history_and_persists_turn(conversation_client, monkeypatch):
    client, token, _, factory = conversation_client
    cid = client.post("/api/agent/conversations", headers=_auth(token)).json()["id"]
    client.post(f"/api/agent/conversations/{cid}/messages", headers=_auth(token), json={"content": "Earlier"})
    received = {}
    async def fake(message, jwt, *, history, activity, profile=None):
        received.update(message=message, jwt=jwt, history=history, profile=profile)
        activity.append({"role": "assistant", "content": "tool step", "tool_calls": [{"id": "c1"}]})
        activity.append({"role": "tool", "content": "result", "tool_call_id": "c1", "tool_name": "get_menu", "tool_result_metadata": {"is_error": False}})
        return "Answer"
    monkeypatch.setattr("app.api.routes.agent.send_message_with_tools", fake)
    response = client.post("/api/agent/chat", headers=_auth(token), json={"message": "Now", "conversation_id": cid})
    assert response.status_code == 200 and response.json() == {"reply": "Answer"}
    assert received["history"] == [{"role": "user", "content": "Earlier"}]
    assert received["profile"]["city"] == "Pune"
    with factory() as session:
        messages = session.query(ConversationMessage).filter_by(conversation_id=UUID(cid)).order_by(ConversationMessage.sequence).all()
        assert [m.role for m in messages] == ["user", "user", "assistant", "tool", "assistant"]
        assert [m.sequence for m in messages] == [1, 2, 3, 4, 5]
        assert messages[2].tool_calls and messages[3].tool_name == "get_menu"


def test_conversation_chat_rejects_other_owner_and_keeps_failed_user_turn(conversation_client, monkeypatch):
    client, token, other_token, factory = conversation_client
    cid = client.post("/api/agent/conversations", headers=_auth(other_token)).json()["id"]
    denied = client.post("/api/agent/chat", headers=_auth(token), json={"message": "secret", "conversation_id": cid})
    assert denied.status_code == 404
    async def fail(*args, **kwargs):
        raise agent.AgentProviderError("Genie is temporarily unavailable")
    monkeypatch.setattr("app.api.routes.agent.send_message_with_tools", fail)
    failed = client.post("/api/agent/chat", headers=_auth(other_token), json={"message": "Keep this", "conversation_id": cid})
    assert failed.status_code == 502
    with factory() as session:
        rows = session.query(ConversationMessage).filter_by(conversation_id=UUID(cid)).all()
        assert [(row.role, row.content) for row in rows] == [("user", "Keep this")]


def test_conversation_summary_threshold_bounds_context_and_preserves_messages(conversation_client, monkeypatch):
    client, token, _, factory = conversation_client
    cid = client.post("/api/agent/conversations", headers=_auth(token)).json()["id"]
    with factory() as session:
        row = session.get(Conversation, UUID(cid))
        for n in range(1, 30):
            session.add(ConversationMessage(conversation_id=row.id, sequence=n, role="user", content=f"old-{n}"))
        session.commit()
    monkeypatch.setattr(settings, "conversation_summary_threshold", 30)
    monkeypatch.setattr(settings, "conversation_recent_message_limit", 20)
    summarized = {}
    async def fake_summary(existing, messages):
        summarized.update(existing=existing, messages=messages)
        return "Earlier context includes old preferences."
    received = {}
    async def fake_chat(message, jwt, *, history, activity, summary=None, profile=None):
        received.update(message=message, history=history, summary=summary)
        return "Answer"
    monkeypatch.setattr("app.api.routes.agent.summarize_conversation", fake_summary)
    monkeypatch.setattr("app.api.routes.agent.send_message_with_tools", fake_chat)
    response = client.post("/api/agent/chat", headers=_auth(token), json={"message": "latest", "conversation_id": cid})
    assert response.status_code == 200
    assert summarized["existing"] is None
    assert [m["content"] for m in summarized["messages"]] == [f"old-{n}" for n in range(1, 11)]
    assert received["summary"] == "Earlier context includes old preferences."
    assert len(received["history"]) == 19
    assert received["history"][0]["content"] == "old-11"
    assert received["message"] == "latest"
    with factory() as session:
        row = session.get(Conversation, UUID(cid))
        originals = session.query(ConversationMessage).filter_by(conversation_id=row.id).order_by(ConversationMessage.sequence).all()
        assert row.summary_through_sequence == 10
        assert len(originals) == 31
        assert originals[0].content == "old-1"


def test_summary_failure_keeps_old_summary_and_uses_bounded_history(conversation_client, monkeypatch):
    client, token, _, factory = conversation_client
    cid = client.post("/api/agent/conversations", headers=_auth(token)).json()["id"]
    with factory() as session:
        row = session.get(Conversation, UUID(cid))
        row.summary = "Existing summary"
        row.summary_through_sequence = 5
        for n in range(1, 30):
            session.add(ConversationMessage(conversation_id=row.id, sequence=n, role="user", content=f"msg-{n}"))
        session.commit()
    monkeypatch.setattr(settings, "conversation_summary_threshold", 30)
    async def failed_summary(*_args):
        raise agent.AgentProviderError("unavailable")
    received = {}
    async def fake_chat(message, jwt, *, history, activity, summary=None, profile=None):
        received.update(history=history, summary=summary)
        return "Answer"
    monkeypatch.setattr("app.api.routes.agent.summarize_conversation", failed_summary)
    monkeypatch.setattr("app.api.routes.agent.send_message_with_tools", fake_chat)
    response = client.post("/api/agent/chat", headers=_auth(token), json={"message": "latest", "conversation_id": cid})
    assert response.status_code == 200
    assert received["summary"] == "Existing summary"
    assert len(received["history"]) <= 20
    with factory() as session:
        row = session.get(Conversation, UUID(cid))
        assert (row.summary, row.summary_through_sequence) == ("Existing summary", 5)


def test_summary_increment_only_receives_messages_after_marker(conversation_client, monkeypatch):
    client, token, _, factory = conversation_client
    cid = client.post("/api/agent/conversations", headers=_auth(token)).json()["id"]
    with factory() as session:
        row = session.get(Conversation, UUID(cid))
        row.summary = "Prior facts"
        row.summary_through_sequence = 5
        for n in range(1, 30):
            session.add(ConversationMessage(conversation_id=row.id, sequence=n, role="user", content=f"msg-{n}"))
        session.commit()
    monkeypatch.setattr(settings, "conversation_summary_threshold", 30)
    got = {}
    async def fake_summary(existing, messages):
        got.update(existing=existing, messages=messages)
        return "Combined facts"
    async def fake_chat(*_args, **_kwargs): return "Answer"
    monkeypatch.setattr("app.api.routes.agent.summarize_conversation", fake_summary)
    monkeypatch.setattr("app.api.routes.agent.send_message_with_tools", fake_chat)
    assert client.post("/api/agent/chat", headers=_auth(token), json={"message": "latest", "conversation_id": cid}).status_code == 200
    assert got["existing"] == "Prior facts"
    assert [m["content"] for m in got["messages"]] == [f"msg-{n}" for n in range(6, 11)]
