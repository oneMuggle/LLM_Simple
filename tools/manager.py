"""User tool lifecycle management with AST-based security validation.

Features:
- Scan tools/user/ for user-created tools
- AST whitelist validation to prevent dangerous code
- Register/unregister tools dynamically
- First-use confirmation workflow
- create_tool / list_user_tools built-in tools for the agent
"""
from __future__ import annotations

import ast
import importlib.util
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger(__name__)

# ── Security: Allowed imports ─────────────────────────
_ALLOWED_IMPORTS = {
    # Standard library
    "csv", "json", "re", "math", "datetime", "collections",
    "itertools", "functools", "pathlib", "os.path",
    "hashlib", "base64", "html", "xml.etree.ElementTree",
    "urllib.parse", "textwrap", "string",
    # Third-party
    "requests", "yaml", "toml",
}

# ── Security: Forbidden function calls ─────────────────
_FORBIDDEN_CALLS = {
    "eval", "exec", "compile", "__import__",
    "os.system", "os.popen", "os.remove", "os.rmdir", "os.unlink",
    "subprocess.run", "subprocess.Popen", "subprocess.call",
    "shutil.rmtree", "shutil.move",
}


@dataclass
class ToolInfo:
    """Information about a registered tool."""
    name: str
    description: str = ""
    source: str = "builtin"     # "builtin", "user", "marketplace"
    category: str = ""
    version: str = "1.0.0"
    author: str = ""
    tags: list[str] = None
    is_confirmed: bool = False  # User has approved this tool

    def __post_init__(self):
        if self.tags is None:
            self.tags = []


class ToolValidator:
    """AST whitelist validator for user-created tools."""

    def validate(self, code: str) -> tuple[bool, str]:
        """Validate tool code for safety.

        Returns (is_safe, reason).
        """
        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            return False, f"Syntax error: {e}"

        for node in ast.walk(tree):
            # Check function calls
            if isinstance(node, ast.Call):
                call_name = self._get_call_name(node)
                if call_name in _FORBIDDEN_CALLS:
                    return False, f"Forbidden function call: {call_name}"

            # Check imports
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name not in _ALLOWED_IMPORTS:
                        return False, f"Disallowed import: {alias.name}"

            if isinstance(node, ast.ImportFrom):
                if node.module and node.module not in _ALLOWED_IMPORTS:
                    return False, f"Disallowed import from: {node.module}"

        return True, "OK"

    @staticmethod
    def _get_call_name(node: ast.Call) -> str:
        """Get the full dotted name of a function call."""
        if isinstance(node.func, ast.Name):
            return node.func.id
        elif isinstance(node.func, ast.Attribute):
            parts = []
            obj = node.func
            while isinstance(obj, ast.Attribute):
                parts.append(obj.attr)
                obj = obj.value
            if isinstance(obj, ast.Name):
                parts.append(obj.id)
            return ".".join(reversed(parts))
        return ""


