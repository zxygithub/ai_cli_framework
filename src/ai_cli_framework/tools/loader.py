"""Shared tool loading — used by both CLI and TUI entry points."""

from ai_cli_framework.core.agent import ToolRegistry
from ai_cli_framework.tools.file_ops import FILE_TOOL_SCHEMAS
from ai_cli_framework.tools.shell import SHELL_TOOL_SCHEMA
from ai_cli_framework.tools.web_search import WEB_SEARCH_SCHEMA


def load_builtin_tools(registry: ToolRegistry) -> dict[str, callable]:
    """Register all built-in tools into the given registry.

    Returns a name→function mapping for delayed registration (e.g. agent-mode toggle).
    """
    tool_functions: dict[str, callable] = {}

    for tool_def in FILE_TOOL_SCHEMAS:
        registry.register(
            name=tool_def["name"],
            func=tool_def["function"],
            description=tool_def["description"],
            parameters=tool_def["parameters"],
        )
        tool_functions[tool_def["name"]] = tool_def["function"]

    registry.register(
        name=SHELL_TOOL_SCHEMA["name"],
        func=SHELL_TOOL_SCHEMA["function"],
        description=SHELL_TOOL_SCHEMA["description"],
        parameters=SHELL_TOOL_SCHEMA["parameters"],
    )
    tool_functions[SHELL_TOOL_SCHEMA["name"]] = SHELL_TOOL_SCHEMA["function"]

    registry.register(
        name=WEB_SEARCH_SCHEMA["name"],
        func=WEB_SEARCH_SCHEMA["function"],
        description=WEB_SEARCH_SCHEMA["description"],
        parameters=WEB_SEARCH_SCHEMA["parameters"],
    )
    tool_functions[WEB_SEARCH_SCHEMA["name"]] = WEB_SEARCH_SCHEMA["function"]

    return tool_functions
