"""Parse YAML frontmatter from SKILL.md files.

Minimal parser — avoids adding PyYAML dependency.
Supports the subset of YAML used in SKILL.md frontmatter:
- key: value (string)
- key: "quoted string"
- key:
  - list item
  - list item
- key: true / false
"""
from __future__ import annotations

import re
from typing import Any


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Parse --- delimited YAML frontmatter from markdown text.

    Returns (frontmatter_dict, body_text).
    If no frontmatter found, returns ({}, original_text).
    """
    if not text.startswith("---"):
        return {}, text

    # Find closing ---
    end = text.find("---", 3)
    if end == -1:
        return {}, text

    yaml_block = text[3:end].strip()
    body = text[end + 3:].lstrip("\n")

    return _parse_yaml_block(yaml_block), body


def _parse_yaml_block(yaml_text: str) -> dict[str, Any]:
    """Parse a minimal YAML subset into a Python dict."""
    result: dict[str, Any] = {}
    lines = yaml_text.split("\n")
    i = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Empty or comment
        if not stripped or stripped.startswith("#"):
            i += 1
            continue

        # List continuation: "  - value"
        if stripped.startswith("- "):
            i += 1
            continue  # handled in the parent key parsing

        # Key: value
        match = re.match(r'^(\S[\w-]*)\s*:\s*(.*)$', stripped)
        if not match:
            i += 1
            continue

        key = match.group(1)
        value_part = match.group(2).strip()

        # Check if next lines are indented list items
        list_items = []
        j = i + 1
        while j < len(lines):
            list_match = re.match(r'^\s+-\s+(.+)$', lines[j])
            if list_match:
                list_items.append(list_match.group(1).strip().strip('"').strip("'"))
                j += 1
            elif lines[j].strip() == "":
                j += 1  # skip blank lines between list items
            else:
                break

        if list_items:
            result[key] = list_items
            i = j
            continue

        # Boolean values
        if value_part.lower() == "true":
            result[key] = True
        elif value_part.lower() == "false":
            result[key] = False
        # Quoted string
        elif (value_part.startswith('"') and value_part.endswith('"')) or \
             (value_part.startswith("'") and value_part.endswith("'")):
            result[key] = value_part[1:-1]
        # Empty value
        elif not value_part:
            result[key] = ""
        # Unquoted string
        else:
            result[key] = value_part

        i += 1

    return result
