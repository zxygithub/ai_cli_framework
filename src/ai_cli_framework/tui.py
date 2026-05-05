#!/usr/bin/env python3
"""Textual TUI application for the AI CLI Framework."""

import os
import traceback
from dataclasses import dataclass, field
from typing import Any

from rich.text import Text
from textual.app import App, ComposeResult, get_system_commands_provider
from textual.containers import Container
from textual.widgets import Footer, Input, RichLog, Static
from textual.binding import Binding
from textual.command import Provider, Hit, Hits
from textual import work
from textual import events
from textual import on

from ai_cli_framework.core.config import Config
from ai_cli_framework.core.llm_client import LLMClient, LLMMessage
from ai_cli_framework.core.agent import Agent, ToolRegistry
from ai_cli_framework.core.session import Session
from ai_cli_framework.shortcuts.registry import ShortcutContext, ShortcutRegistry
from ai_cli_framework.shortcuts.builtins import register_builtins
from ai_cli_framework.tools.loader import load_builtin_tools
from ai_cli_framework.utils.logger import get_logger

logger = get_logger("tui")


class CommandAutocomplete(Static):
    """Dropdown panel that shows command suggestions."""

    DEFAULT_CSS = """
    CommandAutocomplete {
        display: none;
        height: auto;
        max-height: 10;
        background: #313244;
        border: tall $accent 30%;
        padding: 0 1;
        margin: 0 2;
    }
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._commands: list[dict] = []
        self._selected_idx: int = 0
        self._matches: list[dict] = []
        self._content_text = "  Type / to see commands"

    def render(self) -> str:
        return self._content_text

    def set_commands(self, commands: list[dict]) -> None:
        self._commands = commands

    def filter_and_show(self, query: str) -> None:
        query_lower = query.lstrip("/").lower()
        matches = [
            c for c in self._commands
            if c["name"].startswith(query_lower)
            or any(a.startswith(query_lower) for a in c.get("aliases", []))
        ]
        seen_names = {m["name"] for m in matches}
        for c in self._commands:
            if c["name"] not in seen_names and query_lower in c["name"].lower():
                matches.append(c)
                seen_names.add(c["name"])

        if not matches:
            self.styles.display = "none"
            return

        self._selected_idx = 0
        self._matches = matches
        self._update_content()
        self.styles.display = "block"

    def _update_content(self) -> None:
        if not self._matches:
            self._content_text = "  No commands found"
            return

        lines = []
        for i, m in enumerate(self._matches):
            prefix = "▸ " if i == self._selected_idx else "  "
            name = f"/{m['name']}"
            help_text = m["help"]
            lines.append(f"{prefix}{name} {help_text}")

        self._content_text = "\n".join(lines)
        self.refresh(layout=True)

    def navigate(self, direction: int) -> str | None:
        if not self._matches:
            return None
        self._selected_idx = (self._selected_idx + direction) % len(self._matches)
        self._update_content()
        return f"/{self._matches[self._selected_idx]['name']}"

    def get_selected(self) -> str | None:
        if not hasattr(self, "_matches") or not self._matches:
            return None
        return f"/{self._matches[self._selected_idx]['name']}"

    def hide(self) -> None:
        self.styles.display = "none"
        self._matches = []
        self._selected_idx = 0


class CommandInput(Input):
    """Input widget that intercepts up/down/Tab/Esc/Enter for autocomplete navigation."""

    async def _on_key(self, event: events.Key) -> None:
        ac_nav_keys = {"up", "down", "tab", "escape", "enter"}
        app = self.app
        ac_visible = (
            hasattr(app, "autocomplete")
            and app.autocomplete.styles.display != "none"
        )

        if event.key in ac_nav_keys and ac_visible:
            event.stop()
            app._ac_updating = True
            try:
                if event.key == "up":
                    selected = app.autocomplete.navigate(-1)
                    if selected:
                        self.value = selected
                        self.cursor_position = len(selected)
                    app._ac_suppressed = True
                elif event.key == "down":
                    selected = app.autocomplete.navigate(1)
                    if selected:
                        self.value = selected
                        self.cursor_position = len(selected)
                    app._ac_suppressed = True
                elif event.key in ("tab", "enter"):
                    selected = app.autocomplete.get_selected()
                    if selected:
                        new_val = selected + " "
                        self.value = new_val
                        self.cursor_position = len(new_val)
                    app.autocomplete.hide()
                    app._ac_suppressed = True
                elif event.key == "escape":
                    app.autocomplete.hide()
                    app._ac_suppressed = True
            finally:
                app._ac_updating = False
            return

        await super()._on_key(event)


class ChatLog(RichLog):
    """RichLog configured for chat output with markup support."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            highlight=True,
            markup=True,
            wrap=True,
            auto_scroll=True,
            *args,
            **kwargs,
        )


