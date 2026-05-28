#!/usr/bin/env python3
"""
A2A test client: fetches agent card and sends a message to the RAG agent.

Uses ClientFactory (recommended) instead of deprecated A2AClient.

Usage:
  python scripts/test_a2a_client.py "What is the UIC payroll policy?"
  python scripts/test_a2a_client.py   # interactive mode
"""
import asyncio
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import httpx
from a2a.client.client import ClientConfig
from a2a.client.client_factory import ClientFactory
from a2a.client.helpers import create_text_message_object
from a2a.types import Message, Task
from a2a.utils import get_artifact_text, get_message_text

BASE_URL = os.environ.get("A2A_BASE_URL", "http://localhost:8000/a2a")


def extract_reply(result) -> str:
    """Extract plain text from the A2A response (Message or Task)."""
    if isinstance(result, Message):
        return get_message_text(result)
    if isinstance(result, tuple):
        task, _ = result
        if isinstance(task, Task) and task.artifacts:
            return get_artifact_text(task.artifacts[0])
        if isinstance(task, Task) and task.history:
            for msg in reversed(task.history):
                if hasattr(msg, "parts") and msg.parts:
                    return get_message_text(msg)
    return str(result)


async def send_message(client, text: str) -> str:
    """Send one message and return the agent's reply."""
    user_message = create_text_message_object(content=text)
    reply = ""
    async for event in client.send_message(user_message):
        reply = extract_reply(event)
        break
    return reply


async def main():
    print(f"Connecting to A2A agent at {BASE_URL}\n")

    async with httpx.AsyncClient(timeout=60.0) as httpx_client:
        config = ClientConfig(
            streaming=False,
            httpx_client=httpx_client,
        )
        try:
            client = await ClientFactory.connect(
                BASE_URL,
                client_config=config,
            )
        except Exception as e:
            print(f"Failed to connect: {e}")
            print("Make sure the server is running (python scripts/run_web.py)")
            sys.exit(1)

        print(f"Agent: {client._card.name}")
        print(f"Description: {client._card.description}\n")

        try:
            if len(sys.argv) > 1:
                # One-shot mode
                text = " ".join(sys.argv[1:])
                reply = await send_message(client, text)
                print(f"Q: {text}\n")
                print(f"A: {reply}")
            else:
                # Interactive mode
                print("Type a message and press Enter (empty line or Ctrl+C to quit).\n")
                while True:
                    try:
                        line = input("You: ").strip()
                    except (EOFError, KeyboardInterrupt):
                        print("\nBye.")
                        break
                    if not line:
                        break
                    reply = await send_message(client, line)
                    print(f"Agent: {reply}\n")
        finally:
            await client.close()


if __name__ == "__main__":
    asyncio.run(main())
