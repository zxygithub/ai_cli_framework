"""Base tool definitions."""

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class Tool(Protocol):
    """Protocol for tool implementation."""

    name: str
    description: str
    parameters: dict

    def execute(self, **kwargs) -> str:
        ...
