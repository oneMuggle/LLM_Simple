"""API configuration — supports external and internal network deployments.

Internal network mode: key="EMPTY", uses internal endpoint without auth.
External mode: requires sk-xxx key, uses public DeepSeek/OpenAI endpoint.
"""
from __future__ import annotations

import os


class Config:
    """Central configuration for LLM API access."""

    # ── API Configuration ──────────────────────────
    API_KEY = os.environ.get(
        "LLM_SIMPLE_API_KEY",
        os.environ.get("DEEPSEEK_API_KEY", "EMPTY"),
    )
    # Default to internal network endpoint (no key required)
    BASE_URL = os.environ.get(
        "LLM_SIMPLE_BASE_URL",
        "http://internal-llm-proxy/v1",
    )

    # ── Predefined endpoint profiles ────────────────
    ENDPOINTS = {
        "internal": {
            "name": "Internal Network",
            "base_url": "http://internal-llm-proxy/v1",
            "api_key": "EMPTY",
            "description": "Internal deployment, no API key required",
        },
        "deepseek": {
            "name": "DeepSeek",
            "base_url": "https://api.deepseek.com",
            "api_key": "",
            "description": "DeepSeek public API (requires API key)",
        },
        "openai": {
            "name": "OpenAI",
            "base_url": "https://api.openai.com/v1",
            "api_key": "",
            "description": "OpenAI public API (requires API key)",
        },
        "custom": {
            "name": "Custom",
            "base_url": "",
            "api_key": "EMPTY",
            "description": "Custom OpenAI-compatible endpoint",
        },
    }

    # ── Available models ───────────────────────────
    MODELS = {
        "deepseek-chat": {
            "name": "deepseek-chat",
            "description": "Standard chat model",
            "context_window": 65536,
            "supports_thinking": False,
        },
        "deepseek-reasoner": {
            "name": "deepseek-reasoner",
            "description": "Reasoning model with thinking support",
            "context_window": 65536,
            "supports_thinking": True,
        },
        "gpt-4o-mini": {
            "name": "gpt-4o-mini",
            "description": "OpenAI GPT-4o Mini",
            "context_window": 128000,
            "supports_thinking": False,
        },
    }

    # Default model: prefer internal deployment model name
    DEFAULT_MODEL = os.environ.get(
        "LLM_SIMPLE_MODEL",
        "deepseek-chat",
    )
    DEFAULT_TEMPERATURE = 0.3
    DEFAULT_TIMEOUT = 180.0
    DEFAULT_REASONING_EFFORT = "high"

    # ── Network mode ────────────────────────────────
    # "internal": no API key needed, use internal endpoint
    # "external": requires API key, use public endpoint
    NETWORK_MODE = os.environ.get("LLM_SIMPLE_NETWORK_MODE", "internal")

    @classmethod
    def is_internal_mode(cls) -> bool:
        """Check if running in internal network mode (no API key required)."""
        return cls.NETWORK_MODE == "internal"

    @classmethod
    def get_endpoint_config(cls, profile: str = "internal") -> dict:
        """Get the full configuration dict for an endpoint profile."""
        return cls.ENDPOINTS.get(profile, cls.ENDPOINTS["internal"])

    @classmethod
    def get_model_config(cls, model_name: str | None = None) -> dict:
        """Get the full configuration dict for a model."""
        name = model_name or cls.DEFAULT_MODEL
        return cls.MODELS.get(name, {
            "name": name,
            "description": "Unknown model",
            "context_window": 131072,
            "supports_thinking": False,
        })
