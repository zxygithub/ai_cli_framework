"""Rich terminal display utilities."""

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.live import Live
from rich.text import Text
from rich.style import Style

# Global console for consistent formatting
console = Console()


def display_welcome():
    """Show the welcome banner."""
    banner = r"""
  [bold cyan]╔════════════════════════════════════╗
  ║     AI CLI Framework v1.0        ║
  ║  Type /help for commands         ║
  ╚════════════════════════════════════╝[/]
"""
    console.print(banner)


def display_assistant_header():
    """Display the assistant label before response."""
    console.print("[bold green]Assistant:[/]")


def display_streaming(text: str):
    """Print streaming text character by character with basic styling."""
    console.print(text, end="", highlight=True)
    # Ensure immediate flush for real-time streaming display
    console.file.flush()


def display_markdown(text: str):
    """Render markdown text in the terminal."""
    md = Markdown(text)
    console.print(md)


def display_error(message: str):
    """Display an error message."""
    console.print(f"[bold red]Error:[/] {message}")


def display_info(message: str):
    """Display an info message."""
    console.print(f"[dim]{message}[/]")


def display_tool_call(name: str, args: dict):
    """Display a tool call being executed."""
    import json
    args_str = json.dumps(args, ensure_ascii=False)
    console.print(f"  [yellow]⚙ {name}[/] [dim]({args_str})[/]")


def display_tool_result(result: str):
    """Display the result of a tool call."""
    lines = result.strip().split("\n")
    for line in lines[:10]:
        console.print(f"    [dim]{line}[/]")
    if len(lines) > 10:
        console.print(f"    [dim]... ({len(lines)} total lines)[/]")


def display_prompt():
    """Show the user input prompt."""
    return "[bold blue]You:[/] "


def display_warning(message: str):
    """Display a warning message."""
    console.print(f"[bold yellow]Warning:[/] {message}")


def display_success(message: str):
    """Display a success message."""
    console.print(f"[bold green]{message}[/]")
