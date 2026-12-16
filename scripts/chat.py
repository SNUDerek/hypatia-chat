#!/usr/bin/env python3
"""Interactive chat with the local llama.cpp server."""
import argparse
import json
import sys
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request

from endpoint import LLM, client, credentials, llm_url

KEY = Path(__file__).resolve().parents[1] / "api-key"


def reply(messages, token, args):
    payload = {
        "model": "local",
        "messages": messages,
        "stream": True,
        "max_tokens": args.max_tokens,
        "chat_template_kwargs": {"enable_thinking": args.think},
    }
    request = Request(args.url + "/v1/chat/completions", json.dumps(payload).encode(), headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    })
    pieces = []
    thinking = False
    with client.open(request, timeout=300) as response:
        for line in response:
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                break
            event = json.loads(data)
            if "error" in event:
                raise ValueError(event["error"])
            if not event.get("choices"):
                continue
            choice = event["choices"][0]
            delta = choice.get("delta", {})
            reasoning = delta.get("reasoning_content")
            if reasoning and args.think:
                if not thinking:
                    print("[Thinking]")
                    thinking = True
                print(reasoning, end="", flush=True)
            content = delta.get("content")
            if content:
                if thinking:
                    print("\n[Answer]")
                    thinking = False
                print(content, end="", flush=True)
                pieces.append(content)
            if choice.get("finish_reason") == "length":
                print("\n[Token limit reached]")
        else:
            raise ValueError("Stream interrupted. Please retry.")
    if not pieces:
        raise ValueError("No answer received. Try increasing --max-tokens.")
    return "".join(pieces)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-tokens", type=int, default=1024, help="reply budget (default 1024)")
    parser.add_argument("--think", action="store_true", help="request and show reasoning if supported")
    parser.add_argument("--url", type=llm_url, default=LLM, help=f"llama.cpp base URL (default {LLM})")
    args = parser.parse_args()
    if args.max_tokens < 1:
        parser.error("--max-tokens must be positive")
    try:
        args.url, token = credentials(args.url, KEY)
    except OSError as error:
        sys.exit(f"Cannot read the local key. {error}")
    messages = []
    print(f"{args.url}   /clear resets history   /quit exits   Ctrl+C stops a reply")
    while True:
        try:
            prompt = input("\nYou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if prompt in ("/quit", "/exit"):
            return
        if prompt == "/clear":
            messages.clear()
            print("History cleared.")
            continue
        if not prompt:
            continue
        turn = {"role": "user", "content": prompt}
        print("\nAssistant> ", end="", flush=True)
        try:
            answer = reply(messages + [turn], token, args)
        except KeyboardInterrupt:
            print("\nStopped. This turn was discarded.")
        except HTTPError as error:
            detail = error.read().decode(errors="replace")
            print(f"\nHTTP {error.code} {detail}", file=sys.stderr)
            if error.code in (400, 413):
                print("Try /clear if the conversation is too long.", file=sys.stderr)
        except (URLError, OSError, HTTPException, ValueError) as error:
            print(f"\n{error} Check docker compose ps and retry.", file=sys.stderr)
        else:
            print()
            messages.extend([turn, {"role": "assistant", "content": answer}])


if __name__ == "__main__":
    main()
