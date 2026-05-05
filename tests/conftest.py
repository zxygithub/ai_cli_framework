"""Shared test fixtures for AI CLI Framework."""

import os
import tempfile
from pathlib import Path

import pytest
import yaml


@pytest.fixture
def temp_config_file():
    """Create a temporary config YAML file for testing."""
    config_data = {
        "llm": {
            "provider": "openai",
            "api_key": "${TEST_API_KEY}",
            "model": "gpt-4o",
            "base_url": "https://api.openai.com/v1",
            "temperature": 0.7,
            "max_tokens": 4096,
            "stream": True,
        },
        "agent": {
            "max_iterations": 5,
            "system_prompt": "Test prompt",
        },
        "display": {
            "theme": "dark",
        },
        "history": {
            "file": "~/.test_history.json",
            "max_entries": 100,
        },
    }
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".yaml", delete=False
    ) as f:
        yaml.dump(config_data, f)
        path = f.name
    yield path
    os.unlink(path)


@pytest.fixture
def temp_config_file_with_env():
    """Config file that references an env var."""
    config_data = {
        "llm": {
            "api_key": "${TEST_API_KEY}",
            "model": "gpt-4o",
        },
    }
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".yaml", delete=False
    ) as f:
        yaml.dump(config_data, f)
        path = f.name
    os.environ["TEST_API_KEY"] = "test-key-12345"
    yield path
    os.unlink(path)
    del os.environ["TEST_API_KEY"]


@pytest.fixture
def temp_history_file():
    """Create a temporary history file path."""
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    os.unlink(path)  # Delete so Session creates fresh
    yield path
    if os.path.exists(path):
        os.unlink(path)


@pytest.fixture
def temp_dir():
    """Create a temporary directory for file tool tests."""
    with tempfile.TemporaryDirectory() as d:
        yield d


@pytest.fixture
def test_file(temp_dir):
    """Create a test file with known content."""
    path = os.path.join(temp_dir, "test.txt")
    content = "line 1\nline 2\nline 3\nline 4\nline 5\n"
    with open(path, "w") as f:
        f.write(content)
    return path, content
