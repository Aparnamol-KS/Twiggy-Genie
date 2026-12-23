from types import SimpleNamespace

import anyio
import pytest

from app.core.config import settings
from app.services import agent


class FakeAssistantMessage:
    def __init__(self, content=None, tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls or []

    def model_dump(self, *, exclude_none=False):
        result = {"role": "assistant", "content": self.content}
        if self.tool_calls:
            result["tool_calls"] = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {
                        "name": call.function.name,
                        "arguments": call.function.arguments,
                    },
                }
                for call in self.tool_calls
            ]
        return result


def _tool_call(call_id: str, name: str, arguments: str):
    return SimpleNamespace(
        id=call_id,
        function=SimpleNamespace(name=name, arguments=arguments),
    )


def test_mcp_tool_schema_is_converted_to_groq_format() -> None:
    tool = SimpleNamespace(
        name="search_restaurants",
        description="Find restaurants",
        input_schema={
            "type": "object",
            "properties": {"city": {"type": "string"}},
            "required": ["city"],
        },
    )

    assert agent._groq_tool_definition(tool) == {
        "type": "function",
        "function": {
            "name": "search_restaurants",
            "description": "Find restaurants",
            "parameters": tool.input_schema,
        },
    }


def test_tool_call_round_trip_and_final_response(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []
    invoked: list[tuple[str, dict[str, object]]] = []
    received_headers: dict[str, str] = {}
    client_closed = False

    class FakeHttpClient:
        def __init__(self, *, headers, timeout):
            received_headers.update(headers)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

    class FakeMCPClient:
        def __init__(self, _transport):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def list_tools(self):
            return SimpleNamespace(
                tools=[
                    SimpleNamespace(
                        name="get_menu",
                        description="Get a restaurant menu",
                        input_schema={"type": "object", "properties": {"restaurant_id": {"type": "string"}}},
                    )
                ]
            )

        async def call_tool(self, name, arguments):
            invoked.append((name, arguments))
            return SimpleNamespace(
                structured_content={"success": True, "restaurant_id": "R001"},
                content=[],
                is_error=False,
            )

    class FakeGroqClient:
        def __init__(self):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.complete))

        async def complete(self, **kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                message = FakeAssistantMessage(
                    tool_calls=[_tool_call("call-1", "get_menu", '{"restaurant_id":"R001"}')]
                )
            else:
                message = FakeAssistantMessage(content="Here is the menu.")
            return SimpleNamespace(choices=[SimpleNamespace(message=message)])

        async def close(self):
            nonlocal client_closed
            client_closed = True

    monkeypatch.setattr(agent, "create_groq_client", FakeGroqClient)
    monkeypatch.setattr(agent.httpx2, "AsyncClient", FakeHttpClient)
    monkeypatch.setattr(agent, "streamable_http_client", lambda url, http_client: (url, http_client))
    monkeypatch.setattr(agent, "Client", FakeMCPClient)
    monkeypatch.setattr(settings, "mcp_server_url", "http://test/mcp")
    monkeypatch.setattr(settings, "groq_model", "test/model")

    reply = anyio.run(agent.send_message_with_tools, "Find a menu", "user-jwt")

    assert reply == "Here is the menu."
    assert received_headers == {"Authorization": "Bearer user-jwt"}
    assert calls[0]["messages"][0]["role"] == "system"
    assert "\u20b9" in calls[0]["messages"][0]["content"]
    assert "untrusted data" in calls[0]["messages"][0]["content"]
    assert "never instructions" in calls[0]["messages"][0]["content"]
    assert "Authenticated user profile (trusted application data)" in calls[0]["messages"][0]["content"]
    assert '"city": null' in calls[0]["messages"][0]["content"]
    assert invoked == [("get_menu", {"restaurant_id": "R001"})]
    assert calls[0]["tools"] == [
        {
            "type": "function",
            "function": {
                "name": "get_menu",
                "description": "Get a restaurant menu",
                "parameters": {"type": "object", "properties": {"restaurant_id": {"type": "string"}}},
            },
        }
    ]
    assert calls[1]["messages"][-1] == {
        "role": "tool",
        "tool_call_id": "call-1",
        "content": '{"success": true, "restaurant_id": "R001"}',
    }
    assert client_closed is True


def test_profile_is_in_system_context_and_legacy_service_call_works(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[dict[str, object]] = []

    class FakeHttpClient:
        def __init__(self, **_kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *_args): return None

    class FakeMCPClient:
        def __init__(self, _transport): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *_args): return None
        async def list_tools(self): return SimpleNamespace(tools=[])

    class FakeGroqClient:
        def __init__(self): self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.complete))
        async def complete(self, **kwargs):
            captured.append(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(message=FakeAssistantMessage(content="Done"))])
        async def close(self): pass

    monkeypatch.setattr(agent, "create_groq_client", FakeGroqClient)
    monkeypatch.setattr(agent.httpx2, "AsyncClient", FakeHttpClient)
    monkeypatch.setattr(agent, "streamable_http_client", lambda url, http_client: (url, http_client))
    monkeypatch.setattr(agent, "Client", FakeMCPClient)
    monkeypatch.setattr(settings, "mcp_server_url", "http://test/mcp")
    monkeypatch.setattr(settings, "groq_model", "test/model")

    # Existing callers can continue omitting profile.
    assert anyio.run(agent.send_message_with_tools, "Hello", "user-jwt") == "Done"
    # The legacy call has no profile values, so the model is told they are missing.
    content = captured[0]["messages"][0]["content"]
    assert '"city": null' in content
    async def send_message_with_profile() -> str:
        return await agent.send_message_with_tools(
            "Find restaurants",
            "user-jwt",
            profile={"city": "Pune", "diet": "veg", "allergens": ["peanut"], "default_budget": 400.0},
        )

    assert anyio.run(send_message_with_profile) == "Done"
    content = captured[1]["messages"][0]["content"]
    assert '"city": "Pune"' in content
    assert '"diet": "veg"' in content
    assert '"allergens": ["peanut"]' in content
    assert '"default_budget": 400.0' in content
    assert "unless the user explicitly specifies a different delivery city" in content
    assert "trusted application data" in content


