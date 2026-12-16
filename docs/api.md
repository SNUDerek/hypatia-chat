# API reference

[Quick start](../README.md) · [User guide](user-guide.md) · [Host operations](operations.md)

Hypatia offers two APIs. Both take a personal token from **Account → Generate token** as `Authorization: Bearer <token>`. The token grants access to your threads, so keep it private. The [README](../README.md#example-requests) has short examples to start from.

| API | Local base URL | Example remote base URL | History |
| --- | --- | --- | --- |
| LLM, OpenAI-compatible | `http://127.0.0.1:8091/v1` | `https://llm.example.com/v1` | Send the relevant messages on each request |
| Chat, Aegra threads | `http://127.0.0.1:8091` | `https://chat-api.example.com` | Send the thread ID and only the next message |

The chat base URL takes the paths below directly, with no `/v1` prefix.

## LLM API

The gateway forwards only `GET /v1/models`, `POST /v1/completions` and `POST /v1/chat/completions`. Use `local` as the model ID. Each request carries one text prompt or one list of messages. The reply limit defaults to 1,024 tokens and allows up to 4,096 through `max_tokens` or `max_completion_tokens`. Prompts must fit the per-slot context, 131,072 tokens by default.

Accepted fields are `model`, `messages`, `prompt`, `temperature`, `top_p`, `top_k`, `min_p`, `max_tokens`, `max_completion_tokens`, `stream`, `stream_options`, `stop`, `seed`, `frequency_penalty`, `presence_penalty`, `response_format`, `tools`, `tool_choice`, `reasoning_effort`, `chat_template_kwargs`, `logprobs` and `top_logprobs`. Other fields are dropped. To turn Qwen4 reasoning off, send `"chat_template_kwargs":{"enable_thinking":false}`.

Streaming responses are OpenAI-style server-sent events ending with `data: [DONE]`. Non-streaming responses include token usage. These calls create no saved conversation.

## Chat API

[Official Aegra API reference](https://docs.aegra.dev/api-reference/threads/create-thread) · [OpenAPI schema](https://docs.aegra.dev/openapi.json) · [Threads and state guide](https://docs.aegra.dev/guides/threads-and-state)

The assistant is named `chat`. It is a tool-free LangGraph graph from the [agent project](../agent/README.md). Each run appends the new turn to the stored conversation, so send only the new message. Runs accept `input.chat_settings` with the [settings](user-guide.md#manage-conversations-and-model-settings) `system_prompt`, `temperature`, `top_p`, `reasoning`, `context` and `max_tokens`. Omit it to reuse the last settings for that thread. The full interactive reference is on the server at [localhost:2026/docs](http://localhost:2026/docs).

### Endpoints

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
| `POST /threads/{id}/runs/stream` | Stream a reply | Server-sent events, see below |
| `GET /threads/{id}/state` | Read the transcript | Messages are in `values.messages` |
| `GET /threads/{id}/history` | Inspect checkpoints | A turn can produce multiple snapshots |
| `POST /threads/{id}/history` | Limit checkpoint results | `{"limit":5}` |
| `DELETE /threads/{id}` | Delete a conversation | Destructive. No request body |

### Streaming

Send `"stream_mode":["messages"]` to `runs/stream`. The response uses server-sent events. The messages stream can contain successive partial versions of a reply. Update the displayed text for the same message ID instead of concatenating snapshots. Check the final `end` event for success. Use the state endpoint to retrieve the completed transcript.

### Bash helper

These commands keep the token out of curl's command-line arguments. Set `HYPATIA_TOKEN` first with `read -rs -p 'Personal API token: ' HYPATIA_TOKEN; export HYPATIA_TOKEN`.

```bash
base=http://127.0.0.1:8091
agent_api() {
  curl -fsSN -H @<(printf 'Authorization: Bearer %s\n' "$HYPATIA_TOKEN") \
    -H 'Content-Type: application/json' "$base/$1" "${@:2}"
}

thread=$(agent_api threads -d '{"metadata":{"project":"demo"}}' |
  python3 -c 'import json,sys; print(json.load(sys.stdin)["thread_id"])')

agent_api "threads/$thread/runs/wait" -d '{
  "assistant_id":"chat",
  "input":{"messages":[{"type":"human","content":"My name is Alex. Say hello."}]}
}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["messages"][-1]["content"])'

agent_api "threads/$thread/runs/stream" -d '{
  "assistant_id":"chat",
  "input":{"messages":[{"type":"human","content":"What is my name?"}]},
  "stream_mode":["messages"]
}'
```

Find and manage saved chats:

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

### Persistence

PostgreSQL preserves thread state across restarts. Threads do not share memories. The graph sends only the most recent turns that fit the selected context budget, so older details may remain in the transcript after leaving the prompt.

## Errors

| Status | Meaning |
| --- | --- |
| 401 | Missing, invalid, rotated or revoked token |
| 404 | Unknown endpoint, or a thread that does not exist or belongs to another account |
| 422 | Invalid request, such as a reply limit outside 1–4,096 or more than one new chat message |
| 429 | Your previous generation is still running. Each account can run one generation at a time across both APIs |
| 503 | The model is still starting |
