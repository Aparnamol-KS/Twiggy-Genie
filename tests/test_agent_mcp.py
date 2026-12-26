import json
import logging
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


def test_large_menu_is_compacted_for_provider_but_preserved_in_activity(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []
    activity: list[dict[str, object]] = []
    raw_menu = {
        "success": True,
        "restaurant": {"id": "R001", "name": "Green Table", "description": "x" * 12000, "latitude": 18.5},
        "dishes": [
            {
                "id": f"D{index:04d}", "name": f"Dish {index}", "price": 125.0,
                "veg_type": "veg", "jain_friendly": True, "spice_level": 1,
                "allergens": ["peanut"], "prep_minutes": 15, "rating": 4.5,
                "description": "unneeded menu copy " * 30,
            }
            for index in range(40)
        ],
    }
    raw_text = json.dumps(raw_menu)

    class FakeHttpClient:
        def __init__(self, **_kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *_args): return None

    class FakeMCPClient:
        def __init__(self, _transport): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *_args): return None
        async def list_tools(self):
            return SimpleNamespace(tools=[SimpleNamespace(name="get_menu", description="Get menu", input_schema={"type": "object"})])
        async def call_tool(self, *_args):
            return SimpleNamespace(structured_content=raw_menu, content=[], is_error=False)

    class FakeGroqClient:
        def __init__(self): self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.complete))
        async def complete(self, **kwargs):
            calls.append(kwargs)
            message = FakeAssistantMessage(tool_calls=[_tool_call("menu-call", "get_menu", '{"restaurant_id":"R001"}')]) if len(calls) == 1 else FakeAssistantMessage(content="Menu ready")
            return SimpleNamespace(choices=[SimpleNamespace(message=message)])
        async def close(self): pass

    monkeypatch.setattr(agent, "create_groq_client", FakeGroqClient)
    monkeypatch.setattr(agent.httpx2, "AsyncClient", FakeHttpClient)
    monkeypatch.setattr(agent, "streamable_http_client", lambda url, http_client: (url, http_client))
    monkeypatch.setattr(agent, "Client", FakeMCPClient)
    monkeypatch.setattr(settings, "mcp_server_url", "http://test/mcp")

    async def run_with_activity():
        return await agent.send_message_with_tools("Show me the menu", "jwt", activity=activity)

    assert anyio.run(run_with_activity) == "Menu ready"

    provider_result = calls[1]["messages"][-1]["content"]
    parsed = json.loads(provider_result)
    assert len(provider_result) < len(raw_text) / 4
    assert len(parsed["dishes"]) == 40
    assert parsed["dishes"][0]["allergens"] == ["peanut"]
    assert parsed["dishes"][0]["price"] == 125.0
    assert "description" not in parsed["dishes"][0]
    stored_result = next(item["content"] for item in activity if item.get("role") == "tool")
    assert stored_result == raw_text


def test_long_conversation_history_is_bounded_and_keeps_newest_records() -> None:
    history = [{"role": "user", "content": f"turn-{index}-" + "x" * 4000} for index in range(20)]

    bounded = agent.bound_conversation_history(history)

    assert len(json.dumps(bounded, ensure_ascii=False)) <= agent.MAX_HISTORY_CONTEXT_CHARS + 100
    assert bounded[-1]["content"].startswith("turn-19-")
    assert len(bounded) < len(history)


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
    assert "search restaurants only when" in content
    assert "Retrieve that restaurant's menu before choosing" in content
    assert "actual restaurant and dish IDs" in content
    assert "does not place an order" in content
    assert "exceeds ₹2,000" in content


