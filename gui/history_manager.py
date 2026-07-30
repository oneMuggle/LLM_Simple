"""Session-based history management with context snapshots.

Replaces the old flat-file history system with:
- Session folders (grouped conversations by topic)
- Context snapshots for resuming work
- Index-based session tracking
- Token-aware chat loading
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


# ═══════════════════════════════════════════════════════
# Data types
# ═══════════════════════════════════════════════════════

@dataclass
class SessionMeta:
    """Metadata for a session folder."""
    name: str = ""
    display_name: str = ""
    created: str = ""
    last_active: str = ""
    model: str = ""
    workspace: str = ""
    message_count: int = 0
    estimated_tokens: int = 0
    chat_files: list[str] = field(default_factory=list)
    description: str = ""
    tags: list[str] = field(default_factory=list)


@dataclass
class ContextSnapshot:
    """Snapshot of session state for resuming work."""
    system_prompt_hash: str = ""
    workspace: str = ""
    active_skills: list[str] = field(default_factory=list)
    user_tools: list[str] = field(default_factory=list)
    conversation_summary: str = ""
    pending_tasks: list[str] = field(default_factory=list)
    completed_tasks: list[str] = field(default_factory=list)
    key_files_modified: list[str] = field(default_factory=list)
    tool_call_stats: dict[str, int] = field(default_factory=dict)
    last_saved: str = ""

    def to_dict(self) -> dict:
        return {
            "system_prompt_hash": self.system_prompt_hash,
            "workspace": self.workspace,
            "active_skills": self.active_skills,
            "user_tools": self.user_tools,
            "conversation_summary": self.conversation_summary,
            "pending_tasks": self.pending_tasks,
            "completed_tasks": self.completed_tasks,
            "key_files_modified": self.key_files_modified,
            "tool_call_stats": self.tool_call_stats,
            "last_saved": self.last_saved,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "ContextSnapshot":
        return cls(
            system_prompt_hash=d.get("system_prompt_hash", ""),
            workspace=d.get("workspace", ""),
            active_skills=d.get("active_skills", []),
            user_tools=d.get("user_tools", []),
            conversation_summary=d.get("conversation_summary", ""),
            pending_tasks=d.get("pending_tasks", []),
            completed_tasks=d.get("completed_tasks", []),
            key_files_modified=d.get("key_files_modified", []),
            tool_call_stats=d.get("tool_call_stats", {}),
            last_saved=d.get("last_saved", ""),
        )


# ═══════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════

def _sanitize_name(name: str) -> str:
    """Sanitize a session name for use as a folder name."""
    import re
    name = name.strip().lower()
    name = re.sub(r'[^\w\-]', '_', name)
    name = re.sub(r'_+', '_', name)
    return name.strip('_') or "untitled"


def _now_iso() -> str:
    """Current time as ISO-8601 string."""
    return datetime.now().isoformat()


# ═══════════════════════════════════════════════════════
# HistoryManager
# ═══════════════════════════════════════════════════════

class HistoryManager:
    """Session-based history management with context snapshots.

    Directory structure:
        history/
        ├── _index.json              ← all-session index
        ├── my_project/              ← session folder
        │   ├── session_meta.json    ← session metadata
        │   ├── context_snapshot.json ← resumable state
        │   ├── chat_20260727_143753.json
        │   └── chat_20260728_091200.json
        └── _quick_notes/            ← uncategorized
            └── ...
    """

    INDEX_FILE = "_index.json"
    META_FILE = "session_meta.json"
    SNAPSHOT_FILE = "context_snapshot.json"
    QUICK_NOTES = "_quick_notes"

    def __init__(self, history_root: str = ""):
        if history_root:
            self.root = Path(history_root)
        else:
            self.root = Path(__file__).resolve().parent.parent / "history"
        self.root.mkdir(parents=True, exist_ok=True)

        # Runtime state
        self.current_history: list[dict] = []
        self.current_chat_file: str = ""
        self.active_session: str = ""
        self._index: dict = {}

        self._load_index()

    # ── Index management ──────────────────────────────

    def _load_index(self):
        """Load or create the session index file."""
        index_path = self.root / self.INDEX_FILE
        if index_path.exists():
            try:
                self._index = json.loads(index_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                self._index = {}
        if "sessions" not in self._index:
            self._index["sessions"] = {}
        if "active_session" not in self._index:
            self._index["active_session"] = ""
        if "active_chat" not in self._index:
            self._index["active_chat"] = ""

        self.active_session = self._index.get("active_session", "")

    def _save_index(self):
        """Persist the index to disk."""
        index_path = self.root / self.INDEX_FILE
        index_path.write_text(
            json.dumps(self._index, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # ── Session folder management ─────────────────────

    def list_sessions(self) -> list[SessionMeta]:
        """List all session folders with metadata."""
        sessions: list[SessionMeta] = []
        for name, info in self._index.get("sessions", {}).items():
            session_dir = self.root / name
            # Load session_meta.json for richer info
            meta = SessionMeta(
                name=name,
                display_name=info.get("display_name", name),
                created=info.get("created", ""),
                last_active=info.get("last_active", ""),
                model=info.get("model", ""),
                workspace=info.get("workspace", ""),
                message_count=info.get("message_count", 0),
                estimated_tokens=info.get("estimated_tokens", 0),
                chat_files=info.get("chat_files", []),
            )

            # Load extra metadata from session_meta.json
            meta_path = session_dir / self.META_FILE
            if meta_path.exists():
                try:
                    extra = json.loads(meta_path.read_text(encoding="utf-8"))
                    meta.description = extra.get("description", "")
                    meta.tags = extra.get("tags", [])
                except (json.JSONDecodeError, OSError):
                    pass

            sessions.append(meta)

        # Sort by last_active descending
        sessions.sort(key=lambda s: s.last_active, reverse=True)
        return sessions

    def create_session(
        self, name: str, workspace: str = "", description: str = ""
    ) -> str:
        """Create a new session folder. Returns the session name (folder key)."""
        key = _sanitize_name(name)
        session_dir = self.root / key
        session_dir.mkdir(parents=True, exist_ok=True)

        now = _now_iso()

        # Create session metadata
        meta = {
            "session_name": key,
            "created": now,
            "last_active": now,
            "workspace": workspace,
            "description": description or name,
            "tags": [],
        }
        (session_dir / self.META_FILE).write_text(
            json.dumps(meta, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # Update index
        self._index["sessions"][key] = {
            "name": key,
            "display_name": name,
            "created": now,
            "last_active": now,
            "workspace": workspace,
            "message_count": 0,
            "estimated_tokens": 0,
            "chat_files": [],
        }
        self._index["active_session"] = key
        self.active_session = key
        self._save_index()

        # Initialize empty history
        self.current_history = []
        self.current_chat_file = ""

        return key

    def switch_session(self, session_name: str) -> bool:
        """Switch to a different session folder."""
        if session_name not in self._index.get("sessions", {}):
            return False

        # Save current chat before switching
        if self.current_history:
            self.save_current_chat()

        self._index["active_session"] = session_name
        self.active_session = session_name
        self._save_index()

        # Reset current state (caller should reload)
        self.current_history = []
        self.current_chat_file = ""
        return True

    def delete_session(self, session_name: str) -> bool:
        """Delete a session folder and all its contents."""
        if session_name not in self._index.get("sessions", {}):
            return False

        session_dir = self.root / session_name
        if session_dir.exists():
            import shutil
            shutil.rmtree(session_dir)

        del self._index["sessions"][session_name]
        if self._index.get("active_session") == session_name:
            remain = list(self._index["sessions"].keys())
            self._index["active_session"] = remain[0] if remain else ""
            self.active_session = self._index["active_session"]

        self._save_index()
        return True

    def rename_session(self, old_name: str, new_name: str) -> bool:
        """Rename a session folder."""
        if old_name not in self._index.get("sessions", {}):
            return False

        new_key = _sanitize_name(new_name)
        old_dir = self.root / old_name
        new_dir = self.root / new_key

        if new_dir.exists() and new_key != old_name:
            return False  # Name collision

        if old_dir.exists():
            old_dir.rename(new_dir)

        # Update index
        info = self._index["sessions"].pop(old_name)
        info["name"] = new_key
        info["display_name"] = new_name
        self._index["sessions"][new_key] = info

        if self._index.get("active_session") == old_name:
            self._index["active_session"] = new_key
            self.active_session = new_key

        self._save_index()
        return True

    # ── Chat file management ──────────────────────────

    def list_chats(self, session_name: str = "") -> list[str]:
        """List chat files in a session folder."""
        key = session_name or self.active_session
        if not key:
            return []

        session_dir = self.root / key
        if not session_dir.is_dir():
            return []

        chats = sorted(
            session_dir.glob("chat_*.json"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        return [str(c.name) for c in chats]

    def load_chat(
        self, filename: str, session_name: str = ""
    ) -> list[dict] | None:
        """Load a specific chat file."""
        key = session_name or self.active_session
        if not key:
            return None

        filepath = self.root / key / filename
        if not filepath.exists():
            return None

        try:
            data = json.loads(filepath.read_text(encoding="utf-8"))
            self.current_history = data if isinstance(data, list) else []
            self.current_chat_file = str(filepath)
            self._index["active_chat"] = filename
            self._save_index()
            return self.current_history
        except (json.JSONDecodeError, OSError) as e:
            print(f"Error loading chat: {e}")
            return None

    def save_current_chat(self, filepath: str = "") -> str:
        """Save the current conversation to a chat file."""
        if not self.current_history:
            return ""

        key = self.active_session
        if not key:
            # Auto-create a session
            key = self.create_session("quick_chat")
            self.active_session = key

        session_dir = self.root / key
        session_dir.mkdir(parents=True, exist_ok=True)

        if not filepath:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filepath = str(session_dir / f"chat_{timestamp}.json")

        path = Path(filepath)
        path.write_text(
            json.dumps(self.current_history, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        self.current_chat_file = str(path)

        # Update index
        filename = path.name
        sessions = self._index.setdefault("sessions", {})
        info = sessions.setdefault(key, {})
        info["last_active"] = _now_iso()
        info["message_count"] = len(self.current_history)
        info["estimated_tokens"] = self._estimate_current_tokens()

        chat_files = info.setdefault("chat_files", [])
        if filename not in chat_files:
            chat_files.append(filename)

        self._index["active_chat"] = filename
        self._save_index()

        return str(path)

    def add_record(self, record: dict):
        """Add a single message to the in-memory cache."""
        self.current_history.append(record)

    # ── Context snapshot ──────────────────────────────

    def save_context_snapshot(self, snapshot: ContextSnapshot):
        """Save a context snapshot for the active session."""
        key = self.active_session
        if not key:
            return

        snapshot.last_saved = _now_iso()
        session_dir = self.root / key
        session_dir.mkdir(parents=True, exist_ok=True)

        (session_dir / self.SNAPSHOT_FILE).write_text(
            json.dumps(snapshot.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def load_context_snapshot(self) -> ContextSnapshot | None:
        """Load the context snapshot for the active session."""
        key = self.active_session
        if not key:
            return None

        snap_path = self.root / key / self.SNAPSHOT_FILE
        if not snap_path.exists():
            return None

        try:
            data = json.loads(snap_path.read_text(encoding="utf-8"))
            return ContextSnapshot.from_dict(data)
        except (json.JSONDecodeError, OSError):
            return None

    def build_resume_prompt(self) -> str:
        """Build a resume prompt from the context snapshot.

        Injects a summary of previous work into the conversation so the
        model can continue where it left off.
        """
        snapshot = self.load_context_snapshot()
        if not snapshot:
            return ""

        parts = ["[Continuing previous session]\n"]

        if snapshot.conversation_summary:
            parts.append(f"Previous context: {snapshot.conversation_summary}")

        if snapshot.completed_tasks:
            parts.append(
                "Completed tasks:\n- "
                + "\n- ".join(snapshot.completed_tasks)
            )

        if snapshot.pending_tasks:
            parts.append(
                "Pending tasks:\n- "
                + "\n- ".join(snapshot.pending_tasks)
            )

        if snapshot.key_files_modified:
            parts.append(
                "Files modified: "
                + ", ".join(snapshot.key_files_modified)
            )

        return "\n\n".join(parts)

    # ── Legacy compatibility ──────────────────────────

    def refresh_file_list(self):
        """Refresh legacy flat-file list (for backward compatibility)."""
        self.history_file_list = []
        for root_dir in [self.root, self.root / self.QUICK_NOTES]:
            if not root_dir.is_dir():
                continue
            for file in sorted(
                root_dir.glob("*.json"),
                key=lambda x: os.path.getmtime(str(x)),
                reverse=True,
            ):
                if file.name.startswith("_"):
                    continue
                self.history_file_list.append(str(file))

    def load_history(self, index: int) -> bool:
        """Load a legacy history file by index."""
        self.refresh_file_list()
        try:
            if 0 <= index < len(self.history_file_list):
                address = self.history_file_list[index]
                self.current_chat_file = address
                with open(address, "r", encoding="utf-8") as f:
                    self.current_history = json.load(f)
                return True
        except Exception as e:
            print(f"Error loading history: {e}")
        return False

    def save_current_history(self, address: str = "") -> str | None:
        """Legacy save (delegates to save_current_chat)."""
        result = self.save_current_chat(address)
        return result if result else None

    # ── Helpers ───────────────────────────────────────

    def _estimate_current_tokens(self) -> int:
        """Estimate tokens in current history."""
        total = 0
        for msg in self.current_history:
            content = msg.get("content", "")
            if isinstance(content, str):
                total += max(1, round(len(content) / 4.0))
        return total
