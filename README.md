# Hypatia

Hypatia is a self-hosted chat app backed by llama.cpp. It offers a browser chat UI with saved conversations, an OpenAI-compatible LLM API and a chat API for saved conversations, with invitation-only accounts.

- **Invited users:** open the chat URL your host shared, select **Have an invite? Create account** and enter your one-time code. Then skip to [Create an API token](#create-an-api-token) and [Example requests](#example-requests).
- **Hosts:** follow the steps below in order.
- **More detail:** [user guide](docs/user-guide.md), [API reference](docs/api.md), [host operations](docs/operations.md) and [contributor guide](docs/README.md).

## Requirements

Linux with Docker Compose, Python 3.11+ and curl. The default model, Qwen4-35B-A3B Q4_K_M, needs about 33 GB of disk and runs on the CPU with about 24 GB of RAM. No GPU driver is required.

## 1. Download the model

Run from the repository root:

```sh
python3 scripts/select_model.py
```

This downloads the model to `models/`, verifies every file's SHA-256 and writes the generated `.env`. The download resumes if interrupted. Optionally, enable [multi-token prediction](docs/operations.md#multi-token-prediction) for about 25% faster replies.

## 2. Configure

Choose your administrator login before the first start by writing `username:password` to `ui/login`. Use a 3–32 character username and a 12–128 character password. If you skip this, setup creates `admin` with a random password.

```sh
printf '%s\n' 'yourname:a-long-password-here' > ui/login && chmod 600 ui/login
```

Then generate the remaining secrets. Each script creates its files once and never overwrites them.

```sh
python3 agent/setup.py
python3 accounts/setup.py
python3 ui/setup.py
```

| File | Contents |
| --- | --- |
| `ui/login` | Initial administrator login. Read only when the administrator is first created. Later password changes happen in the UI |
| `api-key` | Internal llama.cpp key, created by the model download. Used only by local tools and services |
| `agent/agent-key`, `agent/.env` | Internal signing key and database password |
| `accounts/secrets/` | Password pepper and database password. **Back this up.** Losing the pepper breaks every existing sign-in |
| `.env` | Model path and optional performance settings such as `CONTEXT` |

All of these are private and ignored by Git. See [credentials](docs/operations.md#credentials-and-git) for details.

## 3. Start

The first start creates the shared Docker network and the administrator account:

```sh
docker network inspect llm-tunnel >/dev/null 2>&1 || docker network create llm-tunnel
docker compose -f compose.yaml -f compose.tunnel.yaml up -d --wait
docker compose -f agent/compose.yaml up -d --build --wait aegra
docker compose -f agent/compose.yaml run --rm --build provision
docker compose -f agent/compose.yaml up -d --build --wait
docker compose -f ui/compose.yaml up -d
```

After that, start everything with:

```sh
docker compose -f compose.yaml -f compose.tunnel.yaml up -d --wait
docker compose -f agent/compose.yaml up -d --wait
docker compose -f ui/compose.yaml up -d
```

Open [http://127.0.0.1:8090](http://127.0.0.1:8090) and sign in with the login from `ui/login`. Check the LLM with `python3 scripts/check.py`. The model takes about 15 seconds to load.

All ports listen on this machine only. To reach Hypatia from elsewhere, see [remote access](docs/operations.md#docker-networking-and-optional-cloudflare-tunnel).

## Stop

```sh
docker compose -f ui/compose.yaml down
docker compose -f agent/compose.yaml down
docker compose -f compose.yaml -f compose.tunnel.yaml down
```

Conversations and accounts are kept in a Docker volume. Never add `-v` to the agent command, because that deletes the database. To restart only the model, for example after changing `.env`, run `docker compose -f compose.yaml -f compose.tunnel.yaml up -d`.

## Invite users

1. Open **Account → Admin** at the bottom of the sidebar.
2. Select **Shuffle** until you like the code, then **Save invite**.
3. Select **Copy** beside the code under **Active invites** and send it with the chat URL to the person privately.

Each code works once and never expires. Delete an unused code to revoke it. The same page lists accounts and can delete them.

## Create an API token

Open **Account** and select **Generate token**. Copy it immediately, because it is shown only once. One token works for both APIs. **Rotate token** replaces it and **Revoke** disables it. Changing your password does not affect the token.

Keep the token out of your shell history by reading it into a variable:

```sh
read -rs -p 'API token: ' HYPATIA_TOKEN && export HYPATIA_TOKEN
```

## Example requests

Both APIs use your token as a bearer token. On the server, use the local URLs below. Remote users should replace them with the host's HTTPS URLs, such as `https://llm.example.com/v1` and `https://chat-api.example.com`.

| API | Local base URL | Use for |
| --- | --- | --- |
| LLM | `http://127.0.0.1:8091/v1` | One-off OpenAI-compatible requests. You send the whole history each time |
| Chat | `http://127.0.0.1:8091` | Saved conversations that also appear in the browser sidebar |

### LLM API

```sh
curl -N http://127.0.0.1:8091/v1/chat/completions \
  -H @<(printf 'Authorization: Bearer %s\n' "$HYPATIA_TOKEN") \
  -H 'Content-Type: application/json' \
  -d '{"model":"local","messages":[{"role":"user","content":"Hello!"}],"stream":true}'
```

```python
import os
import requests

r = requests.post(
    "http://127.0.0.1:8091/v1/chat/completions",
    headers={"Authorization": f"Bearer {os.environ['HYPATIA_TOKEN']}"},
    json={
        "model": "local",
        "messages": [{"role": "user", "content": "Write a haiku about servers."}],
        "max_tokens": 256,
        "chat_template_kwargs": {"enable_thinking": False},
    },
    timeout=300,
)
r.raise_for_status()
print(r.json()["choices"][0]["message"]["content"])
```

Any OpenAI client library also works: set the base URL to `http://127.0.0.1:8091/v1`, the API key to your token and the model to `local`.

### Chat API

```python
import os
import requests

base = "http://127.0.0.1:8091"
headers = {"Authorization": f"Bearer {os.environ['HYPATIA_TOKEN']}"}

# Create a saved conversation, then send one message per turn.
thread = requests.post(f"{base}/threads", headers=headers, json={}, timeout=30).json()["thread_id"]
for text in ["My name is Alex. Say hello.", "What is my name?"]:
    r = requests.post(
        f"{base}/threads/{thread}/runs/wait",
        headers=headers,
        json={"assistant_id": "chat", "input": {"messages": [{"type": "human", "content": text}]}},
        timeout=300,
    )
    r.raise_for_status()
    print(r.json()["messages"][-1]["content"])
print("thread:", thread)
```

The conversation appears in the browser sidebar after a refresh. To continue it later, reuse the thread ID. The [API reference](docs/api.md) covers streaming, listing and deleting threads, settings and error codes. Signed-in users can also download ready-made scripts from **API Docs** in the chat header.
