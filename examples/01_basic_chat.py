#!/usr/bin/env python3
"""Example 1: Simple one-shot chat with DeepSeek API."""
import asyncio
import sys
sys.path.insert(0, "..")

from api import DeepSeekClient


async def main():
    client = DeepSeekClient()

    messages = [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "用一句话解释什么是AI Agent"},
    ]

    response = await client.chat(messages)
    if response:
        print(response.content)
        if response.usage:
            print(f"\n--- Tokens: {response.usage['total_tokens']} ---")


asyncio.run(main())
