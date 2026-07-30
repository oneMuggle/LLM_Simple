"""
Tool: Git Helper
Category: dev_tools
Description: Git status, log, and branch information.
"""
import subprocess
from pathlib import Path

TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "git_helper",
        "description": "Get git status, recent log, or branch list for a repository. Safe read-only operations only.",
        "parameters": {
            "type": "object",
            "properties": {
                "repo_path": {
                    "type": "string",
                    "description": "Path to the git repository (default: current directory)",
                },
                "action": {
                    "type": "string",
                    "enum": ["status", "log", "branches", "diff"],
                    "description": "Git action: status (working tree), log (recent commits), branches (list), diff (unstaged changes)",
                },
                "count": {
                    "type": "integer",
                    "description": "Number of commits for log action (default: 10)",
                },
            },
            "required": ["action"],
        },
    },
}


def execute(args: dict) -> str:
    repo_path = Path(args.get("repo_path", "."))
    action = args.get("action", "status")

    if not (repo_path / ".git").exists():
        return f"ERROR: Not a git repository: {repo_path}"

    commands = {
        "status": ["git", "status", "--short"],
        "log": ["git", "log", f"-{args.get('count', 10)}", "--oneline", "--decorate"],
        "branches": ["git", "branch", "-a"],
        "diff": ["git", "diff", "--stat"],
    }

    cmd = commands.get(action)
    if not cmd:
        return f"Unknown action: {action}"

    try:
        result = subprocess.run(
            cmd,
            cwd=str(repo_path),
            capture_output=True,
            text=True,
            timeout=15,
        )
        output = result.stdout.strip()
        if result.returncode != 0:
            error = result.stderr.strip()
            return f"Git {action} failed:\n{error}" if error else f"Git {action} returned code {result.returncode}"

        if not output:
            return f"Git {action}: no output (clean working tree or empty result)"

        return f"Git {action} ({repo_path}):\n{output}"

    except FileNotFoundError:
        return "ERROR: git command not found. Is git installed?"
    except subprocess.TimeoutExpired:
        return "ERROR: Git command timed out"
