"""Built-in shortcut commands."""

import os

from ai_cli_framework.shortcuts.registry import ShortcutContext, ShortcutRegistry


# ---------- Handler functions ----------

def cmd_exit(ctx: ShortcutContext, args: list[str]) -> str:
    """Exit the CLI."""
    raise SystemExit(0)


def cmd_quit(ctx: ShortcutContext, args: list[str]) -> str:
    """Exit the CLI."""
    raise SystemExit(0)


def cmd_help(ctx: ShortcutContext, args: list[str]) -> str:
    """Show help for available shortcuts."""
    shortcuts = ctx.shortcuts.get_all()

    lines = [
        "",
        "  [bold white]Available Shortcuts:[/]",
        "  " + "─" * 50,
    ]

    for sc in shortcuts:
        alias_str = f" (aliases: {', '.join('/' + a for a in sc.aliases)})" if sc.aliases else ""
        lines.append(f"  [bold cyan]/{sc.name}[/]{alias_str}")
        lines.append(f"    {sc.help_text}")
        if sc.usage:
            lines.append(f"    [dim]Usage: {sc.usage}[/dim]")
        lines.append("")

    lines.extend([
        "  [bold white]Tips:[/]",
        "  • Type your message directly to chat with the AI",
        "  • Use [bold cyan]/agent[/] to enable agent mode with tool access",
        "  • Use [bold cyan]/model <name>[/] to switch models"
    ])

    return "\n".join(lines)


def cmd_clear(ctx: ShortcutContext, args: list[str]) -> str:
    """Clear the current conversation history."""
    ctx.session.clear_current()
    return "[dim]Conversation history cleared.[/]"


def cmd_model(ctx: ShortcutContext, args: list[str]) -> str:
    """Switch the LLM model."""
    if not args:
        return f"[dim]Current model: [bold]{ctx.config.llm['model']}[/][/]"

    model_name = args[0]
    old_model = ctx.config.llm["model"]
    ctx.config._data["llm"]["model"] = model_name

    # Update the LLM client
    ctx.agent.llm.model = model_name

    return f"[dim]Model changed from [bold]{old_model}[/] to [bold]{model_name}[/][/]"


def cmd_system(ctx: ShortcutContext, args: list[str]) -> str:
    """View or set the system prompt."""
    if not args:
        prompt = ctx.config.agent.get("system_prompt", "")
        return f"[dim]System prompt:\n  {prompt}[/]"

    new_prompt = " ".join(args)
    ctx.config._data["agent"]["system_prompt"] = new_prompt
    ctx.agent.system_prompt = new_prompt
    return f"[dim]System prompt updated.[/]"


def cmd_save(ctx: ShortcutContext, args: list[str]) -> str:
    """Save the current conversation to a file."""
    if not args:
        return "[dim]Usage: /save <filename>[/]"

    filepath = args[0]
    ctx.session.save_to_file(filepath)
    return f"[dim]Conversation saved to [bold]{filepath}[/][/]"


def cmd_load(ctx: ShortcutContext, args: list[str]) -> str:
    """Load a conversation from a file."""
    if not args:
        return "[dim]Usage: /load <filename>[/]"

    filepath = args[0]
    try:
        ctx.session.load_from_file(filepath)
        return f"[dim]Conversation loaded from [bold]{filepath}[/][/]"
    except FileNotFoundError:
        return f"[red]Error: File not found: {filepath}[/]"
    except Exception as e:
        return f"[red]Error loading conversation: {e}[/]"


def cmd_tools(ctx: ShortcutContext, args: list[str]) -> str:
    """List available tools."""
    schemas = ctx.agent.tools.get_schemas()

    if not schemas:
        return "[dim]No tools registered.[/]"

    lines = [
        "",
        "  [bold white]Available Tools:[/]",
        "  " + "─" * 50,
    ]
    for schema in schemas:
        func = schema["function"]
        lines.append(f"  [bold green]{func['name']}[/]")
        lines.append(f"    {func.get('description', 'No description')}")
        lines.append("")

    lines.append(f"  [dim]Total: {len(schemas)} tool(s)[/]")
    return "\n".join(lines)


def cmd_agent(ctx: ShortcutContext, args: list[str]) -> str:
    """Toggle agent mode (tool use enabled)."""
    current = ctx.agent.tools.get_schemas() != []
    if args and args[0] in ("on", "enable"):
        if ctx.enable_agent_mode:
            ctx.enable_agent_mode()
        return "[dim]Agent mode [bold green]enabled[/]. Tools are now available.[/]"
    elif args and args[0] in ("off", "disable"):
        if ctx.disable_agent_mode:
            ctx.disable_agent_mode()
        return "[dim]Agent mode [bold red]disabled[/]. Running in chat-only mode.[/]"
    else:
        state = "[bold green]enabled[/]" if current else "[bold red]disabled[/]"
        return f"[dim]Agent mode is {state}. Use /agent on|off to toggle.[/]"


def cmd_config(ctx: ShortcutContext, args: list[str]) -> str:
    """Show current configuration."""
    cfg = {
        "model": ctx.config.llm["model"],
        "temperature": ctx.config.llm["temperature"],
        "max_tokens": ctx.config.llm["max_tokens"],
        "stream": ctx.config.llm["stream"],
        "agent_mode": bool(ctx.agent.tools.get_schemas()),
        "max_iterations": ctx.config.agent["max_iterations"],
    }

    lines = [
        "",
        "  [bold white]Current Configuration:[/]",
        "  " + "─" * 50,
    ]
    for k, v in cfg.items():
        lines.append(f"  [dim]{k}:[/] {v}")
    lines.append("")
    return "\n".join(lines)


# ---------- Register all shortcuts ----------

def register_builtins(registry: ShortcutRegistry):
    """Register all built-in shortcut commands."""
    registry.register(
        name="exit",
        handler=cmd_exit,
        help_text="Exit the CLI",
        aliases=["quit", "q"],
    )
    registry.register(
        name="help",
        handler=cmd_help,
        help_text="Show available commands and tips",
        aliases=["h", "?"],
    )
    registry.register(
        name="clear",
        handler=cmd_clear,
        help_text="Clear the current conversation history",
        aliases=["cls"],
    )
    registry.register(
        name="model",
        handler=cmd_model,
        help_text="View or switch the LLM model",
        usage="/model [model_name]",
    )
    registry.register(
        name="system",
        handler=cmd_system,
        help_text="View or set the system prompt",
        usage="/system [new_prompt]",
    )
    registry.register(
        name="save",
        handler=cmd_save,
        help_text="Save conversation to a file",
        usage="/save <filename>",
    )
    registry.register(
        name="load",
        handler=cmd_load,
        help_text="Load conversation from a file",
        usage="/load <filename>",
    )
    registry.register(
        name="tools",
        handler=cmd_tools,
        help_text="List available agent tools",
    )
    registry.register(
        name="agent",
        handler=cmd_agent,
        help_text="Toggle agent mode on/off",
        usage="/agent [on|off]",
    )
    registry.register(
        name="config",
        handler=cmd_config,
        help_text="Show current configuration",
        aliases=["cfg"],
    )