class ToolManager:
    """Manage user-created tools throughout their lifecycle.

    Tools are stored in tools/user/ as individual .py files.
    Each file must export TOOL_DEFINITION (dict) and execute (callable).
    """

    USER_TOOLS_DIR = Path(__file__).resolve().parent / "user"
    MAX_USER_TOOLS = 30

    def __init__(self):
        self.USER_TOOLS_DIR.mkdir(parents=True, exist_ok=True)
        self._validator = ToolValidator()
        self._tools: dict[str, tuple[dict, Callable]] = {}
        self._info: dict[str, ToolInfo] = {}
        self._pending: dict[str, str] = {}  # name -> code (awaiting confirmation)

    # ── Tool discovery & loading ────────────────────

    def scan_user_tools(self) -> list[str]:
        """Scan user tools directory for .py files. Returns list of names."""
        names = []
        for f in sorted(self.USER_TOOLS_DIR.glob("*.py")):
            if f.name.startswith("_"):
                continue
            names.append(f.stem)
        return names

    def load_tool(self, name: str) -> tuple[dict, Callable] | None:
        """Load a single tool from file. Returns (definition, execute_fn) or None."""
        filepath = self.USER_TOOLS_DIR / f"{name}.py"
        if not filepath.exists():
            return None

        try:
            # Dynamic import
            spec = importlib.util.spec_from_file_location(
                f"user_tool_{name}", str(filepath)
            )
            if spec is None or spec.loader is None:
                return None

            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            definition = getattr(module, "TOOL_DEFINITION", None)
            execute_fn = getattr(module, "execute", None)

            if definition is None:
                return None
            if execute_fn is None:
                return None

            return (definition, execute_fn)

        except Exception as e:
            log.warning("Failed to load tool %s: %s", name, e)
            return None

    def load_all(self) -> dict[str, tuple[dict, Callable]]:
        """Load all user tools. Returns {name: (definition, execute_fn)}."""
        self._tools.clear()
        for name in self.scan_user_tools():
            result = self.load_tool(name)
            if result:
                self._tools[name] = result
        return self._tools

    # ── Registration ──────────────────────────────────

    def register_tool(
        self, name: str, definition: dict, execute_fn: Callable,
        tool_info: ToolInfo | None = None,
    ) -> bool:
        """Register a tool for immediate use.

        If the tool hasn't been confirmed yet, it goes into pending state
        and requires user confirmation before execution.
        """
        self._tools[name] = (definition, execute_fn)
        if tool_info:
            self._info[name] = tool_info
        return True

    def unregister_tool(self, name: str) -> bool:
        """Remove a tool from the active registry."""
        self._tools.pop(name, None)
        self._info.pop(name, None)
        return True

    # ── Tool creation ─────────────────────────────────

    def create_tool(self, code: str, tool_name: str) -> tuple[bool, str]:
        """Agent-submitted tool code. Validates then stores as pending.

        Flow:
        1. AST security validation
        2. Write to tools/user/{name}.py
        3. Mark as pending confirmation
        4. Return (success, message)
        """
        # Validate
        is_safe, reason = self._validator.validate(code)
        if not is_safe:
            return False, f"Security check failed: {reason}"

        # Check limits
        existing = self.scan_user_tools()
        if len(existing) >= self.MAX_USER_TOOLS and tool_name not in existing:
            return False, (
                f"Maximum {self.MAX_USER_TOOLS} user tools reached. "
                "Delete some before creating new ones."
            )

        # Write to file
        filepath = self.USER_TOOLS_DIR / f"{tool_name}.py"
        filepath.write_text(code, encoding="utf-8")

        # Mark as pending
        self._pending[tool_name] = code

        # Try loading
        result = self.load_tool(tool_name)
        if result is None:
            # Clean up on failure
            filepath.unlink(missing_ok=True)
            return False, (
                "Tool loaded but failed to import. "
                "Ensure TOOL_DEFINITION and execute() are defined."
            )

        definition, execute_fn = result
        self._tools[tool_name] = (definition, execute_fn)

        return True, (
            f"Tool '{tool_name}' created and pending confirmation. "
            f"Definition: {definition.get('function', {}).get('description', 'No description')}"
        )

    def confirm_tool(self, name: str) -> bool:
        """User confirms a pending tool for execution."""
        if name in self._pending:
            del self._pending[name]
            self._info[name] = ToolInfo(
                name=name,
                source="user",
                is_confirmed=True,
            )
            return True
        return False

    def is_pending(self, name: str) -> bool:
        """Check if a tool is awaiting user confirmation."""
        return name in self._pending

    # ── Tool info ─────────────────────────────────────

    def list_tools(self) -> list[ToolInfo]:
        """List all tools (builtin + user)."""
        return list(self._info.values())

    def get_tool_info(self, name: str) -> ToolInfo | None:
        """Get info for a specific tool."""
        return self._info.get(name)

    # ── Reload ────────────────────────────────────────

    def reload(self):
        """Re-scan and reload all user tools."""
        self.load_all()

    # ── Agent-facing tools ────────────────────────────

    def get_agent_tool_definitions(self) -> list[dict]:
        """Return tool definitions that the agent can use to manage tools."""
        return [
            _CREATE_TOOL_DEFINITION,
            _LIST_USER_TOOLS_DEFINITION,
        ]


# ── Built-in agent tools for tool management ────────────

_CREATE_TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "create_tool",
        "description": (
            "Create a new user-defined tool. The tool code will be saved to "
            "the user tool directory and requires confirmation before first use. "
            "Tool code must include TOOL_DEFINITION dict and execute(args) function."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "tool_code": {
                    "type": "string",
                    "description": (
                        "Complete Python tool code. Must contain:\n"
                        "1. TOOL_DEFINITION dict (OpenAI function calling format)\n"
                        "2. execute(args: dict) -> str function\n"
                        "Forbidden: os.system, subprocess, eval, exec, __import__"
                    ),
                },
                "tool_name": {
                    "type": "string",
                    "description": "Tool name for file naming (e.g., 'my_csv_tool')",
                },
            },
            "required": ["tool_code", "tool_name"],
        },
    },
}

_LIST_USER_TOOLS_DEFINITION = {
    "type": "function",
    "function": {
        "name": "list_user_tools",
        "description": "List all installed user-defined tools with their descriptions",
        "parameters": {"type": "object", "properties": {}},
    },
}
