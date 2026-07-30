#!/usr/bin/env python3
"""Example 5: Multi-turn tool-use loop — write code, run it, fix errors."""
import asyncio
import subprocess
import sys
sys.path.insert(0, "..")

from api import DeepSeekClient
from api.middleware import build_tool_prompt

# ── Tools ─────────────────────────────────────────

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write content to a file. Creates parent directories automatically.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "Path to the file"},
                    "content": {"type": "string", "description": "File content (UTF-8)"},
                },
                "required": ["file_path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_python",
            "description": "Run a Python script and return its output (stdout + stderr).",
            "parameters": {
                "type": "object",
                "properties": {
                    "script_path": {"type": "string", "description": "Path to .py file"},
                },
                "required": ["script_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_syntax",
            "description": "Check Python syntax without executing.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "Path to .py file"},
                },
                "required": ["file_path"],
            },
        },
    },
]


def handle_tool(name: str, args: dict) -> str:
    """Execute a tool and return the result."""
    if name == "write_file":
        path = args["file_path"]
        import os
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(args["content"])
        return f"SUCCESS: Written {path} ({len(args['content'])} chars)"

    elif name == "run_python":
        try:
            proc = subprocess.run(
                ["python3", args["script_path"]],
                capture_output=True, text=True, timeout=30,
            )
            out = proc.stdout.strip()
            err = proc.stderr.strip()
            result = out or "(no output)"
            if err:
                result += f"\n--- stderr ---\n{err}"
            return result
        except subprocess.TimeoutExpired:
            return "ERROR: Script timed out (>30s)"
        except Exception as e:
            return f"ERROR: {e}"

    elif name == "check_syntax":
        try:
            with open(args["file_path"], "r") as f:
                compile(f.read(), args["file_path"], "exec")
            return "SUCCESS: Syntax check passed."
        except SyntaxError as e:
            return f"ERROR: Line {e.lineno}: {e.msg}"

    return f"Unknown tool: {name}"


async def main():
    client = DeepSeekClient()

    messages = [
        {"role": "system", "content": build_tool_prompt()},
        {"role": "user", "content": "写一个Python脚本计算斐波那契数列前20项并打印，保存到 fib.py 然后运行验证"},
    ]

    response = await client.run_with_tools(
        messages, TOOLS, handle_tool,
        user_message="写一个Python脚本计算斐波那契数列前20项并打印，保存到 fib.py 然后运行验证",
        max_turns=8,
    )

    if response:
        print(f"\n{'='*50}")
        print(f"[Final Answer]")
        print(f"{'='*50}")
        print(response.content)
    else:
        print("Max turns exceeded — task may be incomplete.")


asyncio.run(main())
