from __future__ import annotations
"""DeepSeek API client — minimal, dependency-free.

Usage:
    from api import DeepSeekClient, chat

    # Async
    client = DeepSeekClient()
    response = await client.chat([{"role": "user", "content": "Hello"}])
    print(response.content)

    # Sync helper
    print(chat("Hello!"))
"""

from api.client import DeepSeekClient, chat
from api.config import Config
