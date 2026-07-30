"""
Tool: Text Diff
Category: text_utils
Description: Compare two text strings or files and produce a unified diff.
"""
import difflib
from pathlib import Path

TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "text_diff",
        "description": "Compare two text strings or files and produce a unified diff with context lines",
        "parameters": {
            "type": "object",
            "properties": {
                "file_a": {
                    "type": "string",
                    "description": "First file path or text string to compare",
                },
                "file_b": {
                    "type": "string",
                    "description": "Second file path or text string to compare",
                },
                "is_text": {
                    "type": "boolean",
                    "description": "If true, treat inputs as inline text; if false, treat as file paths (default: false)",
                },
                "context_lines": {
                    "type": "integer",
                    "description": "Number of context lines around each diff (default: 3)",
                },
            },
            "required": ["file_a", "file_b"],
        },
    },
}


def execute(args: dict) -> str:
    is_text = args.get("is_text", False)
    context = int(args.get("context_lines", 3))

    if is_text:
        text_a = args["file_a"]
        text_b = args["file_b"]
        label_a = "text_a"
        label_b = "text_b"
    else:
        path_a = Path(args["file_a"])
        path_b = Path(args["file_b"])

        if not path_a.exists():
            return f"ERROR: File not found: {args['file_a']}"
        if not path_b.exists():
            return f"ERROR: File not found: {args['file_b']}"

        text_a = path_a.read_text(encoding="utf-8", errors="replace")
        text_b = path_b.read_text(encoding="utf-8", errors="replace")
        label_a = str(path_a)
        label_b = str(path_b)

    lines_a = text_a.splitlines(keepends=True)
    lines_b = text_b.splitlines(keepends=True)

    diff = difflib.unified_diff(
        lines_a, lines_b,
        fromfile=label_a, tofile=label_b,
        n=context,
    )

    result = "".join(diff)

    if not result.strip():
        return "Files are identical."

    lines = result.split("\n")
    if len(lines) > 100:
        result = "\n".join(lines[:100])
        result += f"\n... (diff truncated, {len(lines) - 100} more lines)"

    return result
