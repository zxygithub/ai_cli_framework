"""Tests for configuration loading and management."""

import os
import tempfile

import pytest
import yaml

from ai_cli_framework.core.config import Config, load_config, _resolve_env_vars


class TestEnvVarResolution:
    """Test environment variable resolution in config values."""

    def test_simple_env_var(self):
        os.environ["TEST_VAR"] = "resolved_value"
        result = _resolve_env_vars("${TEST_VAR}")
        assert result == "resolved_value"
        del os.environ["TEST_VAR"]

    def test_env_var_in_string(self):
        os.environ["NAME"] = "World"
        result = _resolve_env_vars("Hello, ${NAME}!")
        assert result == "Hello, World!"
        del os.environ["NAME"]

    def test_missing_env_var_returns_empty(self):
        result = _resolve_env_vars("${NONEXISTENT_VAR}")
        assert result == ""

    def test_nested_dict_resolution(self):
        os.environ["KEY"] = "secret"
        data = {"auth": {"token": "${KEY}"}, "host": "localhost"}
        result = _resolve_env_vars(data)
        assert result["auth"]["token"] == "secret"
        assert result["host"] == "localhost"
        del os.environ["KEY"]

    def test_list_resolution(self):
        os.environ["A"] = "1"
        os.environ["B"] = "2"
        data = ["${A}", "${B}", "static"]
        result = _resolve_env_vars(data)
        assert result == ["1", "2", "static"]
        del os.environ["A"]
        del os.environ["B"]

    def test_non_string_passthrough(self):
        assert _resolve_env_vars(42) == 42
        assert _resolve_env_vars(True) is True
        assert _resolve_env_vars(None) is None


class TestLoadConfig:
    """Test config file loading."""

    def test_load_valid_config(self, temp_config_file_with_env):
        config = load_config(temp_config_file_with_env)
        assert config["llm"]["api_key"] == "test-key-12345"
        assert config["llm"]["model"] == "gpt-4o"

    def test_load_nonexistent_file(self):
        with pytest.raises(FileNotFoundError):
            load_config("/nonexistent/path/config.yaml")


class TestConfigSingleton:
    """Test Config class behavior."""

    def test_singleton_returns_same_instance(self, temp_config_file):
        c1 = Config(temp_config_file)
        c2 = Config()
        assert c1 is c2

    def test_reload(self, temp_config_file):
        c = Config(temp_config_file)
        assert c.llm["model"] == "gpt-4o"
        # Modify the config file
        with open(temp_config_file, "w") as f:
            yaml.dump({"llm": {"model": "gpt-3.5-turbo", "api_key": "key"}}, f)
        c.reload()
        assert c.llm["model"] == "gpt-3.5-turbo"

    def test_reload_with_new_path(self, temp_config_file, temp_config_file_with_env):
        c = Config(temp_config_file)
        c.reload(temp_config_file_with_env)
        assert c.llm["api_key"] == "test-key-12345"

    def test_get_nested_keys(self, temp_config_file):
        c = Config(temp_config_file)
        assert c.get("llm.model") == "gpt-4o"
        assert c.get("agent.max_iterations") == 5
        assert c.get("nonexistent.key") is None
        assert c.get("nonexistent.key", "default") == "default"

    def test_property_access(self, temp_config_file):
        c = Config(temp_config_file)
        assert c.llm["model"] == "gpt-4o"
        assert c.agent["max_iterations"] == 5
        assert c.display["theme"] == "dark"
        assert c.history["max_entries"] == 100
