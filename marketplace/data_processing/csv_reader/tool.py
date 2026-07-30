"""
Tool: CSV File Reader
Category: data_processing
Description: Parse CSV files and return statistics.
"""
import csv
from pathlib import Path

TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "csv_reader",
        "description": "Parse a CSV file and return statistics including row count, column names, and data preview",
        "parameters": {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Absolute or relative path to the CSV file",
                },
                "preview_rows": {
                    "type": "integer",
                    "description": "Number of data rows to preview (default: 10)",
                },
            },
            "required": ["file_path"],
        },
    },
}


def execute(args: dict) -> str:
    file_path = Path(args["file_path"])
    if not file_path.exists():
        return f"ERROR: File not found: {args['file_path']}"

    preview_rows = int(args.get("preview_rows", 10))

    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.reader(f)
        rows = list(reader)

    if not rows:
        return "File is empty"

    header = rows[0]
    data = rows[1:]

    lines = [
        f"CSV Statistics: {args['file_path']}",
        f"Total rows (excluding header): {len(data)}",
        f"Columns: {len(header)}",
        f"Column names: {', '.join(header)}",
        f"",
        f"First {min(preview_rows, len(data))} rows:",
    ]
    for i, row in enumerate(data[:preview_rows]):
        lines.append(f"  [{i + 1}] {' | '.join(row)}")

    if len(data) > preview_rows:
        lines.append(f"  ... ({len(data) - preview_rows} more rows)")

    return "\n".join(lines)
