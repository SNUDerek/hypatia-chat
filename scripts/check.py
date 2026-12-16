"""Exercise the local inference service without printing credentials."""
import argparse
import json
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request

from endpoint import LLM, client, credentials, llm_url

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--url", type=llm_url, default=LLM, help=f"llama.cpp base URL (default {LLM})")
args = parser.parse_args()
base, token = credentials(args.url, Path(__file__).resolve().parents[1] / "api-key")


def request(path, key=token, body=None):
    headers = {"Content-Type": "application/json", "User-Agent": "llm-server-check/1.0"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    data = json.dumps(body).encode() if body else None
    return client.open(Request(base + path, data, headers), timeout=180)


if base == LLM:
    for attempt in range(180):
        try:
            with request("/health") as response:
                if json.load(response)["status"] == "ok":
                    break
        except URLError:
            pass
        time.sleep(1)
    else:
        raise SystemExit("Service failed to become ready. Check docker compose logs.")

chat = "/v1/chat/completions"
payload = dict(model="local", messages=[dict(role="user", content="Count from 1 to 10.")],
               temperature=0, max_tokens=128, chat_template_kwargs={"enable_thinking": False})
for key in ("", "invalid"):
    try:
        request(chat, key, payload)
    except HTTPError as error:
        if error.code != 401:
            raise
    else:
        raise SystemExit("Unexpected access without valid credentials")
print("Missing and invalid credentials rejected")
with request("/v1/models") as response:
    models = json.load(response)["data"]
    if [item["id"] for item in models] != ["local"]:
        raise SystemExit(f"Unexpected model list {models}")
with request(chat, body=payload) as response:
    result = json.load(response)
    answer = result["choices"][0]["message"]["content"]
    if not answer or result["usage"]["completion_tokens"] <= 0:
        raise SystemExit(f"Missing output or usage {result}")
    print(answer, result["usage"], result.get("timings", {}).get("predicted_per_second"), "tokens/s")
with request(chat, body=dict(payload, stream=True)) as response:
    chunks = []
    for line in response:
        if not line.startswith(b"data:"):
            continue
        event = line[5:].strip()
        if event == b"[DONE]":
            break
        chunks.append(json.loads(event)["choices"][0]["delta"].get("content") or "")
    else:
        raise SystemExit("Missing stream terminator")
    if not "".join(chunks).strip():
        raise SystemExit("Empty stream")
    print("Streaming passed", len(chunks), "events")
