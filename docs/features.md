# Feature reference

[Contributor guide](README.md) · [Architecture](architecture.md) · [User instructions](../README.md)

This guide maps behavior to the files that implement it. Paths in the tables are relative to the repository root.

## Accounts, invitations and administration

The browser uses [account.js](../ui/public/account.js) with [login.html](../ui/public/login.html) and the account dialog in [index.html](../ui/public/index.html). [main.py](../accounts/main.py) defines the following routes. All use the browser request header described in [architecture](architecture.md#browser-to-saved-chat).

| Action | Method and path | Behavior to preserve |
| --- | --- | --- |
| Register | `POST /account/register` | Validates username, optional name, password and confirmation. Consumes an active invite, inserts the account and creates a session in one transaction. A failed signup leaves the invite usable. |
| Sign in or out | `POST /account/login`, `POST /account/logout` | Login verifies the password and issues a new session. Logout removes the current session and cookie. |
| Load or edit profile | `GET /account/me`, `PATCH /account/me` | Editing requires the current password. The two collapsible forms submit independently. Changing password invalidates other sessions and keeps the API token. |
| Issue or revoke token | `POST /account/token`, `DELETE /account/token` | Show the full value once. Later profile reads expose a hint and timestamps only. A new token replaces the old one for both APIs. |
| List users and invites | `GET /account/admin` | Owner only. Returns account details and active invites, with no conversations or password hashes. |
| Shuffle and save | `POST /account/admin/preview`, `POST /account/admin/invites` | [invites.py](../accounts/invites.py) generates two distinct adjectives and a noun in PascalCase. Save verifies the preview proof, records a unique fingerprint and activates the code. |
| Revoke invite | `DELETE /account/admin/invites/{code}` | No expiry timer. Used and revoked codes disappear from active invites. Keeping the fingerprint prevents reactivation. |
| Delete user | `DELETE /account/admin/users/{uid}` | Confirm in the UI. Reject owner deletion and retry busy accounts later. Include any new per-user storage in [cleanup](../accounts/schema.sql). |

Usernames allow 3–32 ASCII letters, digits, underscores and hyphens, with case-insensitive uniqueness. Passwords allow 12–128 characters. Display names are optional, limited to 80 printable characters and excluded from the system prompt. Login, registration and profile edits share a 15-attempt per-minute throttle per connecting address.

## Sidebar and conversations

[chat.js](../ui/public/chat.js) owns the active thread ID, thread list, pending settings and busy state. The UI calls the following paths relative to `/api/threads`.

| User action | Request | Implementation detail |
| --- | --- | --- |
| Open sidebar or refresh after a turn | `POST /search` | `refresh()` fetches pages of 50 ordered by update time. `sidebar()` filters titles locally. |
| Start a chat | `POST` to the collection on first send | New chat initially clears the view. Creation saves the first message's title and settings in metadata. |
| Reopen | `GET /{id}/state` | `openChat()` reads messages from state and settings from the selected thread's metadata. |
| Rename or save settings | `PATCH /{id}` | Send a metadata patch. Preserve the other fields. Titles use `thread_name`, falling back to a human message or date. |
| Send | `POST /{id}/runs/stream` | Submit one human message and `input.chat_settings`. The graph already has earlier turns. |
| Delete | `DELETE /{id}` | Confirm using the chat title. Deleting the selected thread returns to an empty chat. |

For direct API use, the [thread reference](../README.md#chat-and-thread-endpoints) also covers non-streaming runs, history and assistant discovery. The gateway returns 404 for a missing thread or a thread owned by someone else.

## Model settings and memory

Browser defaults live in [chat.js](../ui/public/chat.js). Input ranges and choices live in [index.html](../ui/public/index.html). [ChatSettings and respond()](../agent/graph.py) validate and apply settings during a run.

| Field | Default | How it affects inference |
| --- | --- | --- |
| `system_prompt` | `You are Hypatia, a chat assistant` | Prepended for each inference call if nonempty. Up to 4,000 characters. |
| `temperature`, `top_p` | 0.6, 0.9 | Passed to the model. Temperature ranges from 0 to 2. Top P is greater than 0 and at most 1. |
| `reasoning` | `off` | Sends `enable_thinking` in template arguments. Enabled levels also set `reasoning_effort` to `low`, `high` or `xhigh`. Model templates differ. |
| `context` | 6,144 | Per-turn estimated budget. UI choices range from 2,048 tokens to the live server limit. The graph clamps saved values to that limit on each turn. |
| `max_tokens` | 1,024 | Reply budget from 64 to 4,096 tokens. Reasoning can consume this budget. |

The context limit has one source: llama.cpp's per-slot `n_ctx`, set by `CONTEXT` and `PARALLEL` in [compose.yaml](../compose.yaml). The internal gateway exposes `GET /props` on port 8081 only. [proxy.py](../accounts/proxy.py) `server_limits()` serves it to the UI as `GET /account/limits`, and [graph.py](../agent/graph.py) `server_context()` reads it directly. Both cache the value for 30 seconds. [chat.js](../ui/public/chat.js) builds the context options from it. Do not reintroduce a fixed context ceiling in these files. The reply cap is `REPLY_MAX` in proxy.py and the `max_tokens` field in graph.py. Change both together.

**Settings have two persistence paths.** The browser saves `metadata.chat_settings` for reopening the editor. Each browser turn also sends the full settings object in `input.chat_settings`, which LangGraph checkpoints. An API run without that field reuses the checkpointed settings. A metadata-only edit does not change the graph until a run supplies the new values. A partial input dictionary replaces the previous dictionary and gets defaults for unspecified fields. API-only overrides do not automatically update the browser's metadata.

For each run, the graph subtracts the reply budget, a 256-token template allowance and the estimated system prompt cost from the context budget. It selects recent messages beginning with a human turn. It rejects insufficient history space or an empty selection. Trimming changes only the model input. The stored transcript survives. Token counts are estimates and can vary by language and template.

To add a setting, update the controls, JavaScript defaults, graph validation and inference call together. Check an existing thread with old settings, a new thread, reset-to-defaults and an API call that omits settings. For direct llama.cpp requests, check the independent field allowlist in [raw_target()](../accounts/proxy.py).

## Rendering and navigation

- **Startup and theme.** [theme.js](../ui/public/theme.js) runs before styles load. It starts from the device preference and saves explicit choices in local storage. [style.css](../ui/public/style.css) defines the palette, mobile drawer and header. [account.css](../ui/public/account.css) handles sign-in and account layouts.
- **Markdown.** `renderReply()` renders assistant text with the bundled markdown-it library. HTML and images are disabled. Links use HTTP or HTTPS. Human messages use `textContent`. Keep user-supplied titles, display names and error text out of HTML interpolation.
- **Clipboard.** Saved messages pass their source to `addResponseCopy()`. Streaming retains the latest complete Markdown snapshot and attaches the button after a successful end event. Copying a code block uses its text alone. Test fenced code, tables, links and whitespace in both paths.
- **API Docs.** [docs.html](../ui/public/docs.html) and [docs.js](../ui/public/docs.js) serve the signed-in examples page. The page substitutes the deployment's base URLs in [llm.py](../ui/public/examples/llm.py) and [chat.py](../ui/public/examples/chat.py) for display, copy and download. It never inserts a token. Check this hostname logic when changing tunnel conventions.

## Terminal clients and model switching

| Entry point | Responsibility |
| --- | --- |
| [scripts/endpoint.py](../scripts/endpoint.py) | Checks URL schemes, refuses redirects and selects credentials. Personal tokens use the account gateway. Private installation keys are read only for the default loopback URLs. |
| [scripts/chat.py](../scripts/chat.py) | Interactive direct inference with in-memory history, optional thinking and a reply limit. Clearing or exiting drops client history. |
| [scripts/agent_chat.py](../scripts/agent_chat.py) | Persistent Aegra conversation. Prints the thread ID, supports `--thread` and starts another thread with `/new`. |
| [scripts/check.py](../scripts/check.py) | Tests missing and invalid credentials, the `local` alias, usage, chat and stream termination. Only the private local default polls model health. |
| [scripts/select_model.py](../scripts/select_model.py) | Resolves a public Hugging Face revision, resumes downloads, verifies shard hashes and replaces the generated root `.env` after verification. Creates the model key only when absent. |
| [scripts/activate.sh](../scripts/activate.sh) | Recreates the CPU deployment, includes the gateway override when running and checks the private API. On failure it can restore a previously saved `.env.previous`. |

Model selection happens at startup. The alias stays `local` and old threads remain in PostgreSQL across switches. Check the new template's reasoning behavior and context capacity. Use the [model switching instructions](../README.md#change-models) to prepare rollback before switching. The [Vulkan override](../compose.vulkan.yaml) is opt-in.

[Multi-token prediction](../README.md#multi-token-prediction) is set by `SPEC_TYPE`, `DRAFT_MODEL` and `DRAFT_N_MAX` in `.env`, read by the `llm` service in [compose.yaml](../compose.yaml). It is off unless `.env` enables it. The selector rewrites `.env` without these keys, so every switch disables MTP, including a switch back to Qwen4. This prevents a draft head from loading next to a model it does not match. If the selector learns to preserve or set these keys, pair each draft head with its main model and keep the off default for every other model.
