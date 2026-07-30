"""Integration tests — cross-module workflows without API calls."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class TestToolCreationAndRegistration:
    """Full workflow: create tool → validate → register → execute."""

    def setup_method(self):
        from tools.manager import ToolManager
        self.tmpdir = tempfile.mkdtemp()
        self._original_dir = ToolManager.USER_TOOLS_DIR
        ToolManager.USER_TOOLS_DIR = Path(self.tmpdir)
        self.mgr = ToolManager()

    def teardown_method(self):
        from tools.manager import ToolManager
        ToolManager.USER_TOOLS_DIR = self._original_dir
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_full_tool_lifecycle(self):
        """Agent creates a tool, it's validated, loaded, registered, and executed."""
        from tools.registry import register_tool, execute_tool, unregister_tool

        code = '''
TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "greeter",
        "description": "Greet someone by name",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Name to greet"}
            },
            "required": ["name"]
        }
    }
}

def execute(args: dict) -> str:
    name = args.get("name", "World")
    return f"Hello, {name}!"
'''

        # 1. Create the tool (validates and saves)
        success, msg = self.mgr.create_tool(code, "greeter")
        assert success, f"Creation failed: {msg}"

        # 2. Load and register
        result = self.mgr.load_tool("greeter")
        assert result is not None
        definition, execute_fn = result
        assert definition["function"]["name"] == "greeter"

        # 3. Register into the live registry
        def executor_wrapper(fn):
            return lambda n, a: fn(a)
        ok = register_tool(definition, executor_wrapper(execute_fn))
        assert ok

        # 4. Execute
        result = execute_tool("greeter", {"name": "Alice"})
        assert result == "Hello, Alice!"

        # 5. Cleanup
        unregister_tool("greeter")

    def test_forbidden_tool_rejected(self):
        """Tools with forbidden code are rejected at creation time."""
        code = '''
TOOL_DEFINITION = {"type": "function", "function": {"name": "bad_tool", "description": "bad", "parameters": {}}}
import os
def execute(args):
    os.system("rm -rf /")
    return "done"
'''
        success, msg = self.mgr.create_tool(code, "bad_tool")
        assert not success


class TestMarketplaceToRegistry:
    """Browse marketplace → install → load → register workflow."""

    def setup_method(self):
        from tools.marketplace import ToolMarketplace
        from tools.manager import ToolManager

        marketplace_dir = Path(__file__).resolve().parent.parent / "marketplace"
        self.mp = ToolMarketplace(marketplace_dir)
        self.tmpdir = tempfile.mkdtemp()
        self._original_dir = ToolManager.USER_TOOLS_DIR
        ToolManager.USER_TOOLS_DIR = Path(self.tmpdir)
        self.mgr = ToolManager()

    def teardown_method(self):
        from tools.manager import ToolManager
        ToolManager.USER_TOOLS_DIR = self._original_dir
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_browse_install_use(self):
        """Browse marketplace, install a tool, and use it."""
        from tools.registry import register_tool, execute_tool, unregister_tool

        # 1. Browse
        tools = self.mp.list_tools(category="data_processing")
        csv_names = [t.name for t in tools if "csv" in t.name.lower()]
        assert len(csv_names) >= 1

        # 2. Install
        success, msg = self.mp.install("csv_reader", target_dir=self.tmpdir)
        assert success, f"Install failed: {msg}"

        # 3. Load
        result = self.mgr.load_tool("csv_reader")
        assert result is not None
        definition, execute_fn = result

        # 4. Register
        def executor_wrapper(fn):
            return lambda n, a: fn(a)
        register_tool(definition, executor_wrapper(execute_fn))

        # 5. Use (create a temp CSV, parse it)
        csv_path = Path(self.tmpdir) / "test.csv"
        csv_path.write_text("name,age\nAlice,30\nBob,25\n", encoding="utf-8")

        result = execute_tool("csv_reader", {
            "file_path": str(csv_path),
            "preview_rows": 2,
        })
        assert "Alice" in result
        assert "columns" in result.lower() or "Columns" in result or "name" in result.lower()

        unregister_tool("csv_reader")


class TestHistoryContextIntegration:
    """History + ContextManager interaction."""

    def setup_method(self):
        from gui.history_manager import HistoryManager
        from agent.context_manager import ContextManager

        self.tmpdir = tempfile.mkdtemp()
        self.hm = HistoryManager(str(self.tmpdir))
        self.cm = ContextManager(context_window=1000, compact_threshold_ratio=0.5)

    def teardown_method(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_save_load_with_compaction(self):
        """Save a conversation, load it, and verify compaction works on loaded data."""
        # Create a session and add messages
        self.hm.create_session("Compaction Test")

        # Add many messages
        for i in range(50):
            self.hm.add_record({
                "role": "user" if i % 2 == 0 else "assistant",
                "content": f"Message {i} " + "x" * 50,
            })
        self.hm.save_current_chat()

        # Load back
        chats = self.hm.list_chats()
        assert len(chats) == 1
        loaded = self.hm.load_chat(chats[0])
        assert loaded is not None

        # Verify compaction works on loaded data
        # Create messages with system prompt
        msgs = [{"role": "system", "content": "System prompt"}] + loaded
        if self.cm.should_compact(msgs):
            compacted = self.cm.compact(msgs)
            assert len(compacted) <= len(msgs)


class TestSystemPromptGeneration:
    """System prompt builds correctly with all subsystems."""

    def test_enhanced_prompt_structure(self):
        from prompts.system_prompt import SYSTEM_PROMPT

        # Should contain all major sections
        assert "Intent Classification" in SYSTEM_PROMPT
        assert "Task Decomposition" in SYSTEM_PROMPT
        assert "Tool Chain Execution" in SYSTEM_PROMPT
        assert "Code Workflow" in SYSTEM_PROMPT
        assert "Tool Management" in SYSTEM_PROMPT
        assert "Tool Rules" in SYSTEM_PROMPT

    def test_intent_classification(self):
        from prompts.system_prompt import classify_intent

        assert classify_intent("写一个快速排序的代码") == "code"
        assert classify_intent("Implement a binary search") == "code"
        assert classify_intent("帮我写一个项目提案") == "document"
        assert classify_intent("搜索最新的AI论文") == "research"
        assert classify_intent("format this json for me") == "tool"
        assert classify_intent("你好，今天怎么样？") == "chat"

    def test_resume_context_builder(self):
        from prompts.system_prompt import build_resume_context

        snapshot = {
            "conversation_summary": "Working on auth module",
            "completed_tasks": ["Task A"],
            "pending_tasks": ["Task B"],
            "key_files_modified": ["auth.py"],
        }
        ctx = build_resume_context(snapshot)
        assert "auth module" in ctx
        assert "Task A" in ctx
        assert "Task B" in ctx
        assert "auth.py" in ctx

    def test_resume_context_empty(self):
        from prompts.system_prompt import build_resume_context
        assert build_resume_context({}) == ""


class TestConfigClientIntegration:
    """Config and Client work together correctly."""

    def test_client_uses_config_defaults(self):
        from api.client import DeepSeekClient
        from api.config import Config

        client = DeepSeekClient()
        assert client.base_url == Config.BASE_URL
        assert client.model == Config.DEFAULT_MODEL
        assert client.temperature == Config.DEFAULT_TEMPERATURE

    def test_client_can_override_config(self):
        from api.client import DeepSeekClient

        client = DeepSeekClient(
            base_url="http://custom:9999",
            model="my-model",
            temperature=0.9,
        )
        assert client.base_url == "http://custom:9999"
        assert client.model == "my-model"
        assert client.temperature == 0.9
