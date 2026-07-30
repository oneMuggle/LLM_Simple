"""Unit tests for api/config.py — endpoint profiles, network modes, models."""
from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure project root is importable
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import api.config as cfg


class TestConfig:
    """Configuration defaults and environment variable handling."""

    def test_default_api_key_is_empty(self):
        """Internal mode uses EMPTY key by default."""
        # Reload to get fresh defaults (env may override)
        import importlib
        importlib.reload(cfg)
        assert cfg.Config.API_KEY == "EMPTY" or "EMPTY" in cfg.Config.API_KEY

    def test_default_model_is_deepseek_v4(self):
        assert "DeepSeek" in cfg.Config.DEFAULT_MODEL or "deepseek" in cfg.Config.DEFAULT_MODEL.lower()

    def test_default_temperature(self):
        assert cfg.Config.DEFAULT_TEMPERATURE == 0.3

    def test_default_timeout(self):
        assert cfg.Config.DEFAULT_TIMEOUT == 180.0

    def test_internal_mode_is_default(self):
        assert cfg.Config.NETWORK_MODE == "internal"
        assert cfg.Config.is_internal_mode() is True

    def test_endpoint_profiles_exist(self):
        """All four endpoint profiles should be defined."""
        profiles = cfg.Config.ENDPOINTS
        assert "internal" in profiles
        assert "deepseek" in profiles
        assert "openai" in profiles
        assert "custom" in profiles

    def test_internal_endpoint_no_key(self):
        """Internal endpoint uses EMPTY key."""
        ep = cfg.Config.get_endpoint_config("internal")
        assert ep["api_key"] == "EMPTY"
        assert "internal-llm-proxy" in ep["base_url"]

    def test_deepseek_endpoint_url(self):
        ep = cfg.Config.get_endpoint_config("deepseek")
        assert "api.deepseek.com" in ep["base_url"]

    def test_openai_endpoint_url(self):
        ep = cfg.Config.get_endpoint_config("openai")
        assert "api.openai.com" in ep["base_url"] or "openai" in ep["base_url"].lower()

    def test_get_model_config_known(self):
        info = cfg.Config.get_model_config("deepseek-chat")
        assert info["context_window"] == 65536
        assert info["supports_thinking"] is False

    def test_get_model_config_unknown_fallback(self):
        info = cfg.Config.get_model_config("nonexistent-model")
        assert "name" in info
        assert info["name"] == "nonexistent-model"

    def test_internal_network_mode(self):
        """is_internal_mode returns True when NETWORK_MODE is 'internal'."""
        assert cfg.Config.NETWORK_MODE == "internal"
        assert cfg.Config.is_internal_mode() is True


# ── Environment variable override tests ──────────────

class TestConfigEnvOverride:
    """Test that environment variables properly override defaults."""

    def test_env_api_key_override(self):
        os.environ["LLM_SIMPLE_API_KEY"] = "test-key-123"
        import importlib
        importlib.reload(cfg)
        # After reload, should pick up the env var
        assert cfg.Config.API_KEY == "test-key-123"
        # Cleanup
        del os.environ["LLM_SIMPLE_API_KEY"]
        importlib.reload(cfg)

    def test_env_base_url_override(self):
        os.environ["LLM_SIMPLE_BASE_URL"] = "http://test.example.com/v1"
        import importlib
        importlib.reload(cfg)
        assert cfg.Config.BASE_URL == "http://test.example.com/v1"
        del os.environ["LLM_SIMPLE_BASE_URL"]
        importlib.reload(cfg)
