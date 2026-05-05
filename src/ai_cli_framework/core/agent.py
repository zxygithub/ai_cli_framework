"""LLM Agent with tool-use capabilities (ReAct pattern)."""

import json
import traceback
from typing import Any, Callable, Generator

from ai_cli_framework.core.llm_client import LLMClient, LLMMessage, LLMResponse


# Type for tool function: takes a dict of arguments, returns a string result
ToolFunction = Callable[[dict[str, Any]], str]


class ToolRegistry:
    """Registry for tools that the agent can use."""

    def __init__(self):
        self._tools: dict[str, ToolFunction] = {}
        self._schemas: dict[str, dict] = {}

    def register(
        self,
        name: str,
        func: ToolFunction,
        description: str,
        parameters: dict,
    ):
        """Register a tool with its schema."""
        self._tools[name] = func
        self._schemas[name] = {
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": parameters,
            },
        }

    def get_schemas(self) -> list[dict]:
        """Get all tool schemas for the LLM API."""
        return list(self._schemas.values())

    def execute(self, name: str, arguments: dict[str, Any]) -> str:
        """Execute a registered tool by name."""
        if name not in self._tools:
            return f"Error: Unknown tool '{name}'"
        try:
            return self._tools[name](arguments)
        except Exception as e:
            return f"Error executing '{name}': {e}"


class Agent:
    """ReAct-style agent that can use tools to accomplish tasks."""

    def __init__(
        self,
        llm_client: LLMClient,
        tool_registry: ToolRegistry | None = None,
        system_prompt: str = "You are a helpful AI assistant.",
        max_iterations: int = 10,
        verbose: bool = False,
        show_tool_calls: bool = True,
    ):
        self.llm = llm_client
        self.tools = tool_registry if tool_registry is not None else ToolRegistry()
        self.system_prompt = system_prompt
        self.max_iterations = max_iterations
        self.verbose = verbose
        self.show_tool_calls = show_tool_calls
        self._last_messages: list[LLMMessage] = []

    @property
    def last_messages(self) -> list[LLMMessage]:
        """Return the full message list from the last agent run, including tool interactions."""
        return self._last_messages

    def run(
        self,
        user_message: str,
        history: list[LLMMessage] | None = None,
    ) -> Generator[str, None, None]:
        """
        Run the agent loop. Yields text tokens as they arrive for streaming display.

        The agent follows the ReAct pattern:
        1. Send user message + history to LLM
        2. If LLM returns tool calls, execute them
        3. Feed tool results back to LLM
        4. Repeat until no more tool calls or max_iterations

        After completion, self.last_messages contains the full message history
        including all tool call/tool result messages for persistence.
        """
        messages: list[LLMMessage] = []

        # Add system message
        messages.append(LLMMessage(role="system", content=self.system_prompt))

        # Add conversation history
        if history:
            messages.extend(history)

        # Add current user message
        messages.append(LLMMessage(role="user", content=user_message))

        for iteration in range(self.max_iterations):
            if self.verbose:
                yield f"\n[Iteration {iteration + 1}/{self.max_iterations}]"

            # Call LLM with streaming
            gen = self.llm.chat_stream(messages, tools=self.tools.get_schemas())

            response: LLMResponse | None = None
            while True:
                try:
                    token = next(gen)
                    yield token
                except StopIteration as e:
                    response = e.value
                    break

            if response is None:
                break

            # If no tool calls, conversation is complete
            if not response.tool_calls:
                break

            # Execute tool calls and feed results back
            messages.append(
                LLMMessage(
                    role="assistant",
                    content=response.content or "",
                    tool_calls=response.tool_calls,
                )
            )

            for tc in response.tool_calls:
                func_name = tc["function"]["name"]
                try:
                    func_args = json.loads(tc["function"]["arguments"])
                except json.JSONDecodeError:
                    func_args = {}

                # Show tool call status regardless of verbose mode
                if self.show_tool_calls or self.verbose:
                    yield f"\n[Tool: {func_name}({json.dumps(func_args, ensure_ascii=False)})]"

                result = self.tools.execute(func_name, func_args)
                messages.append(
                    LLMMessage(
                        role="tool",
                        content=str(result),
                        tool_call_id=tc["id"],
                    )
                )

        # Store full message history for persistence
        self._last_messages = messages

        if response and not response.tool_calls:
            return
