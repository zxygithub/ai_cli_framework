"""Tests for shortcut registry and built-in commands."""

import pytest

from ai_cli_framework.shortcuts.registry import ShortcutContext, ShortcutRegistry
from ai_cli_framework.shortcuts.builtins import register_builtins


class TestShortcutRegistry:
    """Test shortcut command registration and handling."""

    def test_register_and_handle(self):
        registry = ShortcutRegistry()

        def my_handler(ctx, args):
            return f"handled: {args}"

        registry.register(
            name="test",
            handler=my_handler,
            help_text="A test command",
            usage="/test [args]",
        )

        ctx = ShortcutContext(session=None, config=None, agent=None)
        ctx.shortcuts = registry

        result = registry.handle(ctx, "/test arg1 arg2")
        assert result == "handled: ['arg1', 'arg2']"

    def test_handle_non_shortcut(self):
        registry = ShortcutRegistry()
        ctx = ShortcutContext(session=None, config=None, agent=None)
        ctx.shortcuts = registry
        assert registry.handle(ctx, "not a command") is None

    def test_handle_unknown_shortcut(self):
        registry = ShortcutRegistry()
        ctx = ShortcutContext(session=None, config=None, agent=None)
        ctx.shortcuts = registry
        assert registry.handle(ctx, "/nonexistent") is None

    def test_alias_handling(self):
        registry = ShortcutRegistry()
        handler_called = []

        def handler(ctx, args):
            handler_called.append(args)
            return "ok"

        registry.register(
            name="original",
            handler=handler,
            help_text="Original command",
            aliases=["o", "orig"],
        )

        ctx = ShortcutContext(session=None, config=None, agent=None)
        ctx.shortcuts = registry

        assert registry.handle(ctx, "/original arg") == "ok"
        assert registry.handle(ctx, "/o arg") == "ok"
        assert registry.handle(ctx, "/orig arg") == "ok"
        assert len(handler_called) == 3

    def test_get_all_deduplicates(self):
        registry = ShortcutRegistry()

        def h(ctx, args): return ""

        registry.register(name="cmd", handler=h, help_text="Cmd", aliases=["c"])
        all_cmds = registry.get_all()
        # Should only have one entry (cmd), not two
        assert len(all_cmds) == 1
        assert all_cmds[0].name == "cmd"

    def test_register_multiple_commands(self):
        registry = ShortcutRegistry()

        def h1(ctx, args): return "1"
        def h2(ctx, args): return "2"

        registry.register(name="one", handler=h1, help_text="One")
        registry.register(name="two", handler=h2, help_text="Two")

        all_cmds = registry.get_all()
        assert len(all_cmds) == 2


class TestBuiltinShortcuts:
    """Test built-in shortcut commands."""

    def _make_ctx(self, session=None, config=None, agent=None):
        registry = ShortcutRegistry()
        register_builtins(registry)
        ctx = ShortcutContext(
            session=session,
            config=config,
            agent=agent,
            shortcuts=registry,
        )
        return ctx

    def test_help_command(self):
        ctx = self._make_ctx()
        result = ctx.shortcuts.handle(ctx, "/help")
        assert result is not None
        assert "Available Shortcuts" in result or "help" in result.lower()

    def test_help_alias_h(self):
        ctx = self._make_ctx()
        result = ctx.shortcuts.handle(ctx, "/h")
        assert result is not None

    def test_help_alias_question(self):
        ctx = self._make_ctx()
        result = ctx.shortcuts.handle(ctx, "/?")
        assert result is not None

    def test_model_view_no_args(self):
        """/model with no args shows current model."""
        from ai_cli_framework.core.config import Config
        import tempfile
        import yaml
        import os

        config_data = {"llm": {"model": "gpt-4o", "api_key": "k"}}
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            yaml.dump(config_data, f)
            path = f.name

        try:
            cfg = Config(path)
            ctx = self._make_ctx(config=cfg)
            result = ctx.shortcuts.handle(ctx, "/model")
            assert "gpt-4o" in result
        finally:
            os.unlink(path)

    def test_save_no_args_shows_usage(self):
        ctx = self._make_ctx()
        result = ctx.shortcuts.handle(ctx, "/save")
        assert result is not None
        assert "Usage" in result or "usage" in result.lower()

    def test_load_no_args_shows_usage(self):
        ctx = self._make_ctx()
        result = ctx.shortcuts.handle(ctx, "/load")
        assert result is not None
        assert "Usage" in result or "usage" in result.lower()

    def test_config_command(self):
        from ai_cli_framework.core.config import Config
        import tempfile
        import yaml
        import os

        config_data = {
            "llm": {"model": "test-model", "temperature": 0.5, "max_tokens": 100, "stream": True, "api_key": "k"},
            "agent": {"max_iterations": 5},
        }
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            yaml.dump(config_data, f)
            path = f.name

        try:
            cfg = Config(path)
            ctx = self._make_ctx(config=cfg)
            result = ctx.shortcuts.handle(ctx, "/config")
            assert "test-model" in result
            assert "0.5" in result
        finally:
            os.unlink(path)
