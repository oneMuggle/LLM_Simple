"""Unit tests for tools/marketplace.py — ToolMarketplace browse/search/install."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.marketplace import ToolMarketplace, ToolEntry


class TestMarketplace:
    """Marketplace using the real project marketplace directory."""

    def setup_method(self):
        # Use the actual project marketplace
        marketplace_dir = Path(__file__).resolve().parent.parent / "marketplace"
        self.mp = ToolMarketplace(marketplace_dir)

    def test_list_categories(self):
        cats = self.mp.list_categories()
        assert len(cats) >= 3
        assert "data_processing" in cats
        assert "web_utils" in cats

    def test_list_all_tools(self):
        tools = self.mp.list_tools()
        assert len(tools) >= 5
        names = [t.name for t in tools]
        assert "csv_reader" in names
        assert "json_formatter" in names
        assert "image_downloader" in names
        assert "text_diff" in names

    def test_list_by_category(self):
        tools = self.mp.list_tools(category="data_processing")
        names = [t.name for t in tools]
        assert "csv_reader" in names
        assert "json_formatter" in names
        # Should NOT contain tools from other categories
        assert "text_diff" not in names

    def test_search_by_name(self):
        results = self.mp.search("csv")
        assert len(results) >= 1
        assert results[0].name == "csv_reader"

    def test_search_by_description(self):
        results = self.mp.search("image")
        assert len(results) >= 1
        assert any("image" in r.name.lower() for r in results)

    def test_search_no_match(self):
        results = self.mp.search("zzz_nonexistent_zzz")
        assert len(results) == 0

    def test_get_tool_detail(self):
        entry = self.mp.get_tool_detail("csv_reader")
        assert entry is not None
        assert entry.name == "csv_reader"
        assert entry.display_name
        assert entry.description
        assert entry.category == "data_processing"

    def test_get_tool_detail_nonexistent(self):
        entry = self.mp.get_tool_detail("nonexistent")
        assert entry is None

    def test_get_tool_code(self):
        code = self.mp.get_tool_code("csv_reader")
        assert code is not None
        assert "TOOL_DEFINITION" in code
        assert "def execute" in code

    def test_get_tool_code_nonexistent(self):
        code = self.mp.get_tool_code("nonexistent")
        assert code is None


class TestMarketplaceInstall:
    """Install tools from marketplace to user directory."""

    def setup_method(self):
        marketplace_dir = Path(__file__).resolve().parent.parent / "marketplace"
        self.mp = ToolMarketplace(marketplace_dir)
        self.tmpdir = tempfile.mkdtemp()

    def teardown_method(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_install_tool(self):
        success, msg = self.mp.install("csv_reader", target_dir=self.tmpdir)
        assert success, f"Expected success, got: {msg}"
        installed = Path(self.tmpdir) / "csv_reader.py"
        assert installed.exists()
        content = installed.read_text()
        assert "TOOL_DEFINITION" in content
        assert "def execute" in content

    def test_install_already_exists(self):
        # First install
        self.mp.install("csv_reader", target_dir=self.tmpdir)
        # Second install should fail
        success, msg = self.mp.install("csv_reader", target_dir=self.tmpdir)
        assert not success
        assert "already exists" in msg.lower()

    def test_install_nonexistent_tool(self):
        success, msg = self.mp.install("nonexistent_tool", target_dir=self.tmpdir)
        assert not success

    def test_get_agent_tool_definitions(self):
        defs = self.mp.get_agent_tool_definitions()
        assert len(defs) == 2
        names = [d["function"]["name"] for d in defs]
        assert "browse_marketplace" in names
        assert "install_marketplace_tool" in names


class TestToolEntry:
    """ToolEntry dataclass."""

    def test_default_values(self):
        entry = ToolEntry(name="test", display_name="Test Tool")
        assert entry.version == "1.0.0"
        assert entry.author == "builtin"
        assert entry.tags == []
        assert entry.requires == []
        assert entry.installed is False
