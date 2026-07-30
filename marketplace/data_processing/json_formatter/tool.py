"""
Tool: JSON Formatter
Category: data_processing
Description: Format, validate, and query JSON data.
"""
import json
from pathlib import Path

TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "json_formatter",
        "description": "Format, validate, or query a JSON file. Can pretty-print, list top-level keys, or extract a specific key path.",
        "parameters": {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Path to the JSON file",
                },
                "action": {
                    "type": "string",
                    "enum": ["format", "keys", "query", "validate"],
                    "description": "Action: format (pretty-print), keys (list top-level keys), query (extract key path), validate (check syntax)",
                },
                "key_path": {
                    "type": "string",
                    "description": "Dot-separated key path for query action (e.g., 'data.users')",
                },
            },
            "required": ["file_path", "action"],
        },
    },
}


def execute(args: dict) -> str:
    file_path = Path(args["file_path"])
    if not file_path.exists():
        return f"ERROR: File not found: {args['file_path']}"

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        return f"ERROR: Invalid JSON: {e}"

    action = args.get("action", "format")

    if action == "validate":
        return f"Valid JSON. Top-level type: {type(data).__name__}"

    elif action == "keys":
        if isinstance(data, dict):
            keys = list(data.keys())
            return f"Top-level keys ({len(keys)}):\n  " + "\n  ".join(keys)
        elif isinstance(data, list):
            return f"Array with {len(data)} items. First item type: {type(data[0]).__name__ if data else 'N/A'}"
        else:
            return f"Value: {str(data)[:200]}"

    elif action == "query":
        key_path = args.get("key_path", "")
        if not key_path:
            return "ERROR: key_path required for query action"

        parts = key_path.split(".")
        current = data
        for part in parts:
            if isinstance(current, dict):
                current = current.get(part)
            elif isinstance(current, list):
                try:
                    current = current[int(part)]
                except (IndexError, ValueError):
                    return f"ERROR: Invalid index '{part}'"
            else:
                return f"ERROR: Cannot navigate into {type(current).__name__}"

        return json.dumps(current, ensure_ascii=False, indent=2)

    elif action == "format":
        return json.dumps(data, ensure_ascii=False, indent=2)

    return f"Unknown action: {action}"