@dataclass
class AppContext:
    """Carries initialized state into the TUI."""

    config: Config = None
    llm: LLMClient = None
    agent: Agent = None
    session: Session = None
    shortcuts: ShortcutRegistry = None
    shortcut_ctx: ShortcutContext = None
    prompt: str = None
    _tool_functions: dict = field(default_factory=dict)


def build_context(
    config_path: str = None,
    model: str = None,
    agent_mode_flag: bool = False,
    no_stream: bool = False,
) -> AppContext:
    """Build the application context from CLI flags."""
    cfg = Config(config_path)
    if model:
        cfg._data["llm"]["model"] = model
    if no_stream:
        cfg._data["llm"]["stream"] = False

    # Validate API key — fall back to env var (consistent with cli.py)
    api_key = cfg.llm.get("api_key", "")
    if not api_key:
        api_key = os.environ.get("OPENAI_API_KEY", "")

    llm = LLMClient(
        api_key=api_key,
        model=cfg.llm.get("model", "gpt-4o"),
        base_url=cfg.llm.get("base_url", "https://api.openai.com/v1"),
        temperature=cfg.llm.get("temperature", 0.7),
        max_tokens=cfg.llm.get("max_tokens", 4096),
        stream=cfg.llm.get("stream", True),
    )

    history_path = os.path.expanduser(cfg.history.get("file", "~/.ai_cli_history.json"))
    session = Session(history_path)

    # Initialize tool registry using shared loader
    agent_tools = ToolRegistry()
    tool_functions = load_builtin_tools(agent_tools)

    agent = Agent(
        llm_client=llm,
        tool_registry=agent_tools if agent_mode_flag else None,
        system_prompt=cfg.agent.get("system_prompt", "You are a helpful AI assistant."),
        max_iterations=cfg.agent.get("max_iterations", 10),
        show_tool_calls=True,  # Always show tool calls in TUI
    )

    shortcuts = ShortcutRegistry()
    register_builtins(shortcuts)

    ctx = AppContext(
        config=cfg,
        llm=llm,
        agent=agent,
        session=session,
        shortcuts=shortcuts,
        _tool_functions=tool_functions,
    )

    def _enable_agent_mode():
        agent.tools = ToolRegistry()
        for name, func in tool_functions.items():
            # Re-register from persisted function mapping
            for schema in agent_tools.get_schemas():
                if schema["function"]["name"] == name:
                    agent.tools.register(
                        name=name,
                        func=func,
                        description=schema["function"]["description"],
                        parameters=schema["function"]["parameters"],
                    )
                    break

    def _disable_agent_mode():
        agent.tools = ToolRegistry()

    ctx.shortcut_ctx = ShortcutContext(
        session=session,
        config=cfg,
        agent=agent,
        shortcuts=shortcuts,
        enable_agent_mode=_enable_agent_mode,
        disable_agent_mode=_disable_agent_mode,
    )

    if agent_mode_flag:
        _enable_agent_mode()

    return ctx


