"""Stream a reply directly from the model."""
import json
import os
from getpass import getpass

import requests

base = "https://llm.example.com/v1"
token = os.getenv("HYPATIA_TOKEN") or getpass("API token: ")
headers = {"Authorization": f"Bearer {token}"}
payload = {
    "model": "local",
    "messages": [
        {"role": "user", "content": "Give me three ideas for a weekend project."}
    ],
    "stream": True,
    "max_tokens": 256,
    "chat_template_kwargs": {"enable_thinking": False},
}

with requests.post(
    f"{base}/chat/completions", headers=headers, json=payload,
    stream=True, timeout=300, allow_redirects=False,
) as response:
    response.raise_for_status()
    for line in response.iter_lines(chunk_size=1):
        if not line.startswith(b"data:"):
            continue
        data = line[5:].strip()
        if data == b"[DONE]":
            break
        event = json.loads(data)
        if event.get("choices"):
            text = event["choices"][0]["delta"].get("content")
            print(text or "", end="", flush=True)
    else:
        raise RuntimeError("Stream ended early")
print()
