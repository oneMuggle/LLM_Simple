"""Web tools — fetch web content."""
from __future__ import annotations

import re
import urllib.request
import urllib.error
from typing import Any

WEB_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "web_fetch",
            "description": "Fetch content from a URL and extract readable text. Use for documentation, API calls, or web research.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "Full URL to fetch (must start with http:// or https://)",
                    },
                    "max_chars": {
                        "type": "integer",
                        "description": "Maximum characters to return (default 5000)",
                    },
                },
                "required": ["url"],
            },
        },
    },
]


def execute_web_tool(name: str, args: dict[str, Any]) -> str:
    """Execute a web tool and return the result."""
    if name == "web_fetch":
        return _web_fetch(args)
    return f"Unknown web tool: {name}"


def _web_fetch(args: dict) -> str:
    url = args["url"].strip()
    if not url.startswith(("http://", "https://")):
        return f"ERROR: Invalid URL '{url}' — must start with http:// or https://"

    max_chars = int(args.get("max_chars", 5000))

    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "LLM_Simple/1.0"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read(min(max_chars * 2, 2_000_000))
            content_type = resp.headers.get("Content-Type", "")

        text = raw.decode("utf-8", errors="replace")

        # Strip HTML tags if it looks like HTML
        if "text/html" in content_type or text.strip().startswith("<"):
            text = re.sub(r"<script[^>]*>.*?</script>", "", text, flags=re.DOTALL | re.IGNORECASE)
            text = re.sub(r"<style[^>]*>.*?</style>", "", text, flags=re.DOTALL | re.IGNORECASE)
            text = re.sub(r"<[^>]+>", " ", text)
            text = re.sub(r"&[a-z]+;", " ", text)
            text = re.sub(r"\s+", " ", text).strip()

        if len(text) > max_chars:
            text = text[:max_chars] + f"\n... (truncated from {len(raw)} bytes)"

        return text if text.strip() else "(empty response)"

    except urllib.error.HTTPError as e:
        return f"ERROR: HTTP {e.code} {e.reason}"
    except urllib.error.URLError as e:
        return f"ERROR: Connection failed — {e.reason}"
    except Exception as e:
        return f"ERROR: Fetch failed — {e}"
