#!/usr/bin/env python3
"""Textual TUI application for the AI CLI Framework."""

import os
from dataclasses import dataclass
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
from ai_cli_framework.core.llm_client import LLMClient
from ai_cli_framework.core.agent import Agent, ToolRegistry
from ai_cli_framework.core.session import Session
from ai_cli_framework.shortcuts.registry import ShortcutContext, ShortcutRegistry
from ai_cli_framework.shortcuts.builtins import register_builtins
from ai_cli_framework.tools.file_ops import FILE_TOOL_SCHEMAS
from ai_cli_framework.tools.shell import SHELL_TOOL_SCHEMA
from ai_cli_framework.tools.web_search import WEB_SEARCH_SCHEMA


class CommandAutocomplete(Static):
    """Dropdown panel that shows command suggestions."""

    DEFAULT_CSS = """
    CommandAutocomplete {
        dock: bottom;
        height: auto;
        max-height: 10;
        background: #313244;
        border: tall $accent 30%;
        padding: 0 1;
    }
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._commands: list[dict] = []
        self._selected_idx: int = 0
        self._matches: list[dict] = []
        self.display = False

    def set_commands(self, commands: list[dict]) -> None:
        """Set the full list of commands for autocompletion."""
        self._commands = commands

    def filter_and_show(self, query: str) -> None:
        """Filter commands by query and display the dropdown."""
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
            self.display = False
            return

        self._selected_idx = 0
        self._matches = matches
        self._render()
        self.display = True
        # Force layout refresh for the container
        self.refresh(layout=True)

    def _render(self) -> None:
        """Render matched commands as Rich text."""
        from rich.text import Text

        lines: list[Text] = []
        for i, m in enumerate(self._matches):
            line = Text()
            prefix = "▸ " if i == self._selected_idx else "  "
            line.append(prefix)
            line.append(f"/{m['name']}", style="bold green" if i == self._selected_idx else "cyan")
            line.append(" ")
            line.append(m["help"], style="dim")
            lines.append(line)

        if lines:
            result = Text("\n").join(lines)
        else:
            result = Text()
        self.update(result)

    def navigate(self, direction: int) -> str | None:
        """Move selection up (-1) or down (+1). Returns the selected command text."""
        if not self._matches:
            return None
        self._selected_idx = (self._selected_idx + direction) % len(self._matches)
        self._render()
        return f"/{self._matches[self._selected_idx]['name']}"

    def get_selected(self) -> str | None:
        """Get the currently selected command text."""
        if not hasattr(self, "_matches") or not self._matches:
            return None
        return f"/{self._matches[self._selected_idx]['name']}"

    def hide(self) -> None:
        """Hide the autocomplete panel."""
        self.display = False
        self._matches = []
        self._selected_idx = 0


class CommandInput(Input):
    """Input widget that intercepts ↑/↓/Tab/Esc for autocomplete navigation."""

    async def _on_key(self, event: events.Key) -> None:
        """Intercept navigation keys when autocomplete is visible."""
        ac_nav_keys = {"up", "down", "tab", "escape"}
        app = self.app
        ac_visible = hasattr(app, "autocomplete") and app.autocomplete.display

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
                elif event.key == "tab":
                    selected = app.autocomplete.get_selected()
                    if selected:
                        new_val = selected + " "
                        self.value = new_val
                        self.cursor_position = len(new_val)
                    app.autocomplete.hide()
                    # Suppress the next Changed event to prevent re-showing
                    app._ac_suppressed = True
                elif event.key == "escape":
                    app.autocomplete.hide()
            finally:
                app._ac_updating = False
            return

        # Call parent for normal key handling
        await super()._on_key(event)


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


class ChatLog(RichLog):
    """RichLog configured for chat output with markup support."""

    DEFAULT_CSS = """
    ChatLog {
        overflow-y: auto;
    }
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            highlight=True,
            markup=True,
            wrap=True,
            auto_scroll=True,
            min_width=1,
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

    agent_tools = ToolRegistry()
    setup_tools(agent_tools)

    # Build a map of tool name -> function for later registration
    tool_functions = {
        tool_def["name"]: tool_def["function"]
        for tool_def in FILE_TOOL_SCHEMAS
    }
    tool_functions[SHELL_TOOL_SCHEMA["name"]] = SHELL_TOOL_SCHEMA["function"]
    tool_functions[WEB_SEARCH_SCHEMA["name"]] = WEB_SEARCH_SCHEMA["function"]

    agent = Agent(
        llm_client=llm,
        system_prompt=cfg.agent.get("system_prompt", "You are a helpful AI assistant."),
        max_iterations=cfg.agent.get("max_iterations", 10),
    )

    shortcuts = ShortcutRegistry()
    register_builtins(shortcuts)

    ctx = AppContext(
        config=cfg,
        llm=llm,
        agent=agent,
        session=session,
        shortcuts=shortcuts,
    )
    ctx._tool_functions = tool_functions

    def _enable_agent_mode():
        for schema in agent_tools.get_schemas():
            func_info = schema["function"]
            func = tool_functions[func_info["name"]]
            agent.tools.register(
                name=func_info["name"],
                func=func,
                description=func_info["description"],
                parameters=func_info["parameters"],
            )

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
        except Exception:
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
        self._ac_updating = False  # Flag: skip autocomplete during programmatic input update
        self._ac_suppressed = False  # Flag: suppress next Changed event for autocomplete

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
        """Write text to the chat log."""
        self.chat_log.write(text)

    def _write_user(self, text: str) -> None:
        """Write user message right-aligned, no visible border."""
        width = self.console.width or 80
        lines = text.split("\n")
        max_len = max(Text(line).cell_len for line in lines) + 4  # +4 for "你："
        # ChatLog margin takes 6 chars (3 each side), leave 2 chars right margin
        indent = max(width - max_len - 8, 0)
        indent_str = " " * indent
        for i, line in enumerate(lines):
            t = Text()
            if i == 0:
                t.append(indent_str)
                t.append("你：", style="bold blue")
                t.append(line)
            else:
                t.append(indent_str + "    ")
                t.append(line)
            self.chat_log.write(t)

    def _write_assistant(self) -> None:
        """Write assistant label left-aligned."""
        self._write("[bold green]Assistant:[/]")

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
        """Stream agent response to the chat log."""
        try:
            history = self.session.get_history()
            gen = self.agent.run(user_input, history=history)

            self.call_from_thread(self._write_assistant)

            response_text = ""
            buffer = ""
            buffer_count = 0

            for token in gen:
                response_text += token
                buffer += token
                buffer_count += 1

                if buffer_count >= 10:
                    self.call_from_thread(self.chat_log.write, buffer)
                    buffer = ""
                    buffer_count = 0

            if buffer:
                self.call_from_thread(self.chat_log.write, buffer)

            # Add a newline after the response
            self.call_from_thread(self.chat_log.write, "")

            # Save to history on main thread
            self.call_from_thread(self._save_and_resume, user_input, response_text)

        except Exception as e:
            self.call_from_thread(self._error_and_resume, str(e))

    def _save_and_resume(self, user_input: str, response_text: str) -> None:
        """Save conversation history and re-enable input."""
        self.session.add_message("user", user_input)
        if response_text.strip():
            self.session.add_message("assistant", response_text)
        self._processing = False
        self.input_bar.disabled = False
        self.autocomplete.hide()
        self.input_bar.focus()

    def _error_and_resume(self, error: str) -> None:
        """Display error and re-enable input."""
        self._write(f"[bold red]Error:[/] {error}")
        self._write("")
        self._processing = False
        self.input_bar.disabled = False
        self.autocomplete.hide()
        self.input_bar.focus()
