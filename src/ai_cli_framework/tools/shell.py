"""Shell command execution tool for the agent."""

import subprocess
import os


def shell_exec(arguments: dict) -> str:
    """Execute a shell command and return the output."""
    command = arguments.get("command", "")
    timeout = arguments.get("timeout", 30)
    working_dir = arguments.get("working_dir")

    if not command:
        return "Error: No command provided"

    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=working_dir or os.getcwd(),
        )

        output_parts = []
        if result.stdout:
            output_parts.append(result.stdout.strip())
        if result.stderr:
            output_parts.append(f"[stderr]\n{result.stderr.strip()}")
        if result.returncode != 0:
            output_parts.append(f"[exit code: {result.returncode}]")

        return "\n".join(output_parts) if output_parts else "[No output]"
    except subprocess.TimeoutExpired:
        return f"Error: Command timed out after {timeout}s"
    except Exception as e:
        return f"Error executing command: {e}"


SHELL_TOOL_SCHEMA = {
    "name": "shell_exec",
    "function": shell_exec,
    "description": "Execute a shell command and return stdout/stderr output",
    "parameters": {
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "The shell command to execute",
            },
            "timeout": {
                "type": "integer",
                "description": "Timeout in seconds (default: 30)",
            },
            "working_dir": {
                "type": "string",
                "description": "Working directory for the command",
            },
        },
        "required": ["command"],
    },
}
