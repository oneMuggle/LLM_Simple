"""Dynamic tool registry — all available tools with definitions and handlers.

Supports:
- Built-in tools (file, shell, web)
- Dynamic register/unregister of user tools
- Marketplace tool integration
- Skill tool injection
"""
from __future__ import annotations

import copy
import logging
from typing import Any, Callable

from tools.file_tools import FILE_TOOLS, execute_file_tool
from tools.shell_tools import SHELL_TOOLS, execute_shell_tool
from tools.web_tools import WEB_TOOLS, execute_web_tool

log = logging.getLogger(__name__)

# ── Built-in tools ───────────────────────────────────

_BUILTIN_TOOLS: list[dict[str, Any]] = [
    *FILE_TOOLS,
    *SHELL_TOOLS,
    *WEB_TOOLS,
]

_TOOL_EXECUTORS: dict[str, Callable] = {}

# ── Dynamic tools (registered at runtime) ────────────

_user_tools: list[dict[str, Any]] = []
_user_executors: dict[str, Callable] = {}


def _build_executors():
    """Map built-in tool names to their execute functions."""
    for tool_def in _BUILTIN_TOOLS:
        name = tool_def["function"]["name"]
        if name.startswith(("read_", "write_", "edit_", "list_", "search_", "check_")):
            _TOOL_EXECUTORS[name] = execute_file_tool
        elif name.startswith("run_"):
            _TOOL_EXECUTORS[name] = execute_shell_tool
        elif name.startswith("web_"):
            _TOOL_EXECUTORS[name] = execute_web_tool


_build_executors()


# ── Public API ───────────────────────────────────────

def get_all_tools(workspace: str = ".") -> list[dict[str, Any]]:
    """Get all tool definitions (built-in + user) with workspace injected."""
    all_tools = copy.deepcopy(_BUILTIN_TOOLS) + copy.deepcopy(_user_tools)
    for t in all_tools:
        desc = t["function"].get("description", "")
        t["function"]["description"] = desc.replace("{workspace}", workspace)
        props = t["function"].get("parameters", {}).get("properties", {})
        for key in ("file_path", "path", "script_path"):
            if key in props and "description" in props[key]:
                props[key]["description"] = props[key]["description"].replace(
                    "{workspace}", workspace,
                )
    return all_tools


def get_builtin_tools(workspace: str = ".") -> list[dict[str, Any]]:
    """Get only built-in tool definitions."""
    return copy.deepcopy(_BUILTIN_TOOLS)


def get_user_tools() -> list[dict[str, Any]]:
    """Get only user-registered tool definitions."""
    return copy.deepcopy(_user_tools)


def register_tool(definition: dict, executor: Callable) -> bool:
    """Register a new tool dynamically.

    Args:
        definition: OpenAI function-calling tool schema.
        executor: callable(name, args) -> str.

    Returns:
        True on success, False if tool name already exists.
    """
    name = definition.get("function", {}).get("name", "")
    if not name:
        log.warning("Cannot register tool without a name")
        return False

    # Check for conflicts
    if name in _TOOL_EXECUTORS or name in _user_executors:
        log.warning("Tool '%s' already registered", name)
        return False

    _user_tools.append(definition)
    _user_executors[name] = executor
    log.info("Registered user tool: %s", name)
    return True


def unregister_tool(name: str) -> bool:
    """Remove a dynamically registered tool.

    Args:
        name: Tool name to remove.

    Returns:
        True if unregistered, False if not found or built-in.
    """
    if name in _TOOL_EXECUTORS:
        log.warning("Cannot unregister built-in tool: %s", name)
        return False

    if name not in _user_executors:
        return False

    _user_executors.pop(name, None)
    for i, tool_def in enumerate(_user_tools):
        if tool_def.get("function", {}).get("name") == name:
            _user_tools.pop(i)
            log.info("Unregistered user tool: %s", name)
            return True

    return False


def list_tool_names() -> list[str]:
    """List all registered tool names (built-in + user)."""
    return sorted(list(_TOOL_EXECUTORS.keys()) + list(_user_executors.keys()))


def execute_tool(name: str, arguments: dict[str, Any]) -> str:
    """Execute a tool by name. Returns the result string."""
    # Check user tools first (they override built-ins)
    executor = _user_executors.get(name)
    if executor is not None:
        try:
            return executor(name, arguments)
        except Exception as e:
            log.exception("User tool %s failed", name)
            return f"Error: {type(e).__name__}: {e}"

    # Fall back to built-in
    executor = _TOOL_EXECUTORS.get(name)
    if executor is None:
        return f"Error: Unknown tool '{name}'"

    try:
        return executor(name, arguments)
    except Exception as e:
        log.exception("Tool %s failed", name)
        return f"Error: {type(e).__name__}: {e}"


def get_tool_handler(workspace: str = ".") -> Callable:
    """Return a handler function suitable for ChatWorker.

    Usage:
        handler = get_tool_handler(".")
        result = handler("read_file", {"file_path": "README.md"})
    """
    def handler(name: str, args: dict) -> str:
        return execute_tool(name, args)
    return handler
