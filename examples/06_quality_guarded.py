#!/usr/bin/env python3
"""Example 6: Full tool-use loop with ALL quality middleware enabled.

Demonstrates: NudgeGuard + CircuitBreaker + MicroCompactor working together
to prevent the three most common tool-calling failure modes:
1. Read-only loops (NudgeGuard)
2. Retry loops (CircuitBreaker)
3. Context overflow (MicroCompactor)
"""
import asyncio
import subprocess
import sys
sys.path.insert(0, "..")

from api import DeepSeekClient
from api.middleware import (
    build_tool_prompt,
    NudgeGuard,
    CircuitBreaker,
    MicroCompactor,
)

# ── Tools ─────────────────────────────────────────

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a file and return its content with line numbers.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string"},
                    "offset": {"type": "integer", "default": 0},
                    "limit": {"type": "integer", "default": 100},
                },
                "required": ["file_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write content to a file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["file_path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Make targeted text replacements in a file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string"},
                    "old_string": {"type": "string"},
                    "new_string": {"type": "string"},
                },
                "required": ["file_path", "old_string", "new_string"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_python",
            "description": "Run a Python script.",
            "parameters": {
                "type": "object",
                "properties": {
                    "script_path": {"type": "string"},
                },
                "required": ["script_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_directory",
            "description": "List files in a directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                },
                "required": ["path"],
            },
        },
    },
]


def handle_tool(name: str, args: dict) -> str:
    """Execute a tool and return the result."""
    import os

    if name == "read_file":
        path = args["file_path"]
        if not os.path.exists(path):
            return f"ERROR: File not found: {path}"
        offset = int(args.get("offset", 0))
        limit = int(args.get("limit", 100))
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        selected = lines[offset:offset + limit]
        numbered = [
            f"{offset + i + 1:>6}\t{line.rstrip()}"
            for i, line in enumerate(selected)
        ]
        return "\n".join(numbered)

    elif name == "write_file":
        path = args["file_path"]
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(args["content"])
        return f"SUCCESS: Written {path} ({len(args['content'])} chars)"

    elif name == "edit_file":
        path = args["file_path"]
        old = args["old_string"]
        new = args["new_string"]
        with open(path, "r", encoding="utf-8") as f:
            original = f.read()
        count = original.count(old)
        if count == 0:
            return f"ERROR: No match found for '{old[:60]}...'"
        if count > 1:
            return f"WARNING: {count} matches found. Make old_string more specific."
        modified = original.replace(old, new, 1)
        with open(path, "w", encoding="utf-8") as f:
            f.write(modified)
        return f"SUCCESS: 1 replacement in {path}"

    elif name == "run_python":
        try:
            proc = subprocess.run(
                ["python3", args["script_path"]],
                capture_output=True, text=True, timeout=30,
            )
            out = proc.stdout.strip() or "(no output)"
            if proc.stderr.strip():
                out += f"\n--- stderr ---\n{proc.stderr.strip()}"
            return out
        except subprocess.TimeoutExpired:
            return "ERROR: Script timed out"
        except Exception as e:
            return f"ERROR: {e}"

    elif name == "list_directory":
        path = args.get("path", ".")
        if not os.path.exists(path):
            return f"ERROR: Path not found: {path}"
        items = []
        for item in sorted(os.listdir(path)):
            full = os.path.join(path, item)
            prefix = "[DIR]" if os.path.isdir(full) else "[FILE]"
            items.append(f"{prefix} {item}")
        return "\n".join(items) if items else "(empty)"

    return f"Unknown tool: {name}"


async def main():
    client = DeepSeekClient()

    user_msg = "在当前目录写一个Python脚本 bubblesort.py，实现冒泡排序并测试，然后运行验证"

    messages = [
        {"role": "system", "content": build_tool_prompt()},
        {"role": "user", "content": user_msg},
    ]

    print("=" * 60)
    print("Running with ALL quality middleware enabled:")
    print("  - NudgeGuard:    prevents read-only loops")
    print("  - CircuitBreaker: prevents retry loops")
    print("  - MicroCompactor: prevents context overflow")
    print("=" * 60)

    response = await client.run_with_tools(
        messages, TOOLS, handle_tool,
        nudge=NudgeGuard(),
        breaker=CircuitBreaker(max_repeats=3),
        compactor=MicroCompactor(context_window=131072),
        user_message=user_msg,
        max_turns=10,
    )

    if response:
        print(f"\n[Final Answer]\n{response.content}")
    else:
        print("\nMax turns exceeded — task may need more steps.")


asyncio.run(main())