class HelpProvider(Provider):
    """Command palette provider for help & shortcuts."""

    async def search(self, query: str) -> Hits:
        matcher = self.matcher(query)
        if not query or matcher.match("Help"):
            yield Hit(
                score=1,
                match_display="Help — show all commands",
                command=self._show_help_in_chat,
                help="Display all slash commands with explanations",
            )

    async def _show_help_in_chat(self) -> None:
        aishell = self.app
        lines = ["[bold white]Available Commands:[/]", ""]
        try:
            shortcuts = aishell.shortcut_ctx.shortcuts.get_all()
        except Exception as e:
            logger.error(f"Failed to get shortcuts: {e}", exc_info=True)
            aishell._write("[bold red]Shortcuts not available.[/]")
            aishell._write("")
            return
        for sc in shortcuts:
            alias_str = f" (/{', /'.join(sc.aliases)})" if sc.aliases else ""
            lines.append(f"  [bold cyan]/{sc.name}[/]{alias_str}")
            lines.append(f"    [dim]{sc.help_text}[/]")
            if sc.usage:
                lines.append(f"    [dim]Usage: {sc.usage}[/]")
            lines.append("")
        for line in lines:
            aishell._write(line)
        aishell._write("")

    async def discover(self) -> Hits:
        async for hit in self.search(""):
            yield hit


