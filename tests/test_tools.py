"""Tests for built-in tool implementations."""

import os
import tempfile

import pytest

from ai_cli_framework.tools.file_ops import file_read, file_write, file_list, file_search
from ai_cli_framework.tools.shell import shell_exec
from ai_cli_framework.tools.loader import load_builtin_tools
from ai_cli_framework.core.agent import ToolRegistry


class TestFileRead:
    """Test file_read tool."""

    def test_read_entire_file(self, test_file):
        path, content = test_file
        result = file_read({"path": path})
        assert result == content

    def test_read_with_offset_and_limit(self, test_file):
        path, _ = test_file
        result = file_read({"path": path, "offset": 2, "limit": 2})
        lines = result.strip().split("\n")
        assert len(lines) == 2
        assert lines[0] == "line 3"

    def test_read_nonexistent_file(self):
        result = file_read({"path": "/nonexistent/file.txt"})
        assert "Error" in result
        assert "not found" in result.lower()

    def test_read_with_tilde_expansion(self):
        result = file_read({"path": "~/nonexistent_test_file_xyz.txt"})
        # Should resolve tilde — file won't exist so expect error
        assert "Error" in result

    def test_read_offset_only(self, test_file):
        path, content = test_file
        result = file_read({"path": path, "offset": 4})
        lines = result.strip().split("\n")
        assert len(lines) == 1
        assert lines[0] == "line 5"


class TestFileWrite:
    """Test file_write tool."""

    def test_write_new_file(self, temp_dir):
        path = os.path.join(temp_dir, "new_file.txt")
        result = file_write({"path": path, "content": "hello world"})
        assert "Successfully wrote" in result
        with open(path, "r") as f:
            assert f.read() == "hello world"

    def test_write_creates_directories(self, temp_dir):
        path = os.path.join(temp_dir, "sub", "deep", "file.txt")
        result = file_write({"path": path, "content": "nested"})
        assert "Successfully wrote" in result
        assert os.path.exists(path)

    def test_write_overwrites_existing(self, temp_dir):
        path = os.path.join(temp_dir, "overwrite.txt")
        file_write({"path": path, "content": "original"})
        file_write({"path": path, "content": "updated"})
        with open(path, "r") as f:
            assert f.read() == "updated"


class TestFileList:
    """Test file_list tool."""

    def test_list_directory(self, temp_dir):
        # Create some test files
        for name in ["a.txt", "b.txt", "c.txt"]:
            open(os.path.join(temp_dir, name), "w").close()

        result = file_list({"path": temp_dir})
        assert "3 items" in result
        assert "a.txt" in result
        assert "b.txt" in result

    def test_list_empty_directory(self, temp_dir):
        result = file_list({"path": temp_dir})
        assert "empty" in result.lower()


class TestFileSearch:
    """Test file_search tool."""

    def test_search_by_pattern(self, temp_dir):
        for name in ["test_a.py", "test_b.py", "other.txt"]:
            open(os.path.join(temp_dir, name), "w").close()

        result = file_search({"pattern": "*.py", "path": temp_dir})
        assert "test_a.py" in result
        assert "test_b.py" in result
        assert "other.txt" not in result

    def test_search_no_matches(self, temp_dir):
        result = file_search({"pattern": "*.xyz", "path": temp_dir})
        assert "No files matching" in result


class TestShellExec:
    """Test shell_exec tool."""

    def test_simple_command(self):
        result = shell_exec({"command": "echo hello"})
        assert "hello" in result

    def test_command_with_exit_code(self):
        result = shell_exec({"command": "exit 1"})
        assert "exit code: 1" in result

    def test_empty_command(self):
        result = shell_exec({"command": ""})
        assert "Error" in result

    def test_timeout(self):
        result = shell_exec({"command": "sleep 10", "timeout": 1})
        assert "timed out" in result.lower()


class TestToolLoader:
    """Test shared tool loader."""

    def test_load_builtin_tools(self):
        registry = ToolRegistry()
        tool_functions = load_builtin_tools(registry)

        schemas = registry.get_schemas()
        schema_names = {s["function"]["name"] for s in schemas}

        assert "file_read" in schema_names
        assert "file_write" in schema_names
        assert "file_list" in schema_names
        assert "file_search" in schema_names
        assert "shell_exec" in schema_names
        assert "web_search" in schema_names
        assert len(tool_functions) == 6

    def test_loaded_tools_are_executable(self):
        registry = ToolRegistry()
        load_builtin_tools(registry)

        result = registry.execute("shell_exec", {"command": "echo test123"})
        assert "test123" in result
