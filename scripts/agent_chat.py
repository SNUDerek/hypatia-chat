#!/usr/bin/env python3
"""Stream a conversation with the Aegra chat assistant."""
import argparse
import json
import sys
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request
from uuid import UUID

from endpoint import AGENT, base_url, client, credentials

KEY = Path(__file__).resolve().parents[1] / "agent" / "agent-key"


def stream(response):
    event = ""
    shown = ""
    for line in response:
        if line.startswith(b"event:"):
            event = line[6:].strip().decode()
        elif line.startswith(b"data:"):
            data = json.loads(line[5:])
            if event == "error":
                raise ValueError(data)
            if event == "end":
                if data.get("status") != "success" or not shown:
                    raise ValueError(f"No completed reply. {data}")
                print()
                return
            if event in ("messages/partial", "messages/complete"):
                for message in data:
                    if message["type"] == "ai":
                        text = message["content"]
                        # Aegra sends a growing snapshot with each event.
                        print(text.removeprefix(shown), end="", flush=True)
                        shown = text
    raise ValueError("Stream ended before completion. Check thread state before retrying.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", type=base_url, default=AGENT, help=f"Aegra base URL (default {AGENT})")
    parser.add_argument("--thread", type=UUID, help="resume a saved thread")
    args = parser.parse_args()
    args.url, key = credentials(args.url, KEY)

    def post(path, body):
        request = Request(args.url + "/threads" + path, json.dumps(body).encode(), headers={
            "Authorization": "Bearer " + key, "Content-Type": "application/json",
        })
        return client.open(request, timeout=300)

    thread = args.thread
    print(f"{args.url}   /new starts a fresh thread   /quit exits")
    if thread:
        print("Thread", thread)
    while True:
        try:
            prompt = input("\nYou> ").strip()
        except EOFError:
            return
        if prompt in ("/quit", "/exit"):
            return
        if prompt == "/new":
            thread = None
            print("Next message starts a new thread.")
            continue
        if not prompt:
            continue
        if thread is None:
            with post("", {}) as response:
                thread = UUID(json.load(response)["thread_id"])
            print("Thread", thread)
        body = {
            "assistant_id": "chat",
            "input": {"messages": [{"type": "human", "content": prompt}]},
            "stream_mode": ["messages"],
        }
        print("\nAssistant> ", end="", flush=True)
        with post(f"/{thread}/runs/stream", body) as response:
            stream(response)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()
    except HTTPError as error:
        sys.exit(f"HTTP {error.code} {error.read(512).decode(errors='replace')}")
    except (OSError, HTTPException, ValueError) as error:
        sys.exit(str(error))
