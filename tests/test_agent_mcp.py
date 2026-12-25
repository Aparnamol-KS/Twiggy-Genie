import json
from types import SimpleNamespace

import anyio
import httpx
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


@pytest.mark.parametrize("name", ["update_cart_item", "remove_from_cart"])
def test_cart_edit_tools_are_compatible_with_groq_and_gemini_discovery(name: str) -> None:
    tool = SimpleNamespace(
        name=name,
        description="Edit one active-cart line",
        input_schema={"type": "object", "properties": {"dish_id": {"type": "string"}}},
    )
    assert agent._groq_tool_definition(tool)["function"]["name"] == name
    assert agent._gemini_function_declaration(tool)["name"] == name


@pytest.mark.parametrize("name", ["update_cart_item", "remove_from_cart"])
def test_fallback_reuses_completed_cart_edit_result(name: str) -> None:
    arguments = '{"dish_id":"D0001","quantity":2}' if name == "update_cart_item" else '{"dish_id":"D0001"}'
    messages = [
        {"role": "assistant", "tool_calls": [{"id": "edit-once", "function": {"name": name, "arguments": arguments}}]},
        {"role": "tool", "tool_call_id": "edit-once", "content": '{"success":true}'},
    ]
    action_key = (name, json.dumps(json.loads(arguments), sort_keys=True))
    assert agent._completed_side_effects(messages) == {action_key: '{"success":true}'}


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


def _provider_harness(monkeypatch, responses):
    invoked = []

    class FakeHttpClient:
        def __init__(self, **_kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *_args): return None

    class FakeMCPClient:
        def __init__(self, _transport): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *_args): return None
        async def list_tools(self):
            return SimpleNamespace(tools=[SimpleNamespace(name="view_cart", description="View cart", input_schema={"type": "object", "properties": {}})])
        async def call_tool(self, name, arguments):
            invoked.append((name, arguments))
            return SimpleNamespace(structured_content={"items": [], "total": 0}, content=[], is_error=False)

    class FakeGroqClient:
        def __init__(self):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.complete))
            self.index = 0
        async def complete(self, **_kwargs):
            response = responses[self.index]
            self.index += 1
            if isinstance(response, Exception):
                raise response
            return SimpleNamespace(choices=[SimpleNamespace(message=response)])
        async def close(self): pass

    monkeypatch.setattr(agent, "create_groq_client", FakeGroqClient)
    monkeypatch.setattr(agent.httpx2, "AsyncClient", FakeHttpClient)
    monkeypatch.setattr(agent, "streamable_http_client", lambda *_args, **_kwargs: object())
    monkeypatch.setattr(agent, "Client", FakeMCPClient)
    monkeypatch.setattr(settings, "gemini_api_key", "test-gemini-key")
    return invoked


class _StatusError(agent.APIError):
    def __init__(self, status_code):
        super().__init__("mock provider response", request=httpx.Request("POST", "https://api.groq.com"), body=None)
        self.status_code = status_code


def test_groq_success_does_not_call_gemini(monkeypatch):
    _provider_harness(monkeypatch, [FakeAssistantMessage(content="Groq reply")])
    async def forbidden(*_args, **_kwargs):
        pytest.fail("Gemini should not run when Groq succeeds")
    monkeypatch.setattr(agent, "_run_gemini", forbidden)
    assert anyio.run(agent.send_message_with_tools, "hello", "token") == "Groq reply"


@pytest.mark.parametrize("status_code", [429, 503])
def test_transient_groq_errors_fall_back_to_gemini(monkeypatch, status_code):
    _provider_harness(monkeypatch, [_StatusError(status_code)])
    called = []
    async def fallback(messages, *_args):
        called.append(messages)
        return "Gemini reply"
    monkeypatch.setattr(agent, "_run_gemini", fallback)
    assert anyio.run(agent.send_message_with_tools, "hello", "token") == "Gemini reply"
    assert called and called[0][-1] == {"role": "user", "content": "hello"}


