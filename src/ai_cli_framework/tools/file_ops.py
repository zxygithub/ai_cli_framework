"""File system operations tool for the agent."""

import itertools
import os
from pathlib import Path


def file_read(arguments: dict) -> str:
    """Read a file from the filesystem."""
    filepath = os.path.expanduser(arguments.get("path", ""))
    offset = arguments.get("offset", 0)
    limit = arguments.get("limit")

    try:
        with open(filepath, "r", encoding="utf-8") as f:
            if offset:
                # Use itertools.islice for O(1) skip instead of O(n) readline loop
                f = itertools.islice(f, offset, None)
            if limit:
                lines = list(itertools.islice(f, limit))
                return "".join(lines)
            # f is an islice after offset skip, read remaining lines
            return "".join(f)
    except FileNotFoundError:
        return f"Error: File not found: {filepath}"
    except PermissionError:
        return f"Error: Permission denied: {filepath}"
    except Exception as e:
        return f"Error reading file: {e}"


def file_write(arguments: dict) -> str:
    """Write content to a file."""
    filepath = os.path.expanduser(arguments.get("path", ""))
    content = arguments.get("content", "")

    try:
        dirpath = os.path.dirname(filepath)
        if dirpath:
            os.makedirs(dirpath, exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
        return f"Successfully wrote to {filepath}"
    except Exception as e:
        return f"Error writing file: {e}"


def file_list(arguments: dict) -> str:
    """List files in a directory."""
    dirpath = os.path.expanduser(arguments.get("path", "."))

    try:
        entries = sorted(os.listdir(dirpath))
        result_lines = []
        for entry in entries:
            full_path = os.path.join(dirpath, entry)
            entry_type = "d" if os.path.isdir(full_path) else "f"
            result_lines.append(f"  [{entry_type}] {entry}")

        header = f"Contents of {dirpath} ({len(entries)} items):\n"
        return header + "\n".join(result_lines) if result_lines else f"{dirpath} is empty."
    except FileNotFoundError:
        return f"Error: Directory not found: {dirpath}"
    except Exception as e:
        return f"Error listing directory: {e}"


def file_search(arguments: dict) -> str:
    """Search for files matching a glob pattern."""
    pattern = arguments.get("pattern", "*")
    dirpath = os.path.expanduser(arguments.get("path", "."))

    try:
        import glob
        matches = sorted(glob.glob(os.path.join(dirpath, "**", pattern), recursive=True))
        if not matches:
            return f"No files matching '{pattern}' in {dirpath}"
        result = "\n".join(f"  {m}" for m in matches[:100])
        if len(matches) > 100:
            result += f"\n  ... and {len(matches) - 100} more"
        return result
    except Exception as e:
        return f"Error searching files: {e}"


FILE_TOOL_SCHEMAS = [
    {
        "name": "file_read",
        "function": file_read,
        "description": "Read a file from the filesystem",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Absolute or relative path to the file",
                },
                "offset": {
                    "type": "integer",
                    "description": "Line offset to start reading from",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of lines to read",
                },
            },
            "required": ["path"],
        },
    },
    {
        "name": "file_write",
        "function": file_write,
        "description": "Write content to a file, creating it if necessary",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Absolute or relative path to write to",
                },
                "content": {
                    "type": "string",
                    "description": "Content to write to the file",
                },
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "file_list",
        "function": file_list,
        "description": "List contents of a directory",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Directory path to list (default: current directory)",
                },
            },
            "required": [],
        },
    },
    {
        "name": "file_search",
        "function": file_search,
        "description": "Search for files matching a glob pattern",
        "parameters": {
            "type": "object",
            "properties": {
                "pattern": {
                    "type": "string",
                    "description": "Glob pattern to match (e.g., '*.py', 'test_*')",
                },
                "path": {
                    "type": "string",
                    "description": "Directory to search in (default: current directory)",
                },
            },
            "required": ["pattern"],
        },
    },
]
