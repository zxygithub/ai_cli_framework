#!/usr/bin/env python3
"""AI CLI Framework - Interactive LLM & Agent terminal interface."""

import os
import sys
from pathlib import Path

import click
from rich.prompt import Prompt

from ai_cli_framework.core.config import Config
from ai_cli_framework.core.llm_client import LLMClient, LLMMessage
from ai_cli_framework.core.agent import Agent, ToolRegistry
from ai_cli_framework.core.session import Session
from ai_cli_framework.shortcuts.registry import ShortcutContext, ShortcutRegistry
from ai_cli_framework.shortcuts.builtins import register_builtins
from ai_cli_framework.tools.loader import load_builtin_tools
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
        self._tool_functions: dict[str, callable] = {}

    def enable_agent_mode(self):
        """Enable agent mode with tool access."""
        if self.agent_tools and self._tool_functions:
            # Re-register tools from persisted function mapping
            self.agent.tools = ToolRegistry()
            for schema in self.agent_tools.get_schemas():
                func_info = schema["function"]
                func = self._tool_functions.get(func_info["name"])
                if func:
                    self.agent.tools.register(
                        name=func_info["name"],
                        func=func,
                        description=func_info["description"],
                        parameters=func_info["parameters"],
                    )

    def disable_agent_mode(self):
        """Disable agent mode (chat-only)."""
        self.agent.tools = ToolRegistry()

    @property
    def agent_mode(self) -> bool:
        return bool(self.agent.tools.get_schemas())


# Global app context
ctx = CLIContext()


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

        # Save full conversation including tool interactions
        ctx.session.add_message("user", text)
        for msg in ctx.agent.last_messages:
            if msg.role in ("system", "user"):
                continue  # system is re-added every run, user was just added
            # Save tool-call assistant messages and tool result messages
            if msg.role == "assistant" and msg.tool_calls:
                ctx.session.add_message(
                    "assistant", msg.content or "",
                    tool_calls=msg.tool_calls,
                )
            elif msg.role == "tool":
                ctx.session.add_message(
                    "tool", msg.content,
                    tool_call_id=msg.tool_call_id,
                )
            elif msg.role == "assistant" and not msg.tool_calls:
                ctx.session.add_message("assistant", msg.content)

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

        # Validate API key — fall back to env var (matching tui.py behavior)
        api_key = cfg.llm.get("api_key", "")
        if not api_key:
            api_key = os.environ.get("OPENAI_API_KEY", "")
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

        # Initialize tool registry using shared loader
        ctx.agent_tools = ToolRegistry()
        ctx._tool_functions = load_builtin_tools(ctx.agent_tools)

        ctx.agent = Agent(
            llm_client=ctx.llm,
            tool_registry=ctx.agent_tools if agent_mode_flag else None,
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