class AIShell(App):
    """Main Textual application for the AI CLI."""

    CSS_PATH = "tui.tcss"
    BINDINGS = [
        Binding("ctrl+c", "quit", "Quit", show=False),
    ]
    COMMANDS = {get_system_commands_provider, HelpProvider}
    COMMAND_PALETTE_DISPLAY = "功能和指令"

    DEFAULT_CSS = """
    Screen {
        width: 100%;
        height: 100%;
        border: none;
        padding: 0;
        margin: 0;
    }
    """

    def __init__(self, app_context: AppContext = None, **kwargs):
        super().__init__(**kwargs)
        self._app_ctx = app_context
        self._processing = False
        self._ac_updating = False
        self._ac_suppressed = False

    def compose(self) -> ComposeResult:
        yield Container(
            Static(id="header-bar", classes="header-bar"),
            Static(id="agent-bar", classes="agent-bar"),
            id="top-bar",
        )
        yield ChatLog(id="chat-log")
        yield Container(
            CommandAutocomplete(id="cmd-autocomplete"),
            CommandInput(id="input-bar", placeholder="Type a message or /help..."),
            id="input-container",
        )
        yield Container(
            Footer(),
            Static("AI CLI Framework v1.0", id="version-text", classes="version-text"),
            id="footer-row",
        )

    def on_mount(self) -> None:
        """Initialize from AppContext and display welcome."""
        self.config = self._app_ctx.config
        self.llm = self._app_ctx.llm
        self.agent = self._app_ctx.agent
        self.session = self._app_ctx.session
        self.shortcuts = self._app_ctx.shortcuts
        self.shortcut_ctx = self._app_ctx.shortcut_ctx

        self.chat_log = self.query_one("#chat-log", ChatLog)
        self.input_bar = self.query_one("#input-bar", CommandInput)
        self.autocomplete = self.query_one("#cmd-autocomplete", CommandAutocomplete)

        # Build command list for autocomplete
        cmd_list = []
        seen = set()
        for sc in self.shortcuts.get_all():
            if sc.name not in seen:
                seen.add(sc.name)
                cmd_list.append({
                    "name": sc.name,
                    "help": sc.help_text,
                    "aliases": sc.aliases,
                    "usage": sc.usage,
                })
        self.autocomplete.set_commands(cmd_list)

        # Force screen to fill the entire terminal and match background
        self.screen.styles.width = "100%"
        self.screen.styles.height = "100%"
        self.screen.styles.padding = (0, 0, 0, 0)
        self.screen.styles.margin = (0, 0, 0, 0)
        self.screen.styles.background = "#1e1e2e"

        self._update_header()
        self._update_agent_bar()
        self._write_welcome()
        self.input_bar.focus()

        # Handle single-prompt mode
        if self._app_ctx.prompt:
            self._process_agent_response(self._app_ctx.prompt)
            self._app_ctx.prompt = None

    def _update_header(self):
        model = self.config.llm.get("model", "gpt-4o")
        header = self.query_one("#header-bar", Static)
        header.update(f"AI CLI — {model}")

    def _update_agent_bar(self):
        agent_on = bool(self.agent.tools.get_schemas())
        agent_bar = self.query_one("#agent-bar", Static)
        if agent_on:
            agent_bar.update("[bold green]●[/] Agent mode: [bold]ON[/] — tools available.  Type [bold]/agent off[/] to disable")
        else:
            agent_bar.update("[dim]●[/] Agent mode: [dim]OFF[/] — chat only.  Type [bold]/agent on[/] to enable")

    def _write(self, text: str = "") -> None:
        self.chat_log.write(text, expand=True)

    def _write_user(self, text: str) -> None:
        self._write("")
        self._write(f"[bold blue on grey11] You: [/][white on grey11] {text} [/]")

    def _write_assistant(self) -> None:
        self._write("")
        self._write("[bold green on grey19] Assistant: [/]")

    def _write_welcome(self):
        self._write("")

    @on(Input.Changed, "#input-bar")
    def _on_input_changed(self, event: Input.Changed) -> None:
        """Update autocomplete visibility on input change."""
        if self._ac_updating or self._ac_suppressed:
            self._ac_suppressed = False
            return
        text = event.value.strip()
        if text.startswith("/"):
            self.autocomplete.filter_and_show(text)
        else:
            self.autocomplete.hide()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Handle Enter key in the input bar."""
        self.autocomplete.hide()
        text = event.value.strip()
        if not text or self._processing:
            return

        event.value = ""
        self.input_bar.disabled = True
        self._processing = True

        self._write_user(text)

        if text.startswith("/"):
            self._handle_shortcut(text)
        else:
            self._process_agent_response(text)

    def _handle_shortcut(self, text: str) -> None:
        """Process a slash command."""
        try:
            result = self.shortcuts.handle(self.shortcut_ctx, text)
        except SystemExit:
            self.exit()
            return

        if result is not None:
            self._write(result)
            self._write("")
            cmd_name = text.lstrip("/").split()[0]
            if cmd_name in ("clear", "cls"):
                self.chat_log.clear()
                self._write_welcome()
        else:
            self._write(f"[bold yellow]Warning:[/] Unknown command: '{text}'. Type /help for available commands.")
            self._write("")

        self.autocomplete.hide()
        self._update_header()
        self._update_agent_bar()
        self._processing = False
        self.input_bar.disabled = False
        self.input_bar.focus()

    def _process_agent_response(self, user_input: str) -> None:
        """Run the agent in a background thread and stream output."""
        self._stream_response(user_input)

    @work(exclusive=True, thread=True)
    def _stream_response(self, user_input: str) -> None:
        """Stream agent response with real-time tool-call visibility."""
        try:
            history = self.session.get_history()
            gen = self.agent.run(user_input, history=history)

            response_text = ""
            # Write tokens in batches for real-time feedback while avoiding
            # line-break issues from per-token writes (ISSUE #33 / #14)
            batch = ""
            BATCH_SIZE = 20  # characters per batch

            for token in gen:
                response_text += token
                batch += token
                if len(batch) >= BATCH_SIZE:
                    self.call_from_thread(self.chat_log.write, batch, expand=True)
                    batch = ""

            # Flush remaining batch
            if batch:
                self.call_from_thread(self.chat_log.write, batch, expand=True)

            self.call_from_thread(self._write_assistant)
            self.call_from_thread(self._write, "")

            # Save full conversation including tool interactions
            self.call_from_thread(
                self._save_conversation, user_input, response_text
            )

        except Exception as e:
            logger.error(f"Stream response error: {e}", exc_info=True)
            self.call_from_thread(self._error_and_resume, str(e))

    def _save_conversation(self, user_input: str, response_text: str) -> None:
        """Save conversation with full tool interaction history."""
        self.session.add_message("user", user_input)
        for msg in self.agent.last_messages:
            if msg.role in ("system", "user"):
                continue
            if msg.role == "assistant" and msg.tool_calls:
                self.session.add_message(
                    "assistant", msg.content or "",
                    tool_calls=msg.tool_calls,
                )
            elif msg.role == "tool":
                self.session.add_message(
                    "tool", msg.content,
                    tool_call_id=msg.tool_call_id,
                )
            elif msg.role == "assistant" and not msg.tool_calls:
                self.session.add_message("assistant", msg.content)
        self._processing = False
        self.input_bar.disabled = False
        self.autocomplete.hide()
        self.input_bar.focus()

    def _error_and_resume(self, error: str) -> None:
        self._write(f"[bold red]Error:[/] {error}")
        self._write("")
        self._processing = False
        self.input_bar.disabled = False
        self.autocomplete.hide()
        self.input_bar.focus()
