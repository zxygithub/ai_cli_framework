"""Tests for Session and conversation persistence."""

import json
import os
import tempfile

import pytest

from ai_cli_framework.core.session import Session, Conversation
from ai_cli_framework.core.llm_client import LLMMessage


class TestConversation:
    """Test Conversation model."""

    def test_new_conversation(self):
        conv = Conversation(id="abc123", title="Test")
        assert conv.id == "abc123"
        assert conv.title == "Test"
        assert conv.messages == []

    def test_add_messages(self):
        conv = Conversation(id="abc")
        conv.messages.append(LLMMessage(role="user", content="hello"))
        conv.messages.append(LLMMessage(role="assistant", content="hi there"))
        assert len(conv.messages) == 2

    def test_serialize_roundtrip(self):
        conv = Conversation(id="abc", title="Test Conv")
        conv.messages.append(LLMMessage(role="user", content="hello"))
        conv.messages.append(
            LLMMessage(
                role="assistant",
                content="Let me check",
                tool_calls=[
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {"name": "search", "arguments": "{}"},
                    }
                ],
            )
        )
        conv.messages.append(
            LLMMessage(role="tool", content="result", tool_call_id="call_1")
        )

        data = conv.to_dict()
        restored = Conversation.from_dict(data)

        assert restored.id == conv.id
        assert restored.title == conv.title
        assert len(restored.messages) == 3
        assert restored.messages[0].role == "user"
        assert restored.messages[1].tool_calls is not None
        assert restored.messages[2].tool_call_id == "call_1"

    def test_from_dict_defaults(self):
        data = {"id": "x", "messages": [{"role": "user", "content": "hi"}]}
        conv = Conversation.from_dict(data)
        assert conv.title == "Untitled"


class TestSession:
    """Test Session management."""

    def test_new_session_creates_conversation(self, temp_history_file):
        session = Session(temp_history_file)
        conv = session.new_conversation("First")
        assert conv.title == "First"
        assert session.current_conversation is conv

    def test_add_message(self, temp_history_file):
        session = Session(temp_history_file)
        session.add_message("user", "hello")
        session.add_message("assistant", "hi")
        history = session.get_history()
        assert len(history) == 2
        assert history[0].role == "user"
        assert history[0].content == "hello"

    def test_add_message_with_tool_calls(self, temp_history_file):
        session = Session(temp_history_file)
        session.add_message(
            "assistant",
            "checking",
            tool_calls=[
                {
                    "id": "c1",
                    "type": "function",
                    "function": {"name": "search", "arguments": "{}"},
                }
            ],
        )
        history = session.get_history()
        assert len(history) == 1
        assert history[0].tool_calls is not None
        assert history[0].tool_calls[0]["id"] == "c1"

    def test_add_message_with_tool_result(self, temp_history_file):
        session = Session(temp_history_file)
        session.add_message("tool", "result data", tool_call_id="c1")
        history = session.get_history()
        assert len(history) == 1
        assert history[0].role == "tool"
        assert history[0].tool_call_id == "c1"
        assert history[0].content == "result data"

    def test_clear_current(self, temp_history_file):
        session = Session(temp_history_file)
        session.add_message("user", "hello")
        session.clear_current()
        assert session.get_history() == []

    def test_persistence_save_and_load(self, temp_history_file):
        session = Session(temp_history_file)
        session.add_message("user", "persist me")
        session.new_conversation("Second")
        session.add_message("user", "second conv")

        # Load fresh session from same file
        session2 = Session(temp_history_file)
        assert len(session2.conversations) == 2
        assert session2.conversations[0].messages[0].content == "persist me"
        assert session2.conversations[1].messages[0].content == "second conv"

    def test_save_to_file(self, temp_history_file):
        session = Session(temp_history_file)
        session.add_message("user", "export test")

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False
        ) as f:
            export_path = f.name

        try:
            session.save_to_file(export_path)
            with open(export_path, "r") as f:
                data = json.load(f)
            assert data["messages"][0]["content"] == "export test"
        finally:
            os.unlink(export_path)

    def test_load_from_file(self, temp_history_file):
        session = Session(temp_history_file)
        session.add_message("user", "original")

        # Export to file
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False
        ) as f:
            export_path = f.name
        session.save_to_file(export_path)

        # Load into new session
        session2 = Session(temp_history_file)
        session2.load_from_file(export_path)

        assert len(session2.conversations) == 1  # original from file + loaded
        loaded_conv = session2.conversations[-1]
        assert loaded_conv.messages[0].content == "original"

        os.unlink(export_path)

    def test_empty_history_file(self, temp_history_file):
        """Session handles an empty/missing history file gracefully."""
        # Create empty file
        with open(temp_history_file, "w") as f:
            f.write("")
        session = Session(temp_history_file)
        assert session.conversations == []
        assert session.current_conversation is None

    def test_corrupt_history_file(self, temp_history_file):
        """Session handles corrupt JSON gracefully."""
        with open(temp_history_file, "w") as f:
            f.write("{not valid json")
        session = Session(temp_history_file)
        assert session.conversations == []

    def test_current_conversation_none_when_empty(self, temp_history_file):
        session = Session(temp_history_file)
        assert session.current_conversation is None

    def test_auto_save_on_add_message(self, temp_history_file):
        session = Session(temp_history_file)
        session.add_message("user", "auto save test")
        assert os.path.exists(temp_history_file)
