"""LLM client abstraction layer supporting multiple providers."""

from dataclasses import dataclass, field
from typing import Any, Generator, Literal

from openai import OpenAI


Provider = Literal["openai", "ollama", "custom"]


@dataclass
class LLMMessage:
    """A single message in a conversation."""

    role: str  # system | user | assistant | tool
    content: str
    tool_call_id: str | None = None
    tool_calls: list[dict] | None = None


@dataclass
class LLMResponse:
    """Response from an LLM call."""

    content: str | None
    tool_calls: list[dict] | None
    finish_reason: str | None = None
    usage: dict | None = None


class LLMClient:
    """Unified LLM client supporting OpenAI-compatible APIs."""

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o",
        base_url: str = "https://api.openai.com/v1",
        temperature: float = 0.7,
        max_tokens: int = 4096,
        stream: bool = True,
        **kwargs,
    ):
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.stream = stream
        self._client = OpenAI(api_key=api_key, base_url=base_url, **kwargs)

    def _build_messages(self, history: list[LLMMessage]) -> list[dict]:
        """Convert internal message format to OpenAI API format."""
        messages = []
        for msg in history:
            payload: dict[str, Any] = {"role": msg.role, "content": msg.content}
            if msg.tool_call_id:
                payload["tool_call_id"] = msg.tool_call_id
            if msg.tool_calls:
                payload["tool_calls"] = msg.tool_calls
            messages.append(payload)
        return messages

    def chat(
        self,
        messages: list[LLMMessage],
        tools: list[dict] | None = None,
    ) -> LLMResponse:
        """Send a chat completion request (non-streaming)."""
        api_messages = self._build_messages(messages)

        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": api_messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if tools:
            kwargs["tools"] = tools

        response = self._client.chat.completions.create(**kwargs)
        choice = response.choices[0]

        return LLMResponse(
            content=choice.message.content,
            tool_calls=(
                [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in choice.message.tool_calls
                ]
                if choice.message.tool_calls
                else None
            ),
            finish_reason=choice.finish_reason,
            usage=(
                {
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens,
                }
                if response.usage
                else None
            ),
        )

    def chat_stream(
        self,
        messages: list[LLMMessage],
        tools: list[dict] | None = None,
    ) -> Generator[str, None, LLMResponse]:
        """Send a chat completion request with streaming."""
        api_messages = self._build_messages(messages)

        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": api_messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "stream": True,
        }
        if tools:
            kwargs["tools"] = tools

        stream = self._client.chat.completions.create(**kwargs)

        full_content = ""
        tool_calls_data: dict[int, dict] = {}
        finish_reason = None

        for chunk in stream:
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta is None:
                continue

            finish_reason = chunk.choices[0].finish_reason

            if delta.content:
                full_content += delta.content
                yield delta.content

            if delta.tool_calls:
                for tc in delta.tool_calls:
                    idx = tc.index
                    if idx not in tool_calls_data:
                        tool_calls_data[idx] = {
                            "id": tc.id or "",
                            "type": "function",
                            "function": {"name": "", "arguments": ""},
                        }
                    if tc.id:
                        tool_calls_data[idx]["id"] = tc.id
                    if tc.function:
                        if tc.function.name:
                            tool_calls_data[idx]["function"]["name"] += tc.function.name
                        if tc.function.arguments:
                            tool_calls_data[idx]["function"]["arguments"] += tc.function.arguments

        result_tool_calls = (
            [tool_calls_data[i] for i in sorted(tool_calls_data.keys())]
            if tool_calls_data
            else None
        )

        return LLMResponse(
            content=full_content if full_content else None,
            tool_calls=result_tool_calls,
            finish_reason=finish_reason,
        )
