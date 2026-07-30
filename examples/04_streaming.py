#!/usr/bin/env python3
"""Example 4: Streaming output — see the response token by token."""
import sys
sys.path.insert(0, "..")

from api import DeepSeekClient


def main():
    client = DeepSeekClient()

    messages = [
        {"role": "system", "content": "You are a creative poet."},
        {"role": "user", "content": "写一首关于人工智能的五言绝句"},
    ]

    print("🤖 ", end="", flush=True)
    for chunk in client.chat_stream(messages):
        # Skip reasoning markers for clean output
        if chunk.startswith("[REASONING]"):
            continue
        print(chunk, end="", flush=True)
    print()


main()