@pytest.mark.parametrize(
    ("user_message", "tool_success", "should_return_immediately"),
    [
        ("Add two Test Dosa", True, True),
        ("Add two Test Dosa and tell me what's in my cart", True, False),
        ("Add this and show me the total", True, False),
        ("Add one more and tell me the updated amount", True, False),
        ("Add two Test Dosa", False, False),
    ],
)
def test_cart_operation_early_return_requires_success_without_review_request(
    monkeypatch: pytest.MonkeyPatch,
    user_message: str,
    tool_success: bool,
    should_return_immediately: bool,
) -> None:
    provider_calls: list[dict[str, object]] = []
    invoked: list[tuple[str, dict[str, object]]] = []

    class FakeHttpClient:
        def __init__(self, **_kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *_args): return None

    class FakeMCPClient:
        def __init__(self, _transport): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *_args): return None
        async def list_tools(self):
            return SimpleNamespace(tools=[SimpleNamespace(name="add_to_cart", description="Add", input_schema={})])
        async def call_tool(self, name, arguments):
            invoked.append((name, arguments))
            return SimpleNamespace(structured_content={
                "success": tool_success,
                "error": None if tool_success else "Dietary restriction rejected the dish",
                "items": [{"dish_id": "D0001", "name": "Test Dosa", "quantity": 2}] if tool_success else [],
                "total": 20.5 if tool_success else 0,
            }, content=[], is_error=False)

    class FakeGroqClient:
        def __init__(self): self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.complete))
        async def complete(self, **kwargs):
            provider_calls.append(kwargs)
            message = (
                FakeAssistantMessage(tool_calls=[_tool_call("add-1", "add_to_cart", '{"dish_id":"D0001","quantity":2}')])
                if len(provider_calls) == 1
                else FakeAssistantMessage(content="Provider follow-up response")
            )
            return SimpleNamespace(choices=[SimpleNamespace(message=message)])
        async def close(self): pass

    monkeypatch.setattr(agent, "create_groq_client", FakeGroqClient)
    monkeypatch.setattr(agent.httpx2, "AsyncClient", FakeHttpClient)
    monkeypatch.setattr(agent, "streamable_http_client", lambda *_args, **_kwargs: object())
    monkeypatch.setattr(agent, "Client", FakeMCPClient)

    reply = anyio.run(agent.send_message_with_tools, user_message, "jwt")

    if should_return_immediately:
        assert reply == "Added 2 × Test Dosa to your cart. Your cart total is ₹20.50."
        assert len(provider_calls) == 1
    else:
        assert reply == "Provider follow-up response"
        assert len(provider_calls) == 2
    assert invoked == [("add_to_cart", {"dish_id": "D0001", "quantity": 2})]


def test_duplicate_restaurant_search_is_reused_within_turn(monkeypatch: pytest.MonkeyPatch) -> None:
    invoked: list[tuple[str, dict[str, object]]] = []
    provider_calls: list[dict[str, object]] = []

    class FakeHttpClient:
        def __init__(self, **_kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *_args): return None

    class FakeMCPClient:
        def __init__(self, _transport): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *_args): return None
        async def list_tools(self):
            return SimpleNamespace(tools=[SimpleNamespace(name="search_restaurants", description="Search", input_schema={})])
        async def call_tool(self, name, arguments):
            invoked.append((name, arguments))
            return SimpleNamespace(structured_content={"success": True, "restaurants": [{"id": "R001"}]}, content=[], is_error=False)

    class FakeGroqClient:
        def __init__(self): self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.complete))
        async def complete(self, **kwargs):
            provider_calls.append(kwargs)
            if len(provider_calls) < 3:
                message = FakeAssistantMessage(tool_calls=[_tool_call(f"search-{len(provider_calls)}", "search_restaurants", '{"city":"Pune"}')])
            else:
                message = FakeAssistantMessage(content="R001 is available.")
            return SimpleNamespace(choices=[SimpleNamespace(message=message)])
        async def close(self): pass

    monkeypatch.setattr(agent, "create_groq_client", FakeGroqClient)
    monkeypatch.setattr(agent.httpx2, "AsyncClient", FakeHttpClient)
    monkeypatch.setattr(agent, "streamable_http_client", lambda *_args, **_kwargs: object())
    monkeypatch.setattr(agent, "Client", FakeMCPClient)

    assert anyio.run(agent.send_message_with_tools, "Find restaurants in Pune", "jwt") == "R001 is available."
    assert invoked == [("search_restaurants", {"city": "Pune"})]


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


def test_mcp_connection_failure_is_sanitized(caplog, monkeypatch: pytest.MonkeyPatch) -> None:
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
            raise RuntimeError("internal endpoint and jwt-secret details")

        async def __aexit__(self, *_args):
            return None

    class FakeGroqClient:
        def __init__(self):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=None))

        async def close(self):
            return None

    monkeypatch.setattr(agent, "create_groq_client", FakeGroqClient)
    monkeypatch.setattr(agent.httpx2, "AsyncClient", FakeHttpClient)
    monkeypatch.setattr(agent, "streamable_http_client", lambda *_args, **_kwargs: object())
    monkeypatch.setattr(agent, "Client", BrokenMCPClient)
    caplog.set_level(logging.WARNING, logger=agent.__name__)

    with pytest.raises(agent.AgentMCPError) as error:
        async def run():
            return await agent.send_message_with_tools("Use a tool", "jwt-secret", request_id="req-mcp-discovery")
        anyio.run(run)

    assert str(error.value) == "Genie's tools are temporarily unavailable"
    assert "jwt-secret" not in str(error.value)
    record = next(item for item in caplog.records if item.getMessage().startswith("MCP request failed"))
    assert record.failure_type == "discovery_or_transport"
    assert record.error_type == "RuntimeError"
    assert record.request_id == "req-mcp-discovery"
    assert "internal endpoint and [REDACTED] details" in record.error_message
    assert '"failure_type":"discovery_or_transport"' in caplog.text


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


