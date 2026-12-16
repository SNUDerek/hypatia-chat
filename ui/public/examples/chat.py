"""Start a saved chat or resume one with HYPATIA_THREAD."""
import os
from getpass import getpass

import requests

base = "https://chat-api.example.com"
token = os.getenv("HYPATIA_TOKEN") or getpass("API token: ")
headers = {"Authorization": f"Bearer {token}"}


def post(path, body):
    response = requests.post(
        base + path, json=body, headers=headers, timeout=300,
        allow_redirects=False,
    )
    response.raise_for_status()
    return response.json()


def ask(thread_id, message):
    result = post(f"/threads/{thread_id}/runs/wait", {
        "assistant_id": "chat",
        "input": {"messages": [{"type": "human", "content": message}]},
    })
    return result["messages"][-1]["content"]


thread = os.getenv("HYPATIA_THREAD")
if not thread:
    thread = post("/threads", {})["thread_id"]
    print("Thread ID:", thread)
    print(ask(thread, "My project is called Orbit."))

print(ask(thread, "What is my project called?"))
