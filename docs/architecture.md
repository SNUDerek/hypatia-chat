# Hypatia architecture

[Contributor guide](README.md) · [Feature reference](features.md) · [Deployment instructions](../README.md#invitation-only-deployment)

Hypatia serves one local text model through two APIs. Direct inference takes the prompt or message history supplied by the caller. Saved chat uses Aegra to run a LangGraph graph with PostgreSQL checkpoints. Both use the same llama.cpp process and the model alias `local`.

## Deployment topology

The root Compose project can run inference alone. The full deployment adds the gateway override, the agent project and the UI project. A separately managed Cloudflare Tunnel can publish three HTTP origins over HTTPS. Local operation does not require Cloudflare.

```mermaid
flowchart LR
    Browser["Browser"] --> UI["chat-ui:8080"]
    Chat["Chat API client"] --> AP["aegra-chat:8080"]
    Raw["Inference client"] --> Pub["llm-api:8080"]
    UI -->|session cookie| Auth["accounts:8000"]
    AP -->|personal token| Auth
    Pub -->|personal token| Auth
    Auth -->|signed identity| Agent["aegra:2026"]
    Auth -->|raw inference| Internal["llm-api:8081"]
    Agent -->|graph inference| Internal
    Internal --> Model["llm:8080"]
    Auth -->|accounts and ownership| PG[("PostgreSQL")]
    Agent -->|threads, runs and checkpoints| PG
```

The diagram shows Docker DNS names. The two `llm-api` listeners share one Nginx container. **Port 8080 checks personal tokens through the accounts service. Port 8081 goes directly to llama.cpp with an installation credential.** Sending graph inference to 8080 would send it back through user authentication. Publishing 8081 would skip that boundary.

| Compose project | Components and networks | Published loopback ports |
| --- | --- | --- |
| [Inference](../compose.yaml) with [gateway override](../compose.tunnel.yaml) | `llm` stays on the project's default network. `gateway` joins that network and external `llm-tunnel` as `llm-api`. | 8088 → llama.cpp 8080 |
| [Agent](../agent/compose.yaml) | `postgres` and the one-shot `provision` job use the project network. `accounts`, `aegra` and `agent-proxy` also join `llm-tunnel`. The proxy alias is `aegra-chat`. | 8091 → accounts 8000, 2026 → Aegra 2026 |
| [UI](../ui/compose.yaml) | `chat-ui` serves static files and proxies same-origin requests on `llm-tunnel`. | 8090 → UI 8080 |

A loopback binding restricts the **host** listener. Containers sharing a Docker network can still reach each other by service name. Treat the shared network as trusted. Keep the connector configuration and credentials outside this repository. See [tunnel mappings](../README.md#docker-networking-and-optional-cloudflare-tunnel).

Document search is a separate `llm-search` Compose project. Weaviate calls its `embedder` and `reranker` containers on a private network and publishes only loopback ports 8092 and 50051. No chat path calls it yet. Connecting it means wrapping `retrieve()` in a service on the internal network instead of exposing Weaviate. See [document search](search.md) for status and open decisions.

## How requests travel

### Browser to saved chat

1. [UI Nginx](../ui/nginx.conf) serves [index.html](../ui/public/index.html). [account.js](../ui/public/account.js) checks `GET /account/me`. A missing session redirects to [login.html](../ui/public/login.html). The chat script loads after the session check. Static files contain no credentials.
2. Browser requests include `X-Chat-UI: 1`. Nginx strips Authorization, forwards `/account/*` unchanged and rewrites `/api/threads…` to `/web/threads…`. [Account routes](../accounts/main.py) and [the request proxy](../accounts/proxy.py) validate the session cookie and reject cross-site browser requests. Hiding a control in the UI does not authorize its backend operation.
3. [chat.js](../ui/public/chat.js) creates a thread on the first send. Subsequent runs carry one new human message and the current settings. The proxy checks ownership for a specific thread, filters input and signs the authenticated identity.
4. [Aegra auth](../agent/auth.py) verifies the signature. [aegra.json](../agent/aegra.json) maps assistant `chat` to [graph.py](../agent/graph.py). Aegra restores thread state and runs `START → respond → END`. The node selects recent history, adds the system prompt and makes one model call through the private gateway.
5. Aegra checkpoints the result and streams events back through the proxy. Reopening a chat reads `GET /api/threads/{id}/state`. The transcript comes from `values.messages`. There is no cross-thread memory or tool execution.

### Personal token to saved chat

[Agent Nginx](../agent/proxy.conf) accepts the documented thread routes and assistant search. It removes cookies and forwards requests to accounts. The client uses `/threads` directly, without the UI's `/api` prefix or the inference API's `/v1`. The proxy looks up the bearer token and continues through the same ownership and graph path as the browser.

The public API is a subset of Aegra. `chat_target()` limits methods, routes and metadata. `chat_payload()` requires assistant `chat` and one text turn, rebuilding the payload without arbitrary execution configuration. A new Aegra endpoint needs explicit gateway support. See the [exposed routes](../README.md#chat-and-thread-endpoints).

### Personal token to direct inference

[Inference Nginx](../gateway.conf) forwards `GET /v1/models`, `POST /v1/completions` and `POST /v1/chat/completions` to accounts. The internal 8081 listener also allows `GET /props` so services can read the live context size. The public 8080 listener does not. In [proxy.py](../accounts/proxy.py), `raw_target()` filters fields, normalizes the output limit and supplies the private model key to `llm-api:8081`. The default reply budget is 1,024 tokens and the maximum is 4,096. These calls create no Aegra thread. Clients provide any required history.

### Streaming and concurrency

- Direct chat completions emit OpenAI-style text deltas followed by `[DONE]`. Aegra emits named SSE events. Its message updates can repeat the full reply so far. Replace the displayed snapshot on each update. Appending snapshots duplicates text.
- Nginx disables proxy buffering. `GatewayResponse` streams upstream bytes and releases the per-account slot on completion or disconnect. An upstream run can still finish after a disconnect. Check thread state before retrying a turn.
- llama.cpp defaults to two slots, eight CPU threads and 262,144 total context tokens, 131,072 per slot, with an 8-bit KV cache. The graph and accounts service read the per-slot size from the internal `/props` route. When `.env` enables [multi-token prediction](../README.md#multi-token-prediction), each slot drafts and verifies its own tokens. The account proxy allows one active generation per identity across both APIs. This limit, active-request tracking, account deletion guards and request throttling are process-local. Revisit coordination before adding workers or replicas.
- Aegra runs with its in-process executor and Redis disabled. PostgreSQL preserves completed turns. In-flight runs have no durable worker recovery guarantee.

## Identity and data ownership

| Credential | Where it is used | Important property |
| --- | --- | --- |
| Browser session | UI account and thread requests | The `hypatia` cookie is HttpOnly and SameSite Strict, with Secure enabled for public hosts. Sessions last 14 days. |
| Personal API token | Both public APIs and local accounts gateway on 8091 | A single active `hyp_` token belongs to each user. Rotation replaces its digest. |
| Agent installation key | Private Aegra requests and signed identities | Direct use authenticates as `owner`. The account proxy signs stable user IDs with HMAC. The internal signature is reusable, so keep it out of responses and logs. |
| Model installation key | Private llama.cpp requests from accounts, the graph and local tools | Never embed it in the browser or distribute it to testers. |

The permanent ID `owner` preserves the original administrator's conversations. Other accounts use UUIDs. Usernames can change without changing ownership. Admin privileges cover account and invite operations. An admin's thread requests still use their own identity.

[security.py](../accounts/security.py) uses separate HMAC purposes for passwords, sessions, tokens and invitations. Passwords use a server pepper followed by salted Argon2id. Keep the original pepper with protected recovery material. The [migration job](../accounts/migrate.py) checks a pepper verifier, and the runtime checks it again at startup.

### PostgreSQL

The agent project's `history` volume holds both Aegra data and the `hypatia` schema. Aegra must create its tables before the [schema script](../accounts/schema.sql) can grant ownership lookup privileges. The provision job uses the database administrator credential. Normal account requests use the restricted `hypatia_app` role.

| Data | Source of truth |
| --- | --- |
| Profile, password hash, token hash and usage timestamps | `hypatia.users` |
| Session digests and expiry | `hypatia.sessions` |
| Active invite codes and permanent keyed fingerprints | `hypatia.invites` and `hypatia.issued` |
| Account lifecycle events and pepper verifier | `hypatia.events` and `hypatia.installation` |
| Thread ownership, metadata, cached state and runs | Aegra's `public.thread` and `public.runs` |
| Graph checkpoints and associated writes | `public.checkpoints`, `public.checkpoint_blobs`, `public.checkpoint_writes` |

The account role can query thread IDs and ownership directly. Transcript access goes through Aegra. The privileged `hypatia.remove_account` function explicitly deletes checkpoints and threads, relying on foreign keys for dependent data such as sessions and runs. Check these table names and deletion semantics on Aegra upgrades.

**Privacy boundary:** application-level isolation does not encrypt stored chats. A host or database operator can read conversations and prompts. Backups can retain deleted data. Avoid recording request bodies, tokens, signed identities or password values in logs and tests.
