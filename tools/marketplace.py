"""Tool marketplace — pre-built tool template library.

Features:
- Browse tools by category or keyword
- Install tools from marketplace to user directory
- Modify marketplace tools (edit original or save as new)
- Agent-facing tools: browse_marketplace, install_marketplace_tool
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)


@dataclass
class ToolEntry:
    """A tool listing in the marketplace."""
    name: str
    display_name: str = ""
    category: str = ""
    description: str = ""
    version: str = "1.0.0"
    author: str = "builtin"
    tags: list[str] = field(default_factory=list)
    requires: list[str] = field(default_factory=list)
    min_api_version: str = "1.0"
    installed: bool = False


class ToolMarketplace:
    """Browse, install, and modify tools from the marketplace."""

    INDEX_FILE = "_index.json"

    def __init__(self, marketplace_dir: Path | str = ""):
        if marketplace_dir:
            self.root = Path(marketplace_dir)
        else:
            # Default: marketplace/ under the project root
            self.root = Path(__file__).resolve().parent.parent / "marketplace"
        self._index: dict = {}
        self._load_index()

    def _load_index(self):
        """Load or create the marketplace index."""
        index_path = self.root / self.INDEX_FILE
        if index_path.exists():
            try:
                self._index = json.loads(index_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                self._index = {}
        if "tools" not in self._index:
            self._index["tools"] = {}
        if "categories" not in self._index:
            self._index["categories"] = []

    def _save_index(self):
        """Persist the index to disk."""
        if not self.root.is_dir():
            self.root.mkdir(parents=True, exist_ok=True)
        index_path = self.root / self.INDEX_FILE
        index_path.write_text(
            json.dumps(self._index, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # ── Browse ────────────────────────────────────────

    def list_categories(self) -> list[str]:
        """List all tool categories."""
        return self._index.get("categories", [])

    def list_tools(self, category: str = "") -> list[ToolEntry]:
        """List marketplace tools, optionally filtered by category."""
        entries = []
        for name, info in self._index.get("tools", {}).items():
            if category and info.get("category", "") != category:
                continue
            entries.append(ToolEntry(
                name=name,
                display_name=info.get("display_name", name),
                category=info.get("category", ""),
                description=info.get("description", ""),
                version=info.get("version", "1.0.0"),
                author=info.get("author", "builtin"),
                tags=info.get("tags", []),
                requires=info.get("requires", []),
                min_api_version=info.get("min_api_version", "1.0"),
            ))
        return sorted(entries, key=lambda e: e.name)

    def search(self, keyword: str) -> list[ToolEntry]:
        """Search tools by keyword (name, description, tags)."""
        kw = keyword.lower()
        results = []
        for entry in self.list_tools():
            if (kw in entry.name.lower()
                or kw in entry.display_name.lower()
                or kw in entry.description.lower()
                or any(kw in tag.lower() for tag in entry.tags)):
                results.append(entry)
        return results

    def get_tool_detail(self, name: str) -> ToolEntry | None:
        """Get detailed info about a marketplace tool."""
        info = self._index.get("tools", {}).get(name)
        if not info:
            return None

        entry = ToolEntry(
            name=name,
            display_name=info.get("display_name", name),
            category=info.get("category", ""),
            description=info.get("description", ""),
            version=info.get("version", "1.0.0"),
            author=info.get("author", "builtin"),
            tags=info.get("tags", []),
            requires=info.get("requires", []),
            min_api_version=info.get("min_api_version", "1.0"),
        )

        # Check if it's a category directory entry
        # (the tool code is in marketplace/<category>/<name>/tool.py)
        for cat in self._index.get("categories", []):
            tool_path = self.root / cat / name / "tool.py"
            if tool_path.exists():
                entry.category = cat
                break

        return entry

    def get_tool_code(self, name: str) -> str | None:
        """Get the source code of a marketplace tool."""
        info = self._index.get("tools", {}).get(name)
        if not info:
            return None

        # Search through categories
        category = info.get("category", "")
        if category:
            tool_path = self.root / category / name / "tool.py"
            if tool_path.exists():
                return tool_path.read_text(encoding="utf-8")

        # Try flat structure
        tool_path = self.root / name / "tool.py"
        if tool_path.exists():
            return tool_path.read_text(encoding="utf-8")

        return None

    # ── Install ───────────────────────────────────────

    def install(self, name: str, target_dir: Path | str = "") -> tuple[bool, str]:
        """Install a tool from marketplace to user tools directory.

        Args:
            name: Tool name in marketplace.
            target_dir: Target directory (defaults to tools/user/).

        Returns:
            (success, message)
        """
        if not target_dir:
            target_dir = Path(__file__).resolve().parent / "user"

        target_dir = Path(target_dir)
        target_dir.mkdir(parents=True, exist_ok=True)

        # Check if already exists
        target_file = target_dir / f"{name}.py"
        if target_file.exists():
            return False, (
                f"Tool '{name}' already exists at {target_file}. "
                "Use modify_tool to update it, or delete the existing tool first."
            )

        # Get source code
        code = self.get_tool_code(name)
        if code is None:
            return False, f"Tool '{name}' not found in marketplace."

        # Copy to user tools directory
        target_file.write_text(code, encoding="utf-8")
        return True, f"Tool '{name}' installed to {target_file}"

    # ── Modify ────────────────────────────────────────

    def modify_tool(
        self, name: str, new_code: str, save_as: str = ""
    ) -> tuple[bool, str]:
        """Modify a marketplace tool.

        Args:
            name: Original tool name.
            new_code: New tool source code.
            save_as: If set, creates a new tool instead of modifying original.

        Returns:
            (success, message)
        """
        if save_as and save_as != name:
            # Save as a new user tool
            target_dir = Path(__file__).resolve().parent / "user"
            target_dir.mkdir(parents=True, exist_ok=True)
            target_file = target_dir / f"{save_as}.py"
            if target_file.exists():
                return False, f"Tool '{save_as}' already exists."
            target_file.write_text(new_code, encoding="utf-8")
            return True, f"Tool saved as '{save_as}' in {target_dir}"

        else:
            # Modify the original (in marketplace, if it's a user tool)
            info = self._index.get("tools", {}).get(name)
            if not info:
                return False, f"Tool '{name}' not found."

            category = info.get("category", "")
            if category:
                tool_path = self.root / category / name / "tool.py"
            else:
                tool_path = self.root / name / "tool.py"

            if not tool_path.exists():
                return False, f"Tool file not found at {tool_path}"

            tool_path.write_text(new_code, encoding="utf-8")
            return True, f"Tool '{name}' updated in marketplace."

    # ── Agent-facing tools ────────────────────────────

    def get_agent_tool_definitions(self) -> list[dict]:
        """Return tool definitions for agent-facing marketplace tools."""
        return [
            _BROWSE_MARKETPLACE_DEFINITION,
            _INSTALL_MARKETPLACE_TOOL_DEFINITION,
        ]


# ── Built-in agent tools for marketplace ────────────────

_BROWSE_MARKETPLACE_DEFINITION = {
    "type": "function",
    "function": {
        "name": "browse_marketplace",
        "description": (
            "Browse the tool marketplace to find available pre-built tools. "
            "Can filter by category or search by keyword."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "category": {
                    "type": "string",
                    "description": "Filter by category (optional)",
                },
                "keyword": {
                    "type": "string",
                    "description": "Search by keyword in name/description (optional)",
                },
            },
        },
    },
}

_INSTALL_MARKETPLACE_TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "install_marketplace_tool",
        "description": "Install a tool from the marketplace to your user tools directory",
        "parameters": {
            "type": "object",
            "properties": {
                "tool_name": {
                    "type": "string",
                    "description": "Name of the tool to install",
                },
            },
            "required": ["tool_name"],
        },
    },
}