def test_groq_authentication_error_does_not_fall_back(monkeypatch):
    _provider_harness(monkeypatch, [_StatusError(401)])
    async def forbidden(*_args, **_kwargs):
        pytest.fail("Authentication failures must not use fallback")
    monkeypatch.setattr(agent, "_run_gemini", forbidden)
    with pytest.raises(agent.AgentProviderError, match="temporarily unavailable"):
        anyio.run(agent.send_message_with_tools, "hello", "token")


def test_gemini_failure_is_a_controlled_provider_error(monkeypatch):
    _provider_harness(monkeypatch, [_StatusError(429)])
    async def failed(*_args, **_kwargs):
        raise RuntimeError("private Gemini details")
    monkeypatch.setattr(agent, "_run_gemini", failed)
    with pytest.raises(agent.AgentProviderError, match="temporarily unavailable"):
        anyio.run(agent.send_message_with_tools, "hello", "token")


def test_fallback_receives_completed_tool_result_without_repeating_action(monkeypatch):
    invoked = _provider_harness(monkeypatch, [
        FakeAssistantMessage(tool_calls=[_tool_call("done-once", "view_cart", "{}")]),
        _StatusError(500),
    ])
    received = {}
    async def fallback(messages, *_args):
        received["messages"] = messages
        return "Gemini used the cart result"
    monkeypatch.setattr(agent, "_run_gemini", fallback)
    activity = []
    async def run_with_activity():
        return await agent.send_message_with_tools("Review my cart", "token", activity=activity)
    result = anyio.run(run_with_activity)
    assert result == "Gemini used the cart result"
    assert invoked == [("view_cart", {})]
    assert received["messages"][-1] == {"role": "tool", "tool_call_id": "done-once", "content": '{"items": [], "total": 0}'}
    assert [entry["role"] for entry in activity] == ["assistant", "tool"]


def test_gemini_reuses_previous_completed_order_action(monkeypatch):
    from google import genai
    from google.genai import types

    generated = []
    class FakeModels:
        async def generate_content(self, **kwargs):
            generated.append(kwargs)
            if len(generated) == 1:
                part = types.Part(function_call=types.FunctionCall(name="place_order", args={"confirmation_id": "confirmed-id"}, id="gemini-repeat"))
            else:
                part = types.Part(text="The existing order result is ready.")
            return SimpleNamespace(candidates=[SimpleNamespace(content=types.Content(role="model", parts=[part]))])
    class FakeClient:
        def __init__(self, *, api_key):
            assert api_key == "test-gemini-key"
            self.aio = SimpleNamespace(models=FakeModels(), aclose=self.close)
        async def close(self): pass
    monkeypatch.setattr(genai, "Client", FakeClient)
    monkeypatch.setattr(settings, "gemini_api_key", "test-gemini-key")
    monkeypatch.setattr(settings, "gemini_model", "test-gemini")
    invoked = []
    class FakeMCP:
        async def call_tool(self, *args):
            invoked.append(args)
            return SimpleNamespace(structured_content={"order_id": "O123"}, content=[], is_error=False)

    history = [
        {"role": "system", "content": "Keep order approval requirements."},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "groq-place", "type": "function", "function": {"name": "place_order", "arguments": '{"confirmation_id":"confirmed-id"}'}}]},
        {"role": "tool", "tool_call_id": "groq-place", "tool_name": "place_order", "content": '{"order_id":"O123"}'},
    ]
    activity = []
    reply = anyio.run(agent._run_gemini, history, [SimpleNamespace(name="place_order", description="Place order", input_schema={"type": "object"})], {"place_order"}, FakeMCP(), activity)
    assert reply == "The existing order result is ready."
    assert invoked == []
    assert generated[0]["config"].system_instruction == "Keep order approval requirements."
    assert generated[1]["contents"][-1].parts[0].function_response.response == {"order_id": "O123"}