def _provider_harness(monkeypatch, responses, tool_error=None, cleanup_error=None, tool_name="view_cart"):
    invoked = []

    class FakeHttpClient:
        def __init__(self, **_kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *_args): return None

    class FakeMCPClient:
        def __init__(self, _transport): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *_args):
            if cleanup_error is not None:
                raise cleanup_error
            return None
        async def list_tools(self):
            return SimpleNamespace(tools=[SimpleNamespace(name=tool_name, description=tool_name, input_schema={"type": "object", "properties": {"confirmation_id": {"type": "string"}}})])
        async def call_tool(self, name, arguments):
            invoked.append((name, arguments))
            if tool_error is not None:
                raise tool_error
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


@pytest.mark.parametrize("message", [
    "I want to place this order", "Looks good", "Proceed", "Maybe", "Let me think",
    "Can you clarify the delivery time?", "Yes, what is the delivery time?", "Add one more item",
])
def test_place_order_tool_is_blocked_without_unambiguous_current_turn_approval(monkeypatch, message):
    preview_id = "0880bb16-3e84-4452-b595-4f9a8a08cb8f"
    call = FakeAssistantMessage(tool_calls=[_tool_call("place-call", "place_order", json.dumps({"confirmation_id": preview_id}))])
    invoked = _provider_harness(
        monkeypatch, [call, FakeAssistantMessage(content="Please confirm clearly.")], tool_name="place_order"
    )
    recorded = []

    async def run():
        return await agent.send_message_with_tools(
            message, "jwt", eligible_confirmation_id=UUID(preview_id),
            approval_recorder=lambda confirmation_id: recorded.append(confirmation_id) or True,
        )

    from uuid import UUID
    reply = anyio.run(run)
    assert reply == "Please confirm clearly."
    assert invoked == []
    assert recorded == []


@pytest.mark.parametrize("message", ["Yes", "Yes, confirm my order", "I confirm", "Confirm the order"])
def test_clear_current_turn_confirmation_records_approval_for_exact_preview(monkeypatch, message):
    preview_id = "0880bb16-3e84-4452-b595-4f9a8a08cb8f"
    call = FakeAssistantMessage(tool_calls=[_tool_call("place-call", "place_order", json.dumps({"confirmation_id": preview_id}))])
    invoked = _provider_harness(monkeypatch, [call, FakeAssistantMessage(content="Order placed.")], tool_name="place_order")
    recorded = []

    async def run():
        return await agent.send_message_with_tools(
            message, "jwt", eligible_confirmation_id=UUID(preview_id),
            approval_recorder=lambda confirmation_id: recorded.append(confirmation_id) or True,
        )

    from uuid import UUID
    assert anyio.run(run) == "Order placed."
    assert invoked == [("place_order", {"confirmation_id": preview_id})]
    assert recorded == [UUID(preview_id)]


def test_place_order_requires_exact_eligible_confirmation_id(monkeypatch):
    stale_id = "0880bb16-3e84-4452-b595-4f9a8a08cb8f"
    requested_id = "1880bb16-3e84-4452-b595-4f9a8a08cb8f"
    call = FakeAssistantMessage(tool_calls=[_tool_call("place-call", "place_order", json.dumps({"confirmation_id": requested_id}))])
    invoked = _provider_harness(monkeypatch, [call, FakeAssistantMessage(content="Please review the latest preview.")], tool_name="place_order")
    recorded = []

    async def run():
        return await agent.send_message_with_tools(
            "Yes", "jwt", eligible_confirmation_id=UUID(stale_id),
            approval_recorder=lambda confirmation_id: recorded.append(confirmation_id) or True,
        )

    from uuid import UUID
    anyio.run(run)
    assert invoked == []
    assert recorded == []


class _StatusError(agent.APIError):
    def __init__(self, status_code, code="invalid_request", message="Invalid provider field"):
        super().__init__(message, request=httpx.Request("POST", "https://api.groq.com"), body={"error": {"code": code, "message": message}})
        self.status_code = status_code


