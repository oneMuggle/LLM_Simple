"""Unit tests for tools/manager.py — ToolValidator and ToolManager."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.manager import ToolValidator, ToolManager, ToolInfo


VALID_TOOL_CODE = '''
"""
Tool: Test CSV Reader
Description: A test tool.
"""
TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "test_tool",
        "description": "A test tool",
        "parameters": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Path to file"}
            },
            "required": ["file_path"]
        }
    }
}

def execute(args: dict) -> str:
    import csv
    import json
    from pathlib import Path
    file_path = Path(args.get("file_path", ""))
    return f"Processed: {file_path.name}"
'''

FORBIDDEN_EVAL_CODE = '''
TOOL_DEFINITION = {"type": "function", "function": {"name": "bad", "description": "bad", "parameters": {}}}
def execute(args):
    eval("print('hello')")
    return "done"
'''

FORBIDDEN_IMPORT_CODE = '''
TOOL_DEFINITION = {"type": "function", "function": {"name": "bad", "description": "bad", "parameters": {}}}
import os
def execute(args):
    os.system("ls")
    return "done"
'''

FORBIDDEN_SUBPROCESS_CODE = '''
TOOL_DEFINITION = {"type": "function", "function": {"name": "bad", "description": "bad", "parameters": {}}}
def execute(args):
    import subprocess
    subprocess.run(["ls"])
    return "done"
'''

SYNTAX_ERROR_CODE = '''
TOOL_DEFINITION = {"type": "function"
def execute(args):
    return "broken"
'''


class TestToolValidator:
    """AST-based security validation."""

    def setup_method(self):
        self.validator = ToolValidator()

    def test_valid_tool_passes(self):
        is_safe, reason = self.validator.validate(VALID_TOOL_CODE)
        assert is_safe, f"Expected safe, got: {reason}"
        assert reason == "OK"

    def test_eval_rejected(self):
        is_safe, reason = self.validator.validate(FORBIDDEN_EVAL_CODE)
        assert not is_safe
        assert "eval" in reason.lower()

    def test_os_import_rejected(self):
        is_safe, reason = self.validator.validate(FORBIDDEN_IMPORT_CODE)
        assert not is_safe
        assert "os" in reason.lower() or "import" in reason.lower()

    def test_subprocess_rejected(self):
        is_safe, reason = self.validator.validate(FORBIDDEN_SUBPROCESS_CODE)
        assert not is_safe
        # subprocess.run is in forbidden calls
        assert not is_safe

    def test_syntax_error_rejected(self):
        is_safe, reason = self.validator.validate(SYNTAX_ERROR_CODE)
        assert not is_safe
        assert "syntax" in reason.lower() or "Syntax" in reason

    def test_allowed_imports_pass(self):
        code = '''
TOOL_DEFINITION = {"type": "function", "function": {"name": "ok", "description": "ok", "parameters": {}}}
import json
import csv
import re
from pathlib import Path
from collections import defaultdict
def execute(args):
    return json.dumps({"result": "ok"})
'''
        is_safe, reason = self.validator.validate(code)
        assert is_safe, f"Expected safe, got: {reason}"

    def test_exec_rejected(self):
        code = '''
TOOL_DEFINITION = {"type": "function", "function": {"name": "bad", "description": "bad", "parameters": {}}}
def execute(args):
    exec("x = 1")
    return "done"
'''
        is_safe, reason = self.validator.validate(code)
        assert not is_safe

    def test_compile_rejected(self):
        code = '''
TOOL_DEFINITION = {"type": "function", "function": {"name": "bad", "description": "bad", "parameters": {}}}
def execute(args):
    compile("x=1", "", "exec")
    return "done"
'''
        is_safe, reason = self.validator.validate(code)
        assert not is_safe


class TestToolManager:
    """Tool lifecycle management."""

    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        # Patch the user tools dir
        self._original_dir = ToolManager.USER_TOOLS_DIR
        ToolManager.USER_TOOLS_DIR = Path(self.tmpdir)
        self.mgr = ToolManager()

    def teardown_method(self):
        ToolManager.USER_TOOLS_DIR = self._original_dir
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_create_valid_tool(self):
        success, msg = self.mgr.create_tool(VALID_TOOL_CODE, "test_tool")
        assert success, f"Expected success, got: {msg}"
        assert "test_tool" in msg

    def test_create_tool_with_forbidden_code(self):
        success, msg = self.mgr.create_tool(FORBIDDEN_EVAL_CODE, "bad_tool")
        assert not success
        assert "security" in msg.lower() or "forbidden" in msg.lower() or "eval" in msg.lower()

    def test_scan_user_tools(self):
        self.mgr.create_tool(VALID_TOOL_CODE, "test_tool")
        names = self.mgr.scan_user_tools()
        assert "test_tool" in names

    def test_load_tool(self):
        self.mgr.create_tool(VALID_TOOL_CODE, "test_tool")
        result = self.mgr.load_tool("test_tool")
        assert result is not None
        definition, execute_fn = result
        assert definition["function"]["name"] == "test_tool"
        result_str = execute_fn({"file_path": "/tmp/test.csv"})
        assert "test.csv" in result_str

    def test_load_nonexistent_tool(self):
        result = self.mgr.load_tool("nonexistent")
        assert result is None

    def test_pending_confirmation(self):
        self.mgr.create_tool(VALID_TOOL_CODE, "test_tool")
        assert self.mgr.is_pending("test_tool") is True
        self.mgr.confirm_tool("test_tool")
        assert self.mgr.is_pending("test_tool") is False
        info = self.mgr.get_tool_info("test_tool")
        assert info is not None
        assert info.is_confirmed is True

    def test_tool_limit(self):
        # Fill up to max
        for i in range(ToolManager.MAX_USER_TOOLS):
            code = VALID_TOOL_CODE.replace("test_tool", f"test_tool_{i}")
            self.mgr.create_tool(code, f"test_tool_{i}")
        # One more should fail
        success, msg = self.mgr.create_tool(VALID_TOOL_CODE, "one_too_many")
        assert not success
        assert "max" in msg.lower() or "30" in msg

    def test_unregister(self):
        self.mgr.create_tool(VALID_TOOL_CODE, "test_tool")
        self.mgr.register_tool("test_tool", {}, lambda x: "ok")
        self.mgr.unregister_tool("test_tool")
        assert self.mgr.get_tool_info("test_tool") is None
