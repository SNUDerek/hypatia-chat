# Extending Hypatia

Read [Architecture](architecture.md) to trace a request from its public origin to the model and database. Use the [Feature reference](features.md) to find the code that owns a behavior. For installation, starting and stopping, invites and API examples, see the [project README](../README.md).

| Page | Audience | Contents |
| --- | --- | --- |
| [User guide](user-guide.md) | Invited users | Browser chat, conversation settings, example scripts and terminal clients |
| [API reference](api.md) | API users | Both APIs, accepted fields, endpoints, streaming and errors |
| [Host operations](operations.md) | Server owner | Credentials, limits, model switching, MTP, context size, Vulkan and remote access |
| [Document search](search.md) | Server owner | Weaviate retrieval stack status and open decisions |
| [Architecture](architecture.md), [Feature reference](features.md) | Contributors | Request paths, data ownership and where behavior lives |

## Where to start a change

| Change | Start here | Also check |
| --- | --- | --- |
| Chat UI or Markdown | [chat.js](../ui/public/chat.js), [index.html](../ui/public/index.html), [style.css](../ui/public/style.css) | Reopened and streamed replies, clipboard, mobile drawer, light and dark themes |
| Account or admin action | [account.js](../ui/public/account.js), [main.py](../accounts/main.py) | [Database permissions and deletion](../accounts/schema.sql), [account integration tests](../tests/accounts.py) |
| Model setting | [Settings lifecycle](features.md#model-settings-and-memory) | Old threads, browser defaults, graph validation and the separate raw API allowlist |
| New graph node or tool | [graph.py](../agent/graph.py), [aegra.json](../agent/aegra.json) | Authentication, checkpoint compatibility, streaming consumers, [agent build context](../agent/.dockerignore) |
| New public endpoint | [Request paths](architecture.md#how-requests-travel), [proxy.py](../accounts/proxy.py) | Relevant Nginx location, ownership checks, request and response schemas, [API Docs](../ui/public/docs.html) |
| Document search | [Search status](search.md), [rag_baseline.py](../search/rag_baseline.py), [search compose](../search/compose.yaml), [handoff](../search/HANDOFF.md) | Tokenization is fixed per collection, e5 query and passage prefixes, embedder and reranker image rebuilds, anonymous access before exposure |
| Model or hardware tuning | [compose.yaml](../compose.yaml), [model selection](../scripts/select_model.py) | Template support, per-slot capacity, [activation and rollback](../scripts/activate.sh), [MTP draft head](features.md#terminal-clients-and-model-switching) matching the model |

## What needs a rebuild

Run commands from the repository root. The three Compose projects have separate lifecycles. A root-level `docker compose up` does not deploy the agent or UI.

- **Static UI files** under [ui/public](../ui/public/) are bind-mounted. Refresh the browser to pick up changes. A checkout used by running containers serves edits immediately.
- **Nginx configuration** is mounted from [ui/nginx.conf](../ui/nginx.conf), [agent/proxy.conf](../agent/proxy.conf) and [gateway.conf](../gateway.conf). Recreate the affected proxy to pick up a replaced file. Preserve the tunnel override when managing the inference gateway.
- **Agent and accounts Python** are copied into separate images. Check both the Dockerfile and `.dockerignore` when adding modules. The [agent image](../agent/Dockerfile) explicitly lists its dependencies and entry files. The [accounts image](../accounts/Dockerfile) copies top-level Python and SQL files.
- **Schema changes** run through [migrate.py](../accounts/migrate.py) and [schema.sql](../accounts/schema.sql). Make changes repeatable. Back up the database before changing stored data. Follow the [bootstrap order](../README.md#3-start) on a fresh host. The `history` volume holds accounts and conversations together.

Examples for an existing installation, run individually as needed. Recreating services can interrupt requests.

```sh
# Rebuild a changed graph or account gateway
docker compose -f agent/compose.yaml up -d --build --wait aegra
docker compose -f agent/compose.yaml up -d --build --wait accounts

# Reload one of the three Nginx configurations
docker compose -f ui/compose.yaml up -d --force-recreate chat-ui
docker compose -f agent/compose.yaml up -d --no-deps --force-recreate agent-proxy
docker compose -f compose.yaml -f compose.tunnel.yaml up -d --no-deps --force-recreate gateway
```

## Verification

Choose checks that exercise the changed path. A direct llama.cpp health check cannot verify the account gateway or saved chat.

| Scope | Check | Expected result |
| --- | --- | --- |
| Compose | Run the configuration checks below after setup | All files resolve with the generated environment and no secrets printed |
| Direct inference | `env -u HYPATIA_TOKEN python3 scripts/check.py` | Unauthorized requests fail, model listing and usage are present, stream ends with `[DONE]` |
| Account gateway | Set `HYPATIA_TOKEN` privately, then run `python3 scripts/check.py` and `python3 scripts/agent_chat.py` | Both use the personal token gateway. Reopen the saved chat in the same user's browser |
| Access and persistence | [tests/accounts.py](../tests/accounts.py) | Invite race, profile updates, token rotation, cross-user denials, concurrent generation and user deletion pass |
| Browser | Use a disposable account on desktop and mobile | Send and reopen a chat, copy Markdown, change a setting, rename and delete only the test thread |
| Public routing | Repeat affected calls through a trusted HTTPS origin | Correct authentication, incremental streaming and completion. Check the relevant proxy if loopback works but the public route fails |

```sh
docker compose -f compose.yaml -f compose.tunnel.yaml config -q
docker compose -f compose.yaml -f compose.vulkan.yaml config -q
docker compose -f agent/compose.yaml config -q
docker compose -f ui/compose.yaml config -q
```

The account integration test uses real services and creates and deletes disposable users. It reads administrator credentials from `ui/login`, which can become stale after a password change. Check [test prerequisites](operations.md#check-the-multi-user-configuration) first. The Vulkan check needs the render group setting generated on a GPU host.

## Documentation and privacy

Keep hostnames generic and use placeholders for credentials. Avoid copying private deployment files, live conversations or test tokens into fixtures and screenshots. When changing an API, update the relevant [root examples](../README.md#example-requests), [API reference](api.md), [agent guide](../agent/README.md), and browser [example scripts](../ui/public/examples/). Keep the route and ownership descriptions here aligned with the running code.
