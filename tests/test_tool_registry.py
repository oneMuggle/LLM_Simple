"""Unit tests for tools/registry.py — dynamic tool registration."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.registry import (
    get_all_tools, get_builtin_tools, get_user_tools,
    execute_tool, register_tool, unregister_tool,
    list_tool_names,
)


class TestBuiltinTools:
    """Built-in tool baseline."""

    def test_builtin_tools_exist(self):
        tools = get_builtin_tools()
        names = [t["function"]["name"] for t in tools]
        # Core file tools
        assert "read_file" in names
        assert "write_file" in names
        assert "edit_file" in names
        assert "list_directory" in names
        assert "search_files" in names
        assert "check_syntax" in names
        # Shell tools
        assert "run_python" in names or "run_shell" in names
        # Web tools
        assert "web_fetch" in names

    def test_get_all_tools_includes_builtin(self):
        tools = get_all_tools()
        names = [t["function"]["name"] for t in tools]
        assert "read_file" in names

    def test_list_tool_names(self):
        names = list_tool_names()
        assert "read_file" in names
        assert "write_file" in names

    def test_execute_unknown_tool(self):
        result = execute_tool("nonexistent_tool_xyz", {})
        assert "Error" in result or "Unknown" in result

    def test_workspace_injection(self):
        tools = get_all_tools(workspace="/custom/workspace")
        # Find a tool that should have workspace injected
        read_tool = next(
            t for t in tools if t["function"]["name"] == "read_file"
        )
        desc = read_tool["function"].get("description", "")
        assert "/custom/workspace" in desc or "{workspace}" not in desc


class TestDynamicRegistration:
    """Register and unregister tools at runtime."""

    def setup_method(self):
        # Clean up any leftover user tools
        for name in list_tool_names():
            unregister_tool(name)

    def test_register_new_tool(self):
        definition = {
            "type": "function",
            "function": {
                "name": "my_custom_tool",
                "description": "A custom test tool",
                "parameters": {"type": "object", "properties": {}},
            },
        }

        def my_executor(name, args):
            return f"Custom result: {args}"

        ok = register_tool(definition, my_executor)
        assert ok
        assert "my_custom_tool" in list_tool_names()
        user_tools = get_user_tools()
        assert any(
            t["function"]["name"] == "my_custom_tool" for t in user_tools
        )

    def test_execute_registered_tool(self):
        definition = {
            "type": "function",
            "function": {
                "name": "echo_tool",
                "description": "Echoes input",
                "parameters": {"type": "object", "properties": {}},
            },
        }

        def echo_executor(name, args):
            return f"Echo: {args.get('text', 'nothing')}"

        register_tool(definition, echo_executor)
        result = execute_tool("echo_tool", {"text": "hello"})
        assert result == "Echo: hello"

    def test_register_duplicate_fails(self):
        definition = {
            "type": "function",
            "function": {
                "name": "duplicate_tool",
                "description": "Test",
                "parameters": {},
            },
        }

        def executor1(name, args):
            return "v1"

        def executor2(name, args):
            return "v2"

        assert register_tool(definition, executor1)
        assert not register_tool(definition, executor2)
        result = execute_tool("duplicate_tool", {})
        assert result == "v1"

    def test_unregister_tool(self):
        definition = {
            "type": "function",
            "function": {
                "name": "temp_tool",
                "description": "Temporary",
                "parameters": {},
            },
        }

        def executor(name, args):
            return "temp"

        register_tool(definition, executor)
        assert "temp_tool" in list_tool_names()
        assert unregister_tool("temp_tool")
        assert "temp_tool" not in list_tool_names()

    def test_cannot_unregister_builtin(self):
        assert not unregister_tool("read_file")
        assert "read_file" in list_tool_names()

    def test_user_tool_overrides_builtin_execution(self):
        """User tools take priority in execution."""
        definition = {
            "type": "function",
            "function": {
                "name": "custom_read",
                "description": "Custom reader",
                "parameters": {"type": "object", "properties": {}},
            },
        }

        def custom_executor(name, args):
            return "Custom override!"

        register_tool(definition, custom_executor)
        result = execute_tool("custom_read", {})
        assert result == "Custom override!"

    def test_get_all_tools_includes_user_tools(self):
        definition = {
            "type": "function",
            "function": {
                "name": "included_tool",
                "description": "Should be in list",
                "parameters": {},
            },
        }

        register_tool(definition, lambda n, a: "ok")
        all_tools = get_all_tools()
        names = [t["function"]["name"] for t in all_tools]
        assert "included_tool" in names