def test_groq_failure_logs_safe_provider_metadata(caplog, monkeypatch):
    secret = "gsk-abcdefghijk123456"
    user_text = "private-user-content-do-not-log"
    _provider_harness(monkeypatch, [_StatusError(400, "invalid_parameter", f"Invalid messages field; Bearer {secret}; echoed {user_text}")])
    caplog.set_level(logging.WARNING, logger=agent.__name__)

    with pytest.raises(agent.AgentProviderError):
        async def run():
            return await agent.send_message_with_tools(user_text, "jwt-do-not-log", request_id="req-test-42")
        anyio.run(run)

    record = next(item for item in caplog.records if item.getMessage().startswith("AI provider request failed"))
    assert (record.provider, record.http_status, record.error_code, record.phase, record.request_id) == (
        "groq", 400, "invalid_parameter", "initial_completion", "req-test-42"
    )
    assert "Invalid messages field" in record.error_message
    assert "[REDACTED]" in record.error_message
    assert secret not in caplog.text
    assert "jwt-do-not-log" not in caplog.text
    assert user_text not in caplog.text
    assert '"provider":"groq"' in caplog.text
    assert '"http_status":400' in caplog.text
    assert '"phase":"initial_completion"' in caplog.text


def test_groq_400_with_mcp_cleanup_failure_keeps_provider_classification(caplog, monkeypatch):
    cleanup_secret = "cleanup-jwt-secret"
    _provider_harness(
        monkeypatch,
        [_StatusError(400, "invalid_parameter", "Invalid messages field")],
        cleanup_error=ExceptionGroup(
            "MCP context cleanup",
            [RuntimeError(f"MCP cleanup failed for Bearer {cleanup_secret}")],
        ),
    )
    caplog.set_level(logging.WARNING, logger=agent.__name__)

    async def run():
        return await agent.send_message_with_tools("private prompt", "request-jwt", request_id="req-cleanup-400")

    with pytest.raises(agent.AgentProviderError):
        anyio.run(run)

    provider_record = next(item for item in caplog.records if item.getMessage().startswith("AI provider request failed"))
    cleanup_record = next(item for item in caplog.records if item.getMessage().startswith("MCP request failed"))
    assert provider_record.provider == "groq"
    assert provider_record.http_status == 400
    assert provider_record.error_code == "invalid_parameter"
    assert provider_record.phase == "initial_completion"
    assert provider_record.request_id == "req-cleanup-400"
    assert cleanup_record.failure_type == "cleanup_during_provider_failure"
    assert cleanup_record.error_type == "ExceptionGroup"
    assert "MCP cleanup failed" in cleanup_record.error_message
    assert cleanup_secret not in caplog.text
    assert "request-jwt" not in caplog.text
    assert "private prompt" not in caplog.text


def test_groq_400_with_successful_mcp_cleanup_is_provider_error(monkeypatch):
    _provider_harness(monkeypatch, [_StatusError(400, "invalid_parameter", "Invalid messages field")])

    with pytest.raises(agent.AgentProviderError):
        anyio.run(agent.send_message_with_tools, "hello", "jwt")


def test_mcp_failure_logs_as_mcp_without_request_content(caplog, monkeypatch):
    _provider_harness(
        monkeypatch,
        [FakeAssistantMessage(tool_calls=[_tool_call("call-1", "view_cart", '{"private":"do-not-log"}')]), FakeAssistantMessage(content="Cart unavailable")],
        tool_error=RuntimeError("transport detail containing jwt-secret"),
    )
    caplog.set_level(logging.WARNING, logger=agent.__name__)

    async def run():
        return await agent.send_message_with_tools("private-user-content", "jwt-secret", request_id="req-mcp-1")
    reply = anyio.run(run)

    assert reply == "Cart unavailable"
    record = next(item for item in caplog.records if item.getMessage().startswith("MCP request failed"))
    assert (record.failure_type, record.request_id, record.tool_name, record.error_type) == (
        "tool_call", "req-mcp-1", "view_cart", "RuntimeError"
    )
    assert "jwt-secret" not in caplog.text
    assert "private-user-content" not in caplog.text
    assert "do-not-log" not in caplog.text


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
    assert received["messages"][-1]["role"] == "tool"
    assert received["messages"][-1]["tool_call_id"] == "done-once"
    assert json.loads(received["messages"][-1]["content"]) == {"items": [], "total": 0}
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
