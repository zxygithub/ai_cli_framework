#!/usr/bin/env python3
"""AI CLI Framework - Interactive LLM & Agent terminal interface."""

import os
import sys
from pathlib import Path

import click
from rich.prompt import Prompt

from ai_cli_framework.core.config import Config
from ai_cli_framework.core.llm_client import LLMClient
from ai_cli_framework.core.agent import Agent, ToolRegistry
from ai_cli_framework.core.session import Session
from ai_cli_framework.shortcuts.registry import ShortcutContext, ShortcutRegistry
from ai_cli_framework.shortcuts.builtins import register_builtins
from ai_cli_framework.tools.file_ops import FILE_TOOL_SCHEMAS
from ai_cli_framework.tools.shell import SHELL_TOOL_SCHEMA
from ai_cli_framework.tools.web_search import WEB_SEARCH_SCHEMA
from ai_cli_framework.utils.display import (
    console,
    display_welcome,
    display_assistant_header,
    display_streaming,
    display_error,
    display_info,
    display_warning,
    display_tool_call,
    display_tool_result,
)


class CLIContext:
    """Holds the running state of the CLI application."""

    def __init__(self):
        self.config: Config | None = None
        self.llm: LLMClient | None = None
        self.agent: Agent | None = None
        self.session: Session | None = None
        self.shortcuts: ShortcutRegistry | None = None
        self.shortcut_ctx: ShortcutContext | None = None
        self.agent_tools: ToolRegistry | None = None

    def enable_agent_mode(self):
        """Enable agent mode with tool access."""
        if self.agent_tools:
            self.agent.tools = self.agent_tools

    def disable_agent_mode(self):
        """Disable agent mode (chat-only)."""
        self.agent.tools = ToolRegistry()

    @property
    def agent_mode(self) -> bool:
        return bool(self.agent.tools.get_schemas())


# Global app context
ctx = CLIContext()


def setup_tools(registry: ToolRegistry):
    """Register all built-in tools."""
    for tool_def in FILE_TOOL_SCHEMAS:
        registry.register(
            name=tool_def["name"],
            func=tool_def["function"],
            description=tool_def["description"],
            parameters=tool_def["parameters"],
        )

    registry.register(
        name=SHELL_TOOL_SCHEMA["name"],
        func=SHELL_TOOL_SCHEMA["function"],
        description=SHELL_TOOL_SCHEMA["description"],
        parameters=SHELL_TOOL_SCHEMA["parameters"],
    )

    registry.register(
        name=WEB_SEARCH_SCHEMA["name"],
        func=WEB_SEARCH_SCHEMA["function"],
        description=WEB_SEARCH_SCHEMA["description"],
        parameters=WEB_SEARCH_SCHEMA["parameters"],
    )


def handle_input(text: str) -> None:
    """Process a line of user input."""
    if not text.strip():
        return

    # Check for shortcut commands first
    if text.startswith("/"):
        result = ctx.shortcuts.handle(ctx.shortcut_ctx, text)
        if result is not None:
            console.print(result)
            console.print()
            return
        else:
            display_warning(f"Unknown command: '{text}'. Type /help for available commands.")
            return

    # Normal chat message - send to agent
    display_assistant_header()

    try:
        history = ctx.session.get_history()
        gen = ctx.agent.run(text, history=history)

        response_text = ""
        for token in gen:
            display_streaming(token)
            response_text += token

        if response_text:
            console.print()

        # Save to history
        ctx.session.add_message("user", text)
        if response_text.strip():
            ctx.session.add_message("assistant", response_text)

    except Exception as e:
        display_error(str(e))

    console.print()


@click.command()
@click.option(
    "-c", "--config",
    default=None,
    help="Path to config YAML file",
    type=click.Path(exists=True),
)
@click.option(
    "-m", "--model",
    default=None,
    help="Override the model specified in config",
)
@click.option(
    "-a", "--agent",
    "agent_mode_flag",
    is_flag=True,
    default=False,
    help="Start with agent mode enabled (tools available)",
)
@click.option(
    "-p", "--prompt",
    default=None,
    help="Send a single prompt and exit (non-interactive mode)",
)
@click.option(
    "--no-stream",
    is_flag=True,
    default=False,
    help="Disable streaming output",
)
def main(config, model, agent_mode_flag, prompt, no_stream):
    """AI CLI Framework - Interactive LLM and Agent terminal interface.

    Supports multi-model LLM conversations with optional tool-use agent capabilities.
    Use /help for a list of available commands.
    """
    try:
        # Load configuration
        cfg = Config(config)
        ctx.config = cfg

        # Merge CLI overrides
        if model:
            cfg._data["llm"]["model"] = model
        if no_stream:
            cfg._data["llm"]["stream"] = False

        # Validate API key
        api_key = cfg.llm.get("api_key", "")
        if not api_key:
            console.print("\n[bold red]Error:[/] No API key configured.")
            console.print(
                "Set the [bold]OPENAI_API_KEY[/] environment variable or configure "
                "api_key in your config.yaml file.\n"
            )
            sys.exit(1)

        # Initialize LLM client
        ctx.llm = LLMClient(
            api_key=api_key,
            model=cfg.llm.get("model", "gpt-4o"),
            base_url=cfg.llm.get("base_url", "https://api.openai.com/v1"),
            temperature=cfg.llm.get("temperature", 0.7),
            max_tokens=cfg.llm.get("max_tokens", 4096),
            stream=cfg.llm.get("stream", True),
        )

        # Initialize session
        history_path = os.path.expanduser(cfg.history.get("file", "~/.ai_cli_history.json"))
        ctx.session = Session(history_path)

        # Initialize tool registry and agent
        ctx.agent_tools = ToolRegistry()
        setup_tools(ctx.agent_tools)

        ctx.agent = Agent(
            llm_client=ctx.llm,
            system_prompt=cfg.agent.get("system_prompt", "You are a helpful AI assistant."),
            max_iterations=cfg.agent.get("max_iterations", 10),
        )

        if agent_mode_flag:
            ctx.enable_agent_mode()

        # Initialize shortcuts
        ctx.shortcuts = ShortcutRegistry()
        register_builtins(ctx.shortcuts)

        ctx.shortcut_ctx = ShortcutContext(
            session=ctx.session,
            config=cfg,
            agent=ctx.agent,
            shortcuts=ctx.shortcuts,
            enable_agent_mode=ctx.enable_agent_mode,
            disable_agent_mode=ctx.disable_agent_mode,
        )

        # Handle single-prompt mode
        if prompt:
            handle_input(prompt)
            return

        # Interactive mode
        display_welcome()

        if ctx.agent_mode:
            display_info("Agent mode enabled - tools are available.")
        else:
            display_info('Type /agent on to enable tool access, /help for commands.\n')

        while True:
            try:
                user_input = Prompt.ask("[bold blue]You[/]")
                handle_input(user_input)
            except KeyboardInterrupt:
                console.print("\n[dim]Use /exit or Ctrl+D to quit.[/]")
            except EOFError:
                console.print("\n[dim]Goodbye![/]")
                break

    except SystemExit:
        pass
    except FileNotFoundError as e:
        console.print(f"\n[bold red]Error:[/] {e}")
        sys.exit(1)
    except Exception as e:
        console.print(f"\n[bold red]Fatal error:[/] {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
