#!/usr/bin/env python3
"""Example 3: DeepSeek V4 thinking mode — see the model's reasoning process."""
import asyncio
import sys
sys.path.insert(0, "..")

from api import DeepSeekClient


async def main():
    # Use V4 Pro for better reasoning quality
    client = DeepSeekClient(model="deepseek-v4-pro")

    response = await client.chat(
        [{"role": "user", "content": "一个球拍和一个球共110元，球拍比球贵100元。球多少钱？"}],
        reasoning_effort="max",
    )

    if response:
        if response.reasoning_content:
            print("=" * 50)
            print("[思考过程]")
            print("=" * 50)
            print(response.reasoning_content)
            print()

        print("=" * 50)
        print("[回答]")
        print("=" * 50)
        print(response.content)


asyncio.run(main())
