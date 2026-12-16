# Hypatia

Hypatia is a self-hosted chat app backed by llama.cpp. It offers an OpenAI-compatible API for direct inference and a LangGraph agent hosted by Aegra for conversations saved in PostgreSQL.

- **Invited testers** can [create an account](#join-with-an-invitation) and [run the Python examples](#python-api-examples) without installing the server.
- **Hosts** can [start local inference](#local-inference) and then [enable accounts and the web UI](#invitation-only-deployment).
- **Contributors and coding agents** can start with the [contributor guide](docs/README.md), [system architecture](docs/architecture.md) and [feature reference](docs/features.md).

## Join with an invitation

Open the chat URL your host shared and select **Have an invite? Create account**. Enter your username, password, password confirmation and one-time code. Your display name is optional. Sign in with your username and password on subsequent visits.

Open **Account** at the bottom of the sidebar. On mobile, tap the menu icon first. Expand **Edit profile** or **Change password** to see the fields and Save button for that action. Both require your current password.

## Local inference

Run from this directory on Linux with Python 3.11+, curl and Docker Compose. The default model is Qwen4-35B-A3B Q4_K_M, a download of about 33 GB. No host GPU driver installation is required for CPU mode.

```sh
python3 scripts/select_model.py
docker compose up -d
python3 scripts/check.py
```

The selector resolves the current Hugging Face revision, resumes partial downloads within that revision and checks SHA-256 before replacing the generated .env file. Run one selector at a time. The first run generates a private api-key file. Keep it secret. Stop the service before replacing the key and recreate the container afterward.

## Invitation-only deployment

Use the following after the model download. Run from the project root. Existing single-user deployments should first back up the PostgreSQL volume and private configuration. The provisioning job preserves the original owner identity and reads the username and password in `ui/login` only when first creating the administrator. Use a 3–32 character username and a 12–128 character password.

```sh
python3 agent/setup.py
python3 accounts/setup.py
python3 ui/setup.py
docker network inspect llm-tunnel >/dev/null 2>&1 || docker network create llm-tunnel
docker compose -f compose.yaml -f compose.tunnel.yaml up -d --wait
docker compose -f agent/compose.yaml up -d --build --wait aegra
docker compose -f agent/compose.yaml run --rm --build provision
docker compose -f agent/compose.yaml up -d --build --wait
docker compose -f ui/compose.yaml up -d
cat ui/login
```

Open [Hypatia](http://127.0.0.1:8090) and sign in with the initial credentials. Change your password under **Account → Change password**. Subsequent changes are stored in PostgreSQL. Editing the bootstrap file does not reset an account. Repeating the provisioning command applies database updates without resetting credentials. Keep the pepper and database password when upgrading.

### Invite testers

1. Open **Account → Admin**. Shuffle the preview until you like the code, then select **Save invite**.
2. Copy the saved code and share it privately with the tester along with the UI URL. Invites have no expiration. Each works once and is consumed only when registration succeeds. Delete an unused code to revoke it.
3. Testers choose **Have an invite? Create account**. Usernames are case-insensitive and allow ASCII letters, digits, hyphens and underscores. The optional display name stays out of model prompts.
4. Under **Account**, users can edit their profile and password, sign out, or generate, rotate and revoke their personal API token. Copy it at generation time. One active token per user works on both APIs. Rotation or revocation invalidates the old token for subsequent calls. A password change terminates other browser sessions and leaves the API token in place.

The administrator can delete another account after confirmation. This removes its sessions, token, conversations, runs and checkpoints from the live database. Wait for any active request to finish before retrying a busy deletion. There is no admin password reset or admin conversation browser. Existing backups can still contain deleted data.

### Privacy and operating limits

- Hypatia assigns a stable identity to each account. Both the gateway and Aegra enforce thread ownership. The admin UI lists account details and active invitations only.
- Conversations, system prompts, account names and active invite codes are readable in PostgreSQL. This deployment does not provide encrypted chat storage or end-to-end encryption. Anyone with sufficient server access can read them. Keep sensitive information out of test chats.
- Passwords use Argon2id with individual salts and a separate pepper. Sessions and personal tokens are stored as keyed hashes. Browser sessions expire after 14 days. Public UI cookies are Secure, HttpOnly and SameSite Strict. Use HTTPS for remote clients.
- Login, signup and profile changes share a limit of 15 attempts per minute per connecting address. Two inference slots allow concurrent users. The single-process account service limits each user to one active generation across both APIs. Additional simultaneous generations from that account receive HTTP 429. A disconnected client may leave a previously started run finishing on the server.
- Personal tokens work on the published hosts and on the loopback gateway at `http://127.0.0.1:8091` (append `/v1` for raw inference). The private ports 2026 and 8088 use internal keys. Keep private ports bound to loopback, and never publish the account service, PostgreSQL or the internal inference listener on port 8081 directly.

## Credentials and Git

The setup scripts generate secrets locally. Keep these files private and back them up separately if you need to restore a deployment.

| Ignored path | Purpose |
| --- | --- |
| `api-key` | Private llama.cpp credential |
| `agent/agent-key` | Internal identity signing secret and local owner credential |
| `agent/.env` | PostgreSQL administrator password and local user IDs |
| `accounts/secrets/` | Password pepper and restricted application database password. Losing the pepper breaks existing sign-ins |
| `ui/login` and `ui/.env` | Initial administrator credentials and local user IDs |
| `.env`, `.env.previous` | Model selection and rollback |
| `backups/` and `*.key` | Private snapshots and local key files |

Git also ignores downloads and local project notes. Check `git status --short` and `git diff --cached` before committing. Ignore rules do not remove previously tracked files or secrets from history.

## Browser chat

The top-right controls are **Theme → API Docs → Settings**. On small screens, look for the moon or sun, book and sliders icons. The theme initially follows your device and the browser remembers your choice.

- **Conversations** appear in the sidebar. Search by title or select **New chat**. Press Enter to send and Shift+Enter for a new line.
- **Copy** below a reply copies its original Markdown, including tables, links and code fences. **Copy** inside a code block copies just the code.
- **Formatting** appears as the reply streams and when you reopen the conversation. User input stays literal. The browser loads markdown-it 15.1.0 locally with raw HTML and image loading disabled.

### Python API examples

Sign in and open **API Docs** in the header. It opens a new tab with **Copy** and **Download** buttons for each script. On the server itself, use [local API Docs](http://127.0.0.1:8090/docs.html).

1. Choose **Account → Generate token** in the chat sidebar. Save the token privately. The same token works for both examples.
2. Install Requests with `python3 -m pip install requests`. Download the script you want and open a terminal in the download directory.
3. Check the script’s `base` URL, then run one of the commands below. The script prompts for your token without displaying it, or reads `HYPATIA_TOKEN` if set.

| Command | What it does |
| --- | --- |
| `python3 llm.py` | Streams a direct model reply. Supply earlier turns in `messages` for follow-ups. This does not create a sidebar chat. |
| `python3 chat.py` | Creates a saved thread, prints its ID and sends two messages. Refresh the sidebar to see it. |
| `HYPATIA_THREAD="<thread-id>" python3 chat.py` | Resumes a thread owned by your account. Replace the placeholder with the printed ID. |

The [LLM](ui/public/examples/llm.py) and [chat](ui/public/examples/chat.py) source files contain placeholder URLs. API Docs fills them in when you copy or download a script. On loopback it uses port 8091. For `chat.example.com` or `ui.example.com`, it uses `llm.example.com/v1` and `chat-api.example.com`. Adjust the URLs if your host uses a different naming scheme.

If you get **401**, check your personal token. For **404** on a saved chat, verify the thread ID and account. For **429** during generation, wait for your previous request to finish.

### Manage conversations and model settings

Open **•••** beside a sidebar title to rename a conversation or delete it permanently after confirmation. Deletion applies to your Aegra thread, including its saved messages.

Open **Settings** in the chat header to change how the next reply is generated. Save changes for the current conversation or configure a new chat before sending its first message. New chats start with the defaults below. **Reset defaults** fills in the original values, then **Save** applies them.

| Setting | Default | Effect |
| --- | --- | --- |
| System prompt | `You are Hypatia, a chat assistant` | Instructions added before the selected conversation turns |
| Temperature | 0.6 | Lower values make output more predictable |
| Top P | 0.9 | Limits sampling to more probable tokens |
| Reasoning | Off | Qwen4 also supports Low, High and Extra high. Higher effort can consume the reply budget before producing an answer |
| Context budget | 6,144 tokens | Estimated total for instructions, recent turns, template overhead and reply. Choices go up to the running server's per-slot limit, 131,072 tokens by default |
| Reply limit | 1,024 tokens | Caps generation including reasoning. Shorter limits can cut answers off |

The browser saves preferences in thread metadata and sends them as `input.chat_settings` with each new turn. The graph checkpoints the last settings used. The system prompt is stored with the conversation, so keep secrets out of it. The context control changes how much history the graph sends. Changing the server allocation requires restarting llama.cpp with a different `CONTEXT` value. Reasoning options depend on the active model template.

## Terminal chat

Run from the repository root. These scripts use only the Python standard library. All default to loopback. Replace example.com hostnames with your own before remote testing. Remote URLs require HTTPS. The scripts prompt for a personal token or use `HYPATIA_TOKEN`. For local use, exporting that variable selects the account gateway automatically. Without it, the private loopback defaults use the installation keys. Only use trusted URLs.

```bash
read -rs -p 'Personal API token: ' HYPATIA_TOKEN
export HYPATIA_TOKEN
```

| Purpose | Local | Remote |
| --- | --- | --- |
| Persistent Aegra chat | `python3 scripts/agent_chat.py` | `python3 scripts/agent_chat.py --url https://chat-api.example.com` |
| Direct llama.cpp chat | `python3 scripts/chat.py` | `python3 scripts/chat.py --url https://llm.example.com/v1` |
| Inference API tests | `python3 scripts/check.py` | `python3 scripts/check.py --url https://llm.example.com/v1` |

Aegra prints a thread ID on the first message. Resume with `python3 scripts/agent_chat.py --thread <UUID>`, optionally adding `--url`. Use `/new` to start another conversation without deleting the previous one and `/quit` to exit. The llama.cpp scripts accept a base URL with or without /v1.

Run `python3 scripts/chat.py`. Type a message and press Enter. Replies stream as they arrive. The client keeps history in memory until you type `/clear` or exit with `/quit`. Ctrl+C during generation discards the current turn. Use `/clear` when nearing the context limit or after a model switch.

Optional flags include `--max-tokens 2048` for longer replies and `--think` to request reasoning on supported models.

## Connect locally

For host-only access, use `http://127.0.0.1:8088/v1` as the OpenAI base URL, `local` as the model ID and the contents of `api-key` as the bearer token. The following Bash example streams the reply.

```bash
curl -N -H @<(printf 'Authorization: Bearer %s\n' "$(cat api-key)") \
  -H 'Content-Type: application/json' \
  -d '{"model":"local","messages":[{"role":"user","content":"Hello!"}],"stream":true}' \
  http://127.0.0.1:8088/v1/chat/completions
```

Check readiness with `curl -fsS http://127.0.0.1:8088/health`. Non-streaming chat responses include token usage. Use `docker compose logs --tail 50` for timings and `docker compose down` to stop. Keep the host port on loopback.

## Check the multi-user configuration

With Python requests installed and the current admin credentials available in `ui/login`, run `python3 tests/accounts.py`. It creates and removes temporary accounts, checks concurrent invite redemption, access restrictions, API tokens, streaming and simultaneous inference. The optional TEST_UI, TEST_CHAT and TEST_RAW environment variables point at your trusted HTTPS origins without a trailing slash or /v1. Use only your own installation because this test submits administrator credentials.

## Change models

Supply a public repository and exact GGUF path. For a split model, use the first shard. Use trusted models compatible with the pinned llama.cpp build. Example for a small test

```sh
cp .env .env.previous
python3 scripts/select_model.py Qwen/Qwen2.5-0.5B-Instruct-GGUF qwen2.5-0.5b-instruct-q4_k_m.gguf && scripts/activate.sh
python3 scripts/check.py
```

The activation script waits for container health and runs the API checks. If either fails, it restores .env.previous in CPU mode when available. Refresh this backup before each switch.

Compose recreates the service when the model path changes. Existing downloads are preserved. To roll back, run `cp .env.previous .env && docker compose up -d`. Calling the selector without arguments returns to Qwen4 Q4_K_M.

**Switching models turns off multi-token prediction.** The selector rewrites `.env` without the `SPEC_TYPE` and `DRAFT_MODEL` lines, so the new model starts without a draft head. This is deliberate. An MTP head only works with the model it was trained for, and loading the Qwen4 head next to another model makes activation fail and roll back. After returning to Qwen4 with the selector, re-add the [MTP lines](#multi-token-prediction) to `.env` and run `docker compose up -d`. A rollback with `.env.previous` restores whatever MTP setting that file held.

## Multi-token prediction

Qwen4 decodes about 25% faster on CPU with its multi-token prediction (MTP) head enabled. The ggml-org GGUF omits the head, so it comes from a separate verified download of unsloth's Q8_0 sidecar, 2.0 GB, carrying Qwen's December 2026 MTP weights. Enable it with these `.env` lines:

```sh
SPEC_TYPE=draft-mtp
DRAFT_MODEL=/models/unsloth/Qwen4-35B-A3B-GGUF/3260a77d6f04ad2a5b227b1915b6a1d148140fad/MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf
```

Download the file to that path with `curl -L -o <path> https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/resolve/3260a77d6f04ad2a5b227b1915b6a1d148140fad/MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf` and check SHA-256 `09ee7bbed8eb6e8108c4d5eadbfb34f24e899a74ebae65a6675e7b0d660d7cf6`. `DRAFT_N_MAX` sets drafted tokens per step and defaults to 2. To disable MTP, remove the lines or set `SPEC_TYPE=none`, then run `docker compose up -d`.

Measured on eight CPU threads with 384-token replies, single stream:

| Draft tokens | Code | Prose | Explanation | Mean tokens/s |
|---|---|---|---|---|
| Off | 14.6 | 14.6 | 14.7 | 14.7 |
| 1 | 19.2 | 16.3 | 17.9 | 17.8 |
| 2 (default) | 20.5 | 15.3 | 18.8 | 18.3 |
| 3 | 21.4 | 14.1 | 18.8 | 18.1 |

Gains depend on how predictable the text is. Code and structured explanations benefit most, while creative prose gains little and becomes slower than baseline with three draft tokens. Results at temperature 1.0 were close to greedy decoding. MTP works with both slots. Two simultaneous streams each measured 13 to 15 tokens per second. Prompt processing is about 5% slower. Look for `loading draft model` in the llama.cpp logs to confirm it is active.

## Context size

`CONTEXT` is the total for all slots. Each of the `PARALLEL` slots gets an equal share. The default of 262,144 with two slots gives 131,072 tokens per slot. `KV_TYPE` sets the KV cache precision, `q8_0` by default. Set `KV_TYPE=f16` for full precision at twice the cache memory.

The chat UI, agent graph and account gateway read the per-slot limit from llama.cpp at runtime, so changing `CONTEXT` or `PARALLEL` needs only `docker compose up -d`. The settings dialog lists budgets up to the new limit within 30 seconds. Saved chats with a larger budget are reduced to the limit for each turn. The reply limit stays at 4,096 tokens, or half the per-slot context when that is smaller.

Measured with Qwen4 Q4_K_M, MTP and an 8-bit cache, memory is allocated when the server starts and does not grow as context fills:

| Total context | System memory used |
|---|---|
| 16,384, 16-bit cache | 19 GB |
| 1,048,576, 16-bit cache | 47 GB |
| 1,048,576, 8-bit cache | 35 GB |

Qwen4 keeps a full KV cache for only 10 of its 40 layers, so long context is cheap in memory. Other models can need several times more, so lower `CONTEXT` before switching to one. Prompt processing runs at about 64 tokens per second on CPU, so a 128K prompt takes about 35 minutes the first time. llama.cpp reuses the cached prefix of a continuing chat, but a slot that served someone else must process the history again. Generation speed was unchanged with 26,000 tokens of context.

## Compare CPU and Vulkan

CPU mode uses eight threads and two slots sharing 262,144 context tokens, 131,072 per slot, with an 8-bit KV cache. Set THREADS, CONTEXT, PARALLEL and KV_TYPE in `.env` or the shell to tune. See [context size](#context-size). The optional Vulkan override maps only the render device. Try partial offload on the Radeon 780M with

```sh
GPU_LAYERS=12 docker compose -f compose.yaml -f compose.vulkan.yaml up -d
python3 scripts/check.py
```

Inspect the logs for offloaded layers. Compare identical prompts after warmup. Return to CPU with `docker compose up -d`.

## Document search

The [search](search/) stack adds offline, CPU-only retrieval over a curated document set: Weaviate with hybrid BM25 and vector search, a multilingual e5-small embedder and a multilingual cross-encoder reranker. It runs as a separate Compose project, uses about 2.2 GB of RAM, and is not yet connected to chat. Current status, test results and open decisions are in [docs/search.md](docs/search.md). Design rationale is in the [handoff](search/HANDOFF.md).

```sh
cd search
docker compose up -d --build --wait
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
curl -s 127.0.0.1:8092/v1/.well-known/ready -o /dev/null -w '%{http_code}\n'
```

The build downloads both models. Afterwards the containers run offline. Weaviate listens on loopback only, with REST on 8092 and gRPC on 50051, and allows anonymous access. Enable API keys and RBAC before anything other than local tools can reach it.

Choose BM25 tokenization before creating the collection, because it cannot be changed later. `kagome_kr` matches inflected Korean words, such as 보관하나요 against 보관한다, and still matches English keywords. `word` matches only exact Korean word forms. Then create, ingest and query:

```sh
export SEARCH_TOKENIZATION=kagome_kr   # or word
.venv/bin/python -I rag_baseline.py init
.venv/bin/python -I rag_baseline.py ingest /path/to/docs
.venv/bin/python -I rag_baseline.py query "백업 파일은 며칠 동안 보관하나요?"
```

Ingest reads `.md` and `.txt` files and re-ingesting a file overwrites its chunks. Delete a shrunken file's chunks by `source` first, or later chunks remain. Queries print rerank and hybrid scores followed by the assembled prompt. In testing, retrieval took about 1.1 seconds, mostly reranking 20 candidates. Retrieved context is capped at 4,000 tokens, because CPU prompt processing would make larger contexts slow even though the server allows 131,072. `SEARCH_COLLECTION` selects another collection for experiments.

## Docker networking and optional Cloudflare Tunnel

The Aegra service uses the inference gateway over Docker DNS even for local chat. To use Aegra or a tunnel, create the shared network once and start the gateway from the repository root.

```sh
docker network inspect llm-tunnel >/dev/null 2>&1 || docker network create llm-tunnel
docker compose -f compose.yaml -f compose.tunnel.yaml up -d
```

For persistent chat, follow the [agent setup](agent/README.md). Local use requires no Cloudflare account. For remote access, replace every example hostname with a domain you control before sending credentials.

1. Create or select a [Cloudflare Tunnel](https://developers.cloudflare.com/tunnel/concepts/routing/) and run its Docker connector in a separate Compose project. Keep the tunnel token outside this repository.
2. Attach the connector to the existing `llm-tunnel` network. Merge the following fragment into its Compose file, keeping any other network memberships. Recreate the connector after changing its configuration.

   ```yaml
   services:
     cloudflared:
       networks:
         - llm-tunnel
   networks:
     llm-tunnel:
       external: true
   ```

3. Add published application routes for the services you want to expose. Select HTTP for each origin. The public clients use HTTPS. Docker service names resolve inside the connector container, where localhost refers to the connector itself.

   | Example public hostname | Docker origin | Purpose |
   | --- | --- | --- |
   | `llm.example.com` | `http://llm-api:8080` | OpenAI-compatible inference |
   | `chat.example.com` | `http://chat-ui:8080` | Invitation-only browser UI |
   | `chat-api.example.com` | `http://aegra-chat:8080` | Persistent chat and thread operations |

4. Keep API caching disabled and host ports bound to loopback. Use the remote tests above with your own URLs. Verify unauthorized calls return 401 and authenticated streaming works before sending private prompts.

The inference gateway forwards only `/v1/models`, `/v1/completions` and `/v1/chat/completions`. The gateways validate personal tokens and disable response buffering. The raw API accepts one text request and up to 4,096 reply tokens. The default is 1,024. Prompts must fit the per-slot context, 131,072 tokens by default.

## Stateful chat with Aegra

[Official Aegra API reference](https://docs.aegra.dev/api-reference/threads/create-thread) · [OpenAPI schema](https://docs.aegra.dev/openapi.json) · [Threads and state guide](https://docs.aegra.dev/guides/threads-and-state)

Use **https://chat-api.example.com** for conversations. Locally, use `http://127.0.0.1:8091` with your personal token. These URLs take the paths below directly, with no `/v1` prefix. The separate [agent project](agent/README.md) runs a tool-free LangGraph assistant named `chat`.

| Service | Base URL | Credential | History |
| --- | --- | --- | --- |
| Aegra | https://chat-api.example.com | Personal token | Send the thread ID and the next message |
| llama.cpp | https://llm.example.com/v1 | Personal token | Send the relevant messages on each request |

Use `Authorization: Bearer <personal-token>`. It grants access to your threads. Keep it private. The gateway exposes the operations below. The full interactive API reference is local at [localhost:2026/docs](http://localhost:2026/docs).

### Start a conversation

Run these Bash commands from the repository root. Set HYPATIA_TOKEN as shown above. The helper supplies the key without putting it in curl command-line arguments.

```bash
base=http://127.0.0.1:8091
agent_api() {
  curl -fsSN -H @<(printf 'Authorization: Bearer %s\n' "$HYPATIA_TOKEN") \
    -H 'Content-Type: application/json' "$base/$1" "${@:2}"
}

thread=$(agent_api threads -d '{"metadata":{"project":"demo"}}' |
  python3 -c 'import json,sys; print(json.load(sys.stdin)["thread_id"])')
echo "$thread"

agent_api "threads/$thread/runs/wait" -d '{
  "assistant_id":"chat",
  "input":{"messages":[{"type":"human","content":"My name is Alex. Say hello."}]}
}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["messages"][-1]["content"])'
```

Save the printed ID. To resume later, define the helper again and set `thread` to that ID. Each run appends the new turn to the stored conversation. Send only the new message to avoid duplicating history.

### Stream a follow-up

```bash
agent_api "threads/$thread/runs/stream" -d '{
  "assistant_id":"chat",
  "input":{"messages":[{"type":"human","content":"What is my name?"}]},
  "stream_mode":["messages"]
}'
```

The response uses server-sent events. The messages stream can contain successive partial versions of a reply. Update the displayed text for the same message ID instead of concatenating snapshots. Check the final `end` event for success. Use the state endpoint to retrieve the completed transcript.

### Chat and thread endpoints

Replace `{id}` with the returned `thread_id`. Use JSON request bodies.

| Method and path | Purpose | Body or result |
| --- | --- | --- |
| `POST /assistants/search` | Discover assistants | Send `{}` to find the default `chat` assistant |
| `POST /threads` | Create an independent conversation | Send `{}` or metadata. Save `thread_id` |
| `GET /threads` | List threads | Returns an object with `threads` and `total` |
| `POST /threads/search` | Filter and paginate | `{"metadata":{"project":"demo"},"limit":10,"offset":0}` |
| `GET /threads/{id}` | Inspect one thread | Status, metadata and timestamps |
| `PATCH /threads/{id}` | Update metadata | `{"metadata":{"project":"notes"}}` |
| `POST /threads/{id}/runs/wait` | Wait for a reply | Full graph state. Read `messages[-1].content` |
| `POST /threads/{id}/runs/stream` | Stream a reply | SSE example above |
| `GET /threads/{id}/state` | Read the transcript | Messages are in `values.messages` |
| `GET /threads/{id}/history` | Inspect checkpoints | A turn can produce multiple snapshots |
| `POST /threads/{id}/history` | Limit checkpoint results | `{"limit":5}` |
| `DELETE /threads/{id}` | Delete a conversation | Destructive. No request body |

### Find and manage saved chats

```bash
agent_api threads/search -d '{"metadata":{"project":"demo"},"limit":10,"offset":0}'
agent_api "threads/$thread"
agent_api "threads/$thread/state" | python3 -c '
import json, sys
for message in json.load(sys.stdin)["values"]["messages"]:
    print(message["type"], message["content"])'
agent_api "threads/$thread/history" -d '{"limit":5}'
agent_api "threads/$thread" -X PATCH -d '{"metadata":{"project":"notes"}}'
```

To permanently remove the selected thread, check its ID first, then run `agent_api "threads/$thread" -X DELETE`.

PostgreSQL preserves thread state across restarts. Threads do not share memories. The graph sends only the most recent turns that fit the selected budget, so older details may remain in the transcript after leaving the prompt. The terminal client in `scripts/chat.py` talks directly to llama.cpp and keeps its own temporary history.
