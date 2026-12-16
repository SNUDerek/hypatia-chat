# Stateful chat

[Official Aegra API reference](https://docs.aegra.dev/api-reference/threads/create-thread) · [Local interactive API](http://127.0.0.1:2026/docs)

Follow the [invitation-only deployment steps](../README.md#3-start) first. The account gateway authenticates the user and supplies Aegra with a signed identity. Use http://127.0.0.1:8091 locally or `https://chat-api.example.com` remotely. The tunnel origin is `http://aegra-chat:8080`. The original Aegra port is for private administration only.

## Python examples

Open **API Docs** between Theme and Settings in Hypatia. Download `chat.py` to create a saved conversation, or set `HYPATIA_THREAD` to resume one. The separate `llm.py` example streams a direct reply. See the [Python setup and commands](../docs/user-guide.md#python-example-scripts).

## Start and resume a chat

Run this Bash example in the agent directory. It sends only the new message on each turn.

```bash
read -rs -p 'Personal API token: ' HYPATIA_TOKEN
base=http://127.0.0.1:8091
agent_request() {
  curl -fsSN -H @<(printf 'Authorization: Bearer %s\n' "$HYPATIA_TOKEN") \
    -H 'Content-Type: application/json' "$base/$1" -d "$2"
}
thread=$(agent_request threads '{}' | python3 -c 'import json,sys;print(json.load(sys.stdin)["thread_id"])')
echo "$thread"
agent_request "threads/$thread/runs/wait" \
  '{"assistant_id":"chat","input":{"messages":[{"type":"human","content":"My name is Alex."}]}}'
agent_request "threads/$thread/runs/stream" \
  '{"assistant_id":"chat","input":{"messages":[{"type":"human","content":"What is my name?"}]},"stream_mode":["messages"]}'
```

Save the thread ID to resume it later. The wait endpoint returns the conversation state. The stream endpoint emits LangGraph events over SSE. Use a new thread to start over. The agent has no tools or cross-thread memory. PostgreSQL keeps completed turns in the history volume. Do not use docker compose down -v unless you intend to erase it. The in-process executor cannot recover in-flight tasks after a crash.

The graph defaults to a 6144-token context budget and a 1024-token reply limit with reasoning off. Budgets above the running server's per-slot context are reduced to it on each turn. See [settings](../docs/user-guide.md#manage-conversations-and-model-settings). Pass settings alongside messages in the run input, for example `"chat_settings":{"system_prompt":"Be concise.","temperature":0.6,"top_p":0.9,"context":6144,"max_tokens":1024,"reasoning":"off"}`. Omit the field to reuse the last checkpointed settings. Token estimates can vary by language. The stored history can grow beyond the prompt window. Changing the underlying model preserves threads. To update the graph, edit graph.py and run docker compose up -d --build --wait.
