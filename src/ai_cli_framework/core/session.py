"""Session and conversation history management."""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ai_cli_framework.core.llm_client import LLMMessage


@dataclass
class Conversation:
    """A single conversation with message history."""

    id: str
    title: str = "New Conversation"
    messages: list[LLMMessage] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "messages": [
                {
                    "role": m.role,
                    "content": m.content,
                    "tool_call_id": m.tool_call_id,
                    "tool_calls": m.tool_calls,
                }
                for m in self.messages
            ],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Conversation":
        conv = cls(id=data["id"], title=data.get("title", "Untitled"))
        conv.messages = [
            LLMMessage(
                role=m["role"],
                content=m["content"],
                tool_call_id=m.get("tool_call_id"),
                tool_calls=m.get("tool_calls"),
            )
            for m in data.get("messages", [])
        ]
        return conv


class Session:
    """Manages conversations, history persistence, and session state."""

    def __init__(self, history_path: str = "~/.ai_cli_history.json"):
        self.history_path = Path(history_path).expanduser()
        self.conversations: list[Conversation] = []
        self.current_index: int = -1
        self._load_history()

    @property
    def current_conversation(self) -> Conversation | None:
        if 0 <= self.current_index < len(self.conversations):
            return self.conversations[self.current_index]
        return None

    def new_conversation(self, title: str = "New Conversation") -> Conversation:
        """Start a new conversation."""
        import uuid

        conv = Conversation(id=str(uuid.uuid4())[:8], title=title)
        self.conversations.append(conv)
        self.current_index = len(self.conversations) - 1
        return conv

    def add_message(self, role: str, content: str, **kwargs) -> None:
        """Add a message to the current conversation, creating one if needed."""
        conv = self.current_conversation
        if conv is None:
            conv = self.new_conversation()
        conv.messages.append(LLMMessage(role=role, content=content, **kwargs))
        self._auto_save()

    def clear_current(self) -> None:
        """Clear messages in the current conversation."""
        conv = self.current_conversation
        if conv:
            conv.messages.clear()

    def get_history(self) -> list[LLMMessage]:
        """Get messages from the current conversation."""
        conv = self.current_conversation
        if conv:
            return conv.messages
        return []

    def _load_history(self) -> None:
        """Load conversation history from file."""
        if not self.history_path.exists():
            return

        try:
            with open(self.history_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            max_entries = data.get("max_entries", 1000)
            self.conversations = [
                Conversation.from_dict(c) for c in data.get("conversations", [])
            ]
            self.current_index = data.get("current_index", -1)

            # Trim if over limit
            if len(self.conversations) > max_entries:
                self.conversations = self.conversations[-max_entries:]
                self.current_index = len(self.conversations) - 1
        except (json.JSONDecodeError, KeyError):
            pass

    def _auto_save(self) -> None:
        """Save conversation history to file."""
        try:
            self.history_path.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "max_entries": 1000,
                "current_index": self.current_index,
                "conversations": [c.to_dict() for c in self.conversations],
            }
            with open(self.history_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def save_to_file(self, filepath: str) -> None:
        """Save current conversation to a specific file."""
        conv = self.current_conversation
        if conv is None:
            return
        filepath = os.path.expanduser(filepath)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(conv.to_dict(), f, ensure_ascii=False, indent=2)

    def load_from_file(self, filepath: str) -> None:
        """Load a conversation from a file."""
        filepath = os.path.expanduser(filepath)
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        conv = Conversation.from_dict(data)
        self.conversations.append(conv)
        self.current_index = len(self.conversations) - 1