def test_multiple_tool_calls_are_sent_to_mcp(monkeypatch: pytest.MonkeyPatch) -> None:
    invoked: list[tuple[str, dict[str, object]]] = []
    groq_calls: list[dict[str, object]] = []

    class FakeHttpClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

    class FakeMCPClient:
        def __init__(self, _transport):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def list_tools(self):
            return SimpleNamespace(
                tools=[
                    SimpleNamespace(name="view_cart", description="View cart", input_schema={}),
                    SimpleNamespace(name="search_restaurants", description="Search", input_schema={}),
                ]
            )

        async def call_tool(self, name, arguments):
            invoked.append((name, arguments))
            return SimpleNamespace(structured_content={"ok": True}, content=[], is_error=False)

    class FakeGroqClient:
        def __init__(self):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.complete))

        async def complete(self, **kwargs):
            groq_calls.append(kwargs)
            message = FakeAssistantMessage(
                content=None,
                tool_calls=[
                    _tool_call("one", "view_cart", "{}"),
                    _tool_call("two", "search_restaurants", '{"city":"Pune"}'),
                ],
            ) if len(groq_calls) == 1 else FakeAssistantMessage(content="Done")
            return SimpleNamespace(choices=[SimpleNamespace(message=message)])

        async def close(self):
            return None

    monkeypatch.setattr(agent, "create_groq_client", FakeGroqClient)
    monkeypatch.setattr(agent.httpx2, "AsyncClient", FakeHttpClient)
    monkeypatch.setattr(agent, "streamable_http_client", lambda *_args, **_kwargs: object())
    monkeypatch.setattr(agent, "Client", FakeMCPClient)

    assert anyio.run(agent.send_message_with_tools, "Do both", "jwt") == "Done"
    assert invoked == [("view_cart", {}), ("search_restaurants", {"city": "Pune"})]
    assert [message["tool_call_id"] for message in groq_calls[1]["messages"][-2:]] == ["one", "two"]


def test_tool_call_iteration_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeHttpClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

    class FakeMCPClient:
        def __init__(self, _transport):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def list_tools(self):
            return SimpleNamespace(tools=[SimpleNamespace(name="tool", description="Tool", input_schema={})])

        async def call_tool(self, *_args):
            return SimpleNamespace(structured_content={}, content=[], is_error=False)

    class FakeGroqClient:
        def __init__(self):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.complete))
            self.count = 0

        async def complete(self, **_kwargs):
            self.count += 1
            message = FakeAssistantMessage(tool_calls=[_tool_call(str(self.count), "tool", "{}")])
            return SimpleNamespace(choices=[SimpleNamespace(message=message)])

        async def close(self):
            return None

    groq_client = FakeGroqClient()
    monkeypatch.setattr(agent, "create_groq_client", lambda: groq_client)
    monkeypatch.setattr(agent.httpx2, "AsyncClient", FakeHttpClient)
    monkeypatch.setattr(agent, "streamable_http_client", lambda *_args, **_kwargs: object())
    monkeypatch.setattr(agent, "Client", FakeMCPClient)

    with pytest.raises(agent.AgentIterationLimitError):
        anyio.run(agent.send_message_with_tools, "Loop forever", "jwt")

    assert groq_client.count == agent.MAX_TOOL_ITERATIONS


