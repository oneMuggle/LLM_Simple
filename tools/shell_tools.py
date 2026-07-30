"""Shell execution tools — run commands and Python scripts."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

SHELL_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "run_shell",
            "description": "Run a shell command and return its output (stdout + stderr). Timeout: 60s.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "Shell command to execute",
                    },
                    "working_dir": {
                        "type": "string",
                        "description": "Working directory (default: current directory)",
                    },
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_python",
            "description": "Run a Python script and return its output (stdout + stderr). Timeout: 120s.",
            "parameters": {
                "type": "object",
                "properties": {
                    "script_path": {
                        "type": "string",
                        "description": "Path to the Python script to execute",
                    },
                    "args": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional command-line arguments",
                    },
                },
                "required": ["script_path"],
            },
        },
    },
]


def execute_shell_tool(name: str, args: dict[str, Any]) -> str:
    """Execute a shell tool and return the result."""
    if name == "run_shell":
        return _run_shell(args)
    elif name == "run_python":
        return _run_python(args)
    return f"Unknown shell tool: {name}"


def _run_shell(args: dict) -> str:
    command = args["command"]
    cwd = args.get("working_dir", ".")
    try:
        proc = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=60,
            cwd=cwd,
        )
        output = proc.stdout.strip()
        if proc.stderr.strip():
            output += "\n--- stderr ---\n" + proc.stderr.strip()
        if not output:
            output = "(no output)"
        if len(output) > 5000:
            output = output[:5000] + "\n... (truncated)"
        return output
    except subprocess.TimeoutExpired:
        return "ERROR: Command timed out (>60s)"
    except Exception as e:
        return f"ERROR: {e}"


def _run_python(args: dict) -> str:
    script_path = Path(args["script_path"])
    if not script_path.exists():
        return f"ERROR: Script not found: {args['script_path']}"
    cmd_args = args.get("args", [])
    cmd = [sys.executable, str(script_path)] + list(cmd_args)
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120,
            cwd=str(script_path.parent),
        )
        output = proc.stdout.strip()
        if proc.stderr.strip():
            output += "\n--- stderr ---\n" + proc.stderr.strip()
        if not output:
            output = "(no output)"
        if len(output) > 5000:
            output = output[:5000] + "\n... (truncated)"
        return output
    except subprocess.TimeoutExpired:
        return "ERROR: Script timed out (>120s)"
    except Exception as e:
        return f"ERROR: {e}"
