"""Unit tests for gui/history_manager.py — session management and snapshots."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gui.history_manager import (
    HistoryManager, SessionMeta, ContextSnapshot,
    _sanitize_name, _now_iso,
)


class TestSanitize:
    """Session name sanitization."""

    def test_simple_name(self):
        assert _sanitize_name("My Project") == "my_project"

    def test_special_chars(self):
        assert _sanitize_name("Hello! @#$%^ World") == "hello_world"

    def test_multiple_spaces(self):
        assert _sanitize_name("a   b___c") == "a_b_c"

    def test_empty_name(self):
        assert _sanitize_name("!!!") == "untitled"


class TestHistoryManager:
    """Full history management workflow."""

    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.hm = HistoryManager(str(self.tmpdir))

    def teardown_method(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_creates_index_on_init(self):
        # Index is initialized in-memory but only persisted on first save
        assert self.hm._index is not None
        assert "sessions" in self.hm._index
        # After creating a session, index is persisted
        self.hm.create_session("Test")
        index_path = Path(self.tmpdir) / "_index.json"
        assert index_path.exists()

    def test_create_session(self):
        name = self.hm.create_session("Test Project", workspace="/tmp/test")
        assert name == "test_project"
        assert self.hm.active_session == "test_project"

    def test_list_sessions(self):
        self.hm.create_session("Session A")
        self.hm.create_session("Session B")
        sessions = self.hm.list_sessions()
        assert len(sessions) == 2
        names = [s.name for s in sessions]
        assert "session_a" in names
        assert "session_b" in names

    def test_switch_session(self):
        self.hm.create_session("First")
        self.hm.create_session("Second")
        assert self.hm.switch_session("first")
        assert self.hm.active_session == "first"

    def test_switch_nonexistent_session(self):
        assert not self.hm.switch_session("nonexistent")

    def test_rename_session(self):
        self.hm.create_session("Old Name")
        assert self.hm.rename_session("old_name", "New Name")
        sessions = self.hm.list_sessions()
        names = [s.name for s in sessions]
        assert "new_name" in names
        assert "old_name" not in names
        display = [s.display_name for s in sessions]
        assert "New Name" in display

    def test_delete_session(self):
        self.hm.create_session("To Delete")
        assert self.hm.delete_session("to_delete")
        assert len(self.hm.list_sessions()) == 0

    def test_add_and_save_chat(self):
        self.hm.create_session("Chat Test")
        self.hm.add_record({"role": "user", "content": "Hello"})
        self.hm.add_record({"role": "assistant", "content": "Hi!"})
        path = self.hm.save_current_chat()
        assert path
        assert Path(path).exists()
        # Check chat file list
        sessions = self.hm.list_sessions()
        assert len(sessions[0].chat_files) == 1

    def test_load_chat(self):
        self.hm.create_session("Load Test")
        self.hm.add_record({"role": "user", "content": "Test message"})
        self.hm.save_current_chat()
        chats = self.hm.list_chats()
        assert len(chats) == 1
        loaded = self.hm.load_chat(chats[0])
        assert loaded is not None
        assert len(loaded) == 1
        assert loaded[0]["content"] == "Test message"

    def test_chat_list_empty_for_new_session(self):
        self.hm.create_session("Empty")
        assert self.hm.list_chats() == []


class TestContextSnapshot:
    """Context snapshot save/load."""

    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.hm = HistoryManager(str(self.tmpdir))
        self.hm.create_session("Snapshot Test")

    def teardown_method(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_save_and_load_snapshot(self):
        snap = ContextSnapshot(
            workspace="/home/test/project",
            active_skills=["code-review", "summarize"],
            user_tools=["my_csv_tool"],
            conversation_summary="Working on auth module",
            pending_tasks=["Add unit tests", "Update docs"],
            completed_tasks=["Rewrite JWT logic"],
            key_files_modified=["src/auth.py", "tests/test_auth.py"],
            tool_call_stats={"write_file": 3, "read_file": 8},
        )
        self.hm.save_context_snapshot(snap)

        loaded = self.hm.load_context_snapshot()
        assert loaded is not None
        assert loaded.workspace == "/home/test/project"
        assert "code-review" in loaded.active_skills
        assert "my_csv_tool" in loaded.user_tools
        assert "auth module" in loaded.conversation_summary
        assert "Add unit tests" in loaded.pending_tasks
        assert "Rewrite JWT logic" in loaded.completed_tasks
        assert "src/auth.py" in loaded.key_files_modified
        assert loaded.tool_call_stats["write_file"] == 3

    def test_load_nonexistent_snapshot(self):
        snap = self.hm.load_context_snapshot()
        assert snap is None

    def test_build_resume_prompt(self):
        snap = ContextSnapshot(
            conversation_summary="Working on auth module refactoring",
            completed_tasks=["Task A", "Task B"],
            pending_tasks=["Task C"],
            key_files_modified=["src/auth.py"],
        )
        self.hm.save_context_snapshot(snap)
        prompt = self.hm.build_resume_prompt()
        assert "auth module" in prompt
        assert "Task A" in prompt
        assert "Task C" in prompt
        assert "src/auth.py" in prompt

    def test_build_resume_prompt_no_snapshot(self):
        prompt = self.hm.build_resume_prompt()
        assert prompt == ""


class TestLegacyCompatibility:
    """Legacy flat-file history methods."""

    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.hm = HistoryManager(str(self.tmpdir))

    def teardown_method(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_refresh_file_list(self):
        # Create a legacy-style chat file
        chat_file = Path(self.tmpdir) / "chat_20260101_120000.json"
        chat_file.write_text(json.dumps([
            {"role": "user", "content": "Legacy message"}
        ]))
        self.hm.refresh_file_list()
        assert len(self.hm.history_file_list) == 1
        assert "chat_20260101" in self.hm.history_file_list[0]

    def test_load_legacy_history(self):
        chat_file = Path(self.tmpdir) / "chat_20260101_120000.json"
        chat_file.write_text(json.dumps([
            {"role": "user", "content": "Legacy"}
        ]))
        self.hm.refresh_file_list()
        ok = self.hm.load_history(0)
        assert ok
        assert len(self.hm.current_history) == 1
        assert self.hm.current_history[0]["content"] == "Legacy"
