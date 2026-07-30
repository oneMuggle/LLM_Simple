"""File operation tools — read, write, edit, list, search, syntax check."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any


# ── Tool Definitions (OpenAI format) ──────────────

FILE_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a file and return its content with line numbers.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Absolute or relative path to the file",
                    },
                    "offset": {
                        "type": "integer",
                        "description": "Line number to start reading from (1-based)",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of lines to read (default 100)",
                    },
                },
                "required": ["file_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write content to a file. Creates parent directories automatically. Overwrites existing files.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Path where the file will be written",
                    },
                    "content": {
                        "type": "string",
                        "description": "The full text content to write (UTF-8)",
                    },
                },
                "required": ["file_path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Make targeted text replacements in a file. More token-efficient than write_file for small changes.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Path to the file to edit",
                    },
                    "old_string": {
                        "type": "string",
                        "description": "EXACT text to find and replace (must match uniquely)",
                    },
                    "new_string": {
                        "type": "string",
                        "description": "Replacement text",
                    },
                    "replace_all": {
                        "type": "boolean",
                        "description": "Replace ALL occurrences (default: false)",
                    },
                },
                "required": ["file_path", "old_string", "new_string"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_directory",
            "description": "List files and directories at a given path.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Directory path to list",
                    },
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": "Search for a text pattern inside files in a directory (recursive). Returns matching file:line entries.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {
                        "type": "string",
                        "description": "Text or regex pattern to search for",
                    },
                    "path": {
                        "type": "string",
                        "description": "Directory to search in",
                    },
                    "file_pattern": {
                        "type": "string",
                        "description": "Glob pattern for file names, e.g. '*.py' (default: '*')",
                    },
                },
                "required": ["pattern", "path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_syntax",
            "description": "Check a Python file for syntax errors without executing it.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Path to the Python file to check",
                    },
                },
                "required": ["file_path"],
            },
        },
    },
]


# ── Tool Executor ─────────────────────────────────

def execute_file_tool(name: str, args: dict[str, Any]) -> str:
    """Execute a file operation tool and return the result."""
    if name == "read_file":
        return _read_file(args)
    elif name == "write_file":
        return _write_file(args)
    elif name == "edit_file":
        return _edit_file(args)
    elif name == "list_directory":
        return _list_directory(args)
    elif name == "search_files":
        return _search_files(args)
    elif name == "check_syntax":
        return _check_syntax(args)
    return f"Unknown file tool: {name}"


def _read_file(args: dict) -> str:
    path = Path(args["file_path"])
    if not path.exists():
        return f"ERROR: File not found: {args['file_path']}"
    if path.is_dir():
        return f"ERROR: Path is a directory: {args['file_path']}"
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return f"ERROR: Cannot read file: {e}"

    lines = text.splitlines()
    offset = int(args.get("offset", 1)) - 1  # convert to 0-based
    limit = int(args.get("limit", 100))
    if offset < 0:
        offset = 0

    selected = lines[offset:offset + limit]
    numbered = [f"{offset + i + 1:>6}\t{line}" for i, line in enumerate(selected)]
    result = "\n".join(numbered)
    if len(selected) < len(lines):
        result += f"\n\n... ({len(lines)} lines total, {len(selected)} shown)"
    return result


def _write_file(args: dict) -> str:
    path = Path(args["file_path"])
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(args["content"], encoding="utf-8")
        return f"SUCCESS: Written {path} ({len(args['content'])} chars)"
    except Exception as e:
        return f"ERROR: Cannot write file: {e}"


def _edit_file(args: dict) -> str:
    path = Path(args["file_path"])
    if not path.exists():
        return f"ERROR: File not found: {args['file_path']}"
    if path.is_dir():
        return f"ERROR: Cannot edit a directory: {args['file_path']}"

    old = args["old_string"]
    new = args["new_string"]
    replace_all = args.get("replace_all", False)

    if not old:
        return "ERROR: old_string cannot be empty"

    try:
        original = path.read_text(encoding="utf-8")
    except Exception as e:
        return f"ERROR: Cannot read file: {e}"

    count = original.count(old)
    if count == 0:
        return (
            f"ERROR: No match found. The text must match EXACTLY "
            f"(whitespace, indentation, line endings). "
            f"Use read_file to verify current content."
        )
    if count > 1 and not replace_all:
        return (
            f"WARNING: Found {count} matches. "
            f"Set replace_all=true to replace all, or make old_string more specific."
        )

    try:
        if replace_all:
            modified = original.replace(old, new)
            n = count
        else:
            modified = original.replace(old, new, 1)
            n = 1
        path.write_text(modified, encoding="utf-8")
        return f"SUCCESS: {n} replacement(s) in {path} ({len(old)}->{len(new)} chars)"
    except Exception as e:
        return f"ERROR: Cannot write file: {e}"


def _list_directory(args: dict) -> str:
    path = Path(args["path"])
    if not path.exists():
        return f"ERROR: Path not found: {args['path']}"
    if not path.is_dir():
        return f"ERROR: Not a directory: {args['path']}"

    try:
        items = []
        for item in sorted(path.iterdir()):
            prefix = "[DIR] " if item.is_dir() else "[FILE]"
            try:
                size = item.stat().st_size if item.is_file() else 0
                if size < 1024:
                    sz = f" ({size}B)"
                elif size < 1024 * 1024:
                    sz = f" ({size / 1024:.1f}KB)"
                else:
                    sz = f" ({size / 1024 / 1024:.1f}MB)"
            except OSError:
                sz = ""
            items.append(f"{prefix} {item.name}{sz}")
        return "\n".join(items) if items else "(empty directory)"
    except PermissionError:
        return f"ERROR: Permission denied: {args['path']}"
    except Exception as e:
        return f"ERROR: {e}"


def _search_files(args: dict) -> str:
    path = Path(args["path"])
    pattern = args["pattern"]
    glob_pat = args.get("file_pattern", "*")

    if not path.exists():
        return f"ERROR: Path not found: {args['path']}"

    try:
        matches = []
        for f in path.rglob(glob_pat):
            if not f.is_file():
                continue
            # Skip binary-looking files
            if f.suffix in (".pyc", ".pyo", ".so", ".dll", ".exe", ".bin", ".png", ".jpg"):
                continue
            try:
                content = f.read_text(encoding="utf-8", errors="replace")
                found_lines = []
                for i, line in enumerate(content.splitlines(), 1):
                    if pattern.lower() in line.lower():
                        found_lines.append(f"  {i}: {line.strip()[:120]}")
                        if len(found_lines) >= 3:  # max 3 matches per file
                            found_lines.append("  ...")
                            break
                if found_lines:
                    matches.append(f"{f}:")
                    matches.extend(found_lines)
            except Exception:
                continue

        if not matches:
            return f"No files found containing '{pattern}'"
        if len(matches) > 50:
            matches = matches[:50]
            matches.append(f"... (truncated)")
        return "\n".join(matches)
    except Exception as e:
        return f"ERROR: {e}"


def _check_syntax(args: dict) -> str:
    path = Path(args["file_path"])
    if not path.exists():
        return f"ERROR: File not found: {args['file_path']}"
    try:
        source = path.read_text(encoding="utf-8")
        compile(source, str(path), "exec")
        return "SUCCESS: Syntax check passed."
    except SyntaxError as e:
        return f"ERROR: Syntax error at line {e.lineno}: {e.msg}"
    except Exception as e:
        return f"ERROR: Cannot read file: {e}"