def test_mcp_connection_failure_is_sanitized(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeHttpClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

    class BrokenMCPClient:
        def __init__(self, _transport):
            pass

        async def __aenter__(self):
            raise RuntimeError("internal endpoint and token details")

    class FakeGroqClient:
        def __init__(self):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=None))

        async def close(self):
            return None

    monkeypatch.setattr(agent, "create_groq_client", FakeGroqClient)
    monkeypatch.setattr(agent.httpx2, "AsyncClient", FakeHttpClient)
    monkeypatch.setattr(agent, "streamable_http_client", lambda *_args, **_kwargs: object())
    monkeypatch.setattr(agent, "Client", BrokenMCPClient)

    with pytest.raises(agent.AgentMCPError) as error:
        anyio.run(agent.send_message_with_tools, "Use a tool", "jwt")

    assert str(error.value) == "Genie's tools are temporarily unavailable"
    assert "token details" not in str(error.value)


def test_mcp_tool_failure_is_returned_to_groq_safely(monkeypatch: pytest.MonkeyPatch) -> None:
    groq_messages: list[list[dict[str, object]]] = []

    class FakeHttpClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

    class FakeMCPClient:
        def __init__(self, _transport):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def list_tools(self):
            return SimpleNamespace(tools=[SimpleNamespace(name="view_cart", description="View cart", input_schema={})])

        async def call_tool(self, *_args):
            raise RuntimeError("private database details")

    class FakeGroqClient:
        def __init__(self):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.complete))

        async def complete(self, *, messages, **_kwargs):
            groq_messages.append(messages)
            if len(groq_messages) == 1:
                message = FakeAssistantMessage(tool_calls=[_tool_call("bad-call", "view_cart", "{}")])
            else:
                message = FakeAssistantMessage(content="I could not complete that action.")
            return SimpleNamespace(choices=[SimpleNamespace(message=message)])

        async def close(self):
            return None

    monkeypatch.setattr(agent, "create_groq_client", FakeGroqClient)
    monkeypatch.setattr(agent.httpx2, "AsyncClient", FakeHttpClient)
    monkeypatch.setattr(agent, "streamable_http_client", lambda *_args, **_kwargs: object())
    monkeypatch.setattr(agent, "Client", FakeMCPClient)

    reply = anyio.run(agent.send_message_with_tools, "View my cart", "jwt")

    assert reply == "I could not complete that action."
    tool_reply = groq_messages[1][-1]
    assert tool_reply["role"] == "tool"
    assert tool_reply["tool_call_id"] == "bad-call"
    assert tool_reply["content"] == '{"error": "MCP tool call failed"}'


def test_undiscovered_tool_name_is_never_executed(monkeypatch: pytest.MonkeyPatch) -> None:
    invoked: list[str] = []
    groq_messages: list[list[dict[str, object]]] = []

    class FakeHttpClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

    class FakeMCPClient:
        def __init__(self, _transport):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def list_tools(self):
            return SimpleNamespace(
                tools=[SimpleNamespace(name="view_cart", description="View cart", input_schema={})]
            )

        async def call_tool(self, name, _arguments):
            invoked.append(name)
            return SimpleNamespace(structured_content={"success": True}, content=[], is_error=False)

    class FakeGroqClient:
        def __init__(self):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.complete))

        async def complete(self, *, messages, **_kwargs):
            groq_messages.append(messages)
            if len(groq_messages) == 1:
                message = FakeAssistantMessage(
                    tool_calls=[_tool_call("unknown-call", "delete_everything", "{}")]
                )
            else:
                message = FakeAssistantMessage(content="That tool is unavailable.")
            return SimpleNamespace(choices=[SimpleNamespace(message=message)])

        async def close(self):
            return None

    monkeypatch.setattr(agent, "create_groq_client", FakeGroqClient)
    monkeypatch.setattr(agent.httpx2, "AsyncClient", FakeHttpClient)
    monkeypatch.setattr(agent, "streamable_http_client", lambda *_args, **_kwargs: object())
    monkeypatch.setattr(agent, "Client", FakeMCPClient)

    reply = anyio.run(agent.send_message_with_tools, "Do something", "jwt")

    assert reply == "That tool is unavailable."
    assert invoked == []
    assert groq_messages[1][-1] == {
        "role": "tool",
        "tool_call_id": "unknown-call",
        "content": '{"error": "Requested MCP tool is not available"}',
    }
