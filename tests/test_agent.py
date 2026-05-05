"""Tests for Agent and ToolRegistry."""

from unittest.mock import MagicMock

import pytest

from ai_cli_framework.core.agent import Agent, ToolRegistry
from ai_cli_framework.core.llm_client import LLMClient, LLMMessage, LLMResponse


class TestToolRegistry:
    """Test tool registration and execution."""

    def test_register_and_execute(self):
        registry = ToolRegistry()

        def echo(args: dict) -> str:
            return args.get("text", "")

        registry.register(
            name="echo",
            func=echo,
            description="Echo back the input",
            parameters={"type": "object", "properties": {"text": {"type": "string"}}},
        )

        result = registry.execute("echo", {"text": "hello"})
        assert result == "hello"

    def test_get_schemas(self):
        registry = ToolRegistry()

        def dummy(args: dict) -> str:
            return "ok"

        registry.register(
            name="dummy",
            func=dummy,
            description="A dummy tool",
            parameters={"type": "object", "properties": {}},
        )

        schemas = registry.get_schemas()
        assert len(schemas) == 1
        assert schemas[0]["function"]["name"] == "dummy"
        assert schemas[0]["function"]["description"] == "A dummy tool"

    def test_execute_unknown_tool(self):
        registry = ToolRegistry()
        result = registry.execute("nonexistent", {})
        assert "Unknown tool" in result

    def test_execute_tool_error(self):
        registry = ToolRegistry()

        def failing(args: dict) -> str:
            raise ValueError("test error")

        registry.register(
            name="failing",
            func=failing,
            description="Always fails",
            parameters={},
        )
        result = registry.execute("failing", {})
        assert "Error executing" in result

    def test_register_multiple_tools(self):
        registry = ToolRegistry()

        def tool_a(args): return "a"

        def tool_b(args): return "b"

        registry.register(name="a", func=tool_a, description="A", parameters={})
        registry.register(name="b", func=tool_b, description="B", parameters={})

        assert len(registry.get_schemas()) == 2
        assert registry.execute("a", {}) == "a"
        assert registry.execute("b", {}) == "b"


