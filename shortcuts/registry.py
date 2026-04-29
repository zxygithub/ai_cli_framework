"""Shortcut command registry for the CLI framework."""

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class Shortcut:
    """A registered shortcut command."""

    name: str
    handler: Callable[["ShortcutContext", list[str]], str | None]
    help_text: str
    usage: str = ""
    aliases: list[str] = field(default_factory=list)


@dataclass
class ShortcutContext:
    """Context passed to shortcut handlers, with hooks for state changes."""

    session: Any  # Session object
    config: Any   # Config object
    agent: Any    # Agent object
    shortcuts: Any = None  # ShortcutRegistry (set after init)

    # Callbacks for toggling agent mode
    enable_agent_mode: Callable[[], None] | None = None
    disable_agent_mode: Callable[[], None] | None = None


class ShortcutRegistry:
    """Registry for slash-command shortcuts."""

    def __init__(self):
        self._shortcuts: dict[str, Shortcut] = {}

    def register(
        self,
        name: str,
        handler: Callable,
        help_text: str,
        usage: str = "",
        aliases: list[str] | None = None,
    ):
        """Register a shortcut command."""
        cmd = Shortcut(
            name=name,
            handler=handler,
            help_text=help_text,
            usage=usage,
            aliases=aliases or [],
        )
        self._shortcuts[name] = cmd
        for alias in aliases or []:
            self._shortcuts[alias] = cmd

    def handle(self, ctx: ShortcutContext, text: str) -> str | None:
        """
        Check if text starts with a shortcut and handle it.
        Returns the handler result or None if not a shortcut.
        """
        if not text.startswith("/"):
            return None

        parts = text.split(maxsplit=1)
        command = parts[0].lstrip("/")
        args = parts[1].split() if len(parts) > 1 else []

        shortcut = self._shortcuts.get(command)
        if shortcut is None:
            return None

        return shortcut.handler(ctx, args)

    def get_all(self) -> list[Shortcut]:
        """Get all shortcuts (deduplicated by name)."""
        seen = set()
        result = []
        for cmd in self._shortcuts.values():
            if cmd.name not in seen:
                seen.add(cmd.name)
                result.append(cmd)
        return sorted(result, key=lambda s: s.name)
