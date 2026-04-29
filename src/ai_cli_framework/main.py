#!/usr/bin/env python3
"""Entry point for the AI CLI Framework."""

import sys

import click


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
@click.option(
    "--cli",
    is_flag=True,
    default=False,
    help="Use classic CLI instead of TUI",
)
def main(config, model, agent_mode_flag, prompt, no_stream, cli):
    """AI CLI Framework - Interactive LLM and Agent terminal interface."""
    if cli:
        from ai_cli_framework.cli import main as cli_main

        sys.argv = [a for a in sys.argv if a != "--cli"]
        cli_main(standalone_mode=False)
    else:
        from ai_cli_framework.tui import AIShell, build_context

        app_context = build_context(
            config_path=config,
            model=model,
            agent_mode_flag=agent_mode_flag,
            no_stream=no_stream,
        )
        app_context.prompt = prompt
        AIShell(app_context=app_context).run()


if __name__ == "__main__":
    main()