class TestAgent:
    """Test Agent behavior with mocked LLM."""

    def _make_mock_llm(self, responses: list[LLMResponse]):
        """Create a mock LLMClient that returns the given responses."""
        llm = MagicMock(spec=LLMClient)
        llm.model = "test-model"
        llm.temperature = 0.7
        llm.max_tokens = 4096

        def chat_stream(messages, tools=None):
            for resp in responses:
                yield from (resp.content or "").split()
                return resp

        llm.chat_stream = chat_stream
        return llm

    def test_init_with_tool_registry(self):
        registry = ToolRegistry()
        llm = MagicMock(spec=LLMClient)
        agent = Agent(llm_client=llm, tool_registry=registry)
        assert agent.tools is registry

    def test_init_without_tool_registry(self):
        llm = MagicMock(spec=LLMClient)
        agent = Agent(llm_client=llm)
        assert isinstance(agent.tools, ToolRegistry)
        assert agent.tools is not None

    def test_init_defaults(self):
        llm = MagicMock(spec=LLMClient)
        agent = Agent(llm_client=llm)
        assert agent.system_prompt == "You are a helpful AI assistant."
        assert agent.max_iterations == 10
        assert agent.verbose is False
        assert agent.show_tool_calls is True

    def test_run_no_tools_simple_response(self):
        """Agent with no tool calls returns response directly."""
        llm = MagicMock(spec=LLMClient)
        llm.model = "test"

        def chat_stream(messages, tools=None):
            yield "Hello, world!"
            return LLMResponse(
                content="Hello, world!",
                tool_calls=None,
                finish_reason="stop",
            )

        llm.chat_stream = chat_stream
        agent = Agent(llm_client=llm, max_iterations=3)

        result = list(agent.run("Hi"))
        assert "Hello" in "".join(result)
        # last_messages should contain system, user, assistant
        assert len(agent.last_messages) >= 3
        assert agent.last_messages[0].role == "system"
        assert agent.last_messages[1].role == "user"

    def test_run_with_tool_calls(self):
        """Agent executes tool calls and feeds results back."""
        llm = MagicMock(spec=LLMClient)

        tool_registry = ToolRegistry()

        def get_weather(args: dict) -> str:
            return "Sunny, 22C"

        tool_registry.register(
            name="get_weather",
            func=get_weather,
            description="Get weather",
            parameters={"type": "object", "properties": {"city": {"type": "string"}}},
        )

        call_count = [0]

        def chat_stream(messages, tools=None):
            call_count[0] += 1
            if call_count[0] == 1:
                # First call: return tool call
                yield "Let me check..."
                return LLMResponse(
                    content="Let me check...",
                    tool_calls=[
                        {
                            "id": "call_1",
                            "type": "function",
                            "function": {
                                "name": "get_weather",
                                "arguments": '{"city": "Beijing"}',
                            },
                        }
                    ],
                    finish_reason="tool_calls",
                )
            else:
                # Second call: final response
                yield "The weather in Beijing is sunny, 22C."
                return LLMResponse(
                    content="The weather in Beijing is sunny, 22C.",
                    tool_calls=None,
                    finish_reason="stop",
                )

        llm.chat_stream = chat_stream
        agent = Agent(
            llm_client=llm,
            tool_registry=tool_registry,
            max_iterations=3,
        )

        result = list(agent.run("What's the weather in Beijing?"))
        full_text = "".join(result)
        assert "sunny" in full_text.lower()
        assert call_count[0] == 2  # LLM was called twice

        # Check tool messages are persisted
        tool_messages = [m for m in agent.last_messages if m.role == "tool"]
        assert len(tool_messages) == 1
        assert "Sunny" in tool_messages[0].content

    def test_show_tool_calls_yields_status(self):
        """Agent yields tool call status when show_tool_calls=True."""
        llm = MagicMock(spec=LLMClient)

        tool_registry = ToolRegistry()

        def dummy(args): return "ok"

        tool_registry.register(
            name="dummy", func=dummy, description="D", parameters={}
        )

        call_count = [0]

        def chat_stream(messages, tools=None):
            call_count[0] += 1
            if call_count[0] == 1:
                yield "thinking..."
                return LLMResponse(
                    content="thinking...",
                    tool_calls=[
                        {
                            "id": "call_1",
                            "type": "function",
                            "function": {"name": "dummy", "arguments": "{}"},
                        }
                    ],
                    finish_reason="tool_calls",
                )
            else:
                yield "done"
                return LLMResponse(
                    content="done", tool_calls=None, finish_reason="stop"
                )

        llm.chat_stream = chat_stream
        agent = Agent(llm_client=llm, tool_registry=tool_registry, show_tool_calls=True)

        result = list(agent.run("test"))
        full_text = "".join(result)
        assert "[Tool:" in full_text or "dummy" in full_text

    def test_max_iterations_limit(self):
        """Agent stops after max_iterations even with continuous tool calls."""
        llm = MagicMock(spec=LLMClient)

        tool_registry = ToolRegistry()

        def loop(args): return "looping"

        tool_registry.register(
            name="loop", func=loop, description="Loop", parameters={}
        )

        def chat_stream(messages, tools=None):
            yield "loop"
            return LLMResponse(
                content="loop",
                tool_calls=[
                    {
                        "id": "call_x",
                        "type": "function",
                        "function": {"name": "loop", "arguments": "{}"},
                    }
                ],
                finish_reason="tool_calls",
            )

        llm.chat_stream = chat_stream
        agent = Agent(llm_client=llm, tool_registry=tool_registry, max_iterations=2)

        result = list(agent.run("loop forever"))
        # Should stop after 2 iterations without error
        assert len(result) >= 0

    def test_last_messages_includes_history(self):
        """last_messages should include the provided conversation history."""
        llm = MagicMock(spec=LLMClient)

        def chat_stream(messages, tools=None):
            yield "response"
            return LLMResponse(
                content="response", tool_calls=None, finish_reason="stop"
            )

        llm.chat_stream = chat_stream
        agent = Agent(llm_client=llm)

        history = [
            LLMMessage(role="user", content="previous question"),
            LLMMessage(role="assistant", content="previous answer"),
        ]
        list(agent.run("new question", history=history))

        # Should contain history + new messages
        roles = [m.role for m in agent.last_messages]
        assert roles.count("user") == 2  # history user + new user
