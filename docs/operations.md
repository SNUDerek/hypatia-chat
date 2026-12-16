# Host operations

[Quick start](../README.md) · [User guide](user-guide.md) · [API reference](api.md) · [Contributor guide](README.md)

This guide covers details for the person running the server: deployment notes, credentials, limits, model and performance tuning, and remote access. The [README](../README.md) covers first-time setup, starting and stopping, invites and tokens.

## Deployment notes

- **Upgrading an older deployment.** A single-user deployment should first back up the PostgreSQL volume and private configuration. The provisioning job preserves the original owner identity. It reads the username and password in `ui/login` only when first creating the administrator. Use a 3–32 character username and a 12–128 character password.
- **Credentials after setup.** After you sign in, password changes are stored in PostgreSQL. Editing `ui/login` does not reset an account. Repeating the provisioning command applies database updates without resetting credentials. Keep the pepper and database password when upgrading.
- **Model selection.** `scripts/select_model.py` resolves the current Hugging Face revision, resumes partial downloads within that revision and checks SHA-256 before replacing the generated `.env` file. Run one selector at a time. The first run generates the private `api-key` file. Stop the service before replacing the key and recreate the container afterward.

## Credentials and Git

The setup scripts generate secrets locally. Keep these files private and back them up separately if you need to restore a deployment.

| Ignored path | Purpose |
| --- | --- |
| `api-key` | Private llama.cpp credential |
| `agent/agent-key` | Internal identity signing secret and local owner credential |
| `agent/.env` | PostgreSQL administrator password and local user IDs |
| `accounts/secrets/` | Password pepper and restricted application database password. Losing the pepper breaks existing sign-ins |
| `ui/login` and `ui/.env` | Initial administrator credentials and local user IDs |
| `.env`, `.env.previous` | Model selection, performance settings and rollback |
| `backups/` and `*.key` | Private snapshots and local key files |

Git also ignores downloads and local project notes. Check `git status --short` and `git diff --cached` before committing. Ignore rules do not remove previously tracked files or secrets from history.

## Accounts and administration

- Invites have no expiration. Each works once and is consumed only when registration succeeds. Delete an unused code to revoke it.
- Usernames are case-insensitive and allow ASCII letters, digits, hyphens and underscores. The optional display name stays out of model prompts.
- One active token per user works on both APIs. Rotation or revocation invalidates the old token for subsequent calls. A password change terminates other browser sessions and leaves the API token in place.
- The administrator can delete another account after confirmation. This removes its sessions, token, conversations, runs and checkpoints from the live database. Wait for any active request to finish before retrying a busy deletion. There is no admin password reset or admin conversation browser. Existing backups can still contain deleted data.

## Privacy and operating limits

- Hypatia assigns a stable identity to each account. Both the gateway and Aegra enforce thread ownership. The admin UI lists account details and active invitations only.
- Conversations, system prompts, account names and active invite codes are readable in PostgreSQL. This deployment does not provide encrypted chat storage or end-to-end encryption. Anyone with sufficient server access can read them. Keep sensitive information out of test chats.
- Passwords use Argon2id with individual salts and a separate pepper. Sessions and personal tokens are stored as keyed hashes. Browser sessions expire after 14 days. Public UI cookies are Secure, HttpOnly and SameSite Strict. Use HTTPS for remote clients.
- Login, signup and profile changes share a limit of 15 attempts per minute per connecting address. Two inference slots allow concurrent users. The single-process account service limits each user to one active generation across both APIs. Additional simultaneous generations from that account receive HTTP 429. A disconnected client may leave a previously started run finishing on the server.
- Personal tokens work on the published hosts and on the loopback gateway at `http://127.0.0.1:8091` (append `/v1` for raw inference). The private ports 2026 and 8088 use internal keys. Keep private ports bound to loopback, and never publish the account service, PostgreSQL or the internal inference listener on port 8081 directly.

## Direct local access

For host-only access without accounts, use `http://127.0.0.1:8088/v1` as the OpenAI base URL, `local` as the model ID and the contents of `api-key` as the bearer token. The following Bash example streams the reply.

```bash
curl -N -H @<(printf 'Authorization: Bearer %s\n' "$(cat api-key)") \
  -H 'Content-Type: application/json' \
  -d '{"model":"local","messages":[{"role":"user","content":"Hello!"}],"stream":true}' \
  http://127.0.0.1:8088/v1/chat/completions
```

Check readiness with `curl -fsS http://127.0.0.1:8088/health`. Non-streaming chat responses include token usage. Use `docker compose logs --tail 50 llm` for timings. Keep the host port on loopback.

## Check the multi-user configuration

With Python requests installed and the current admin credentials available in `ui/login`, run `python3 tests/accounts.py`. It creates and removes temporary accounts, checks concurrent invite redemption, access restrictions, API tokens, streaming and simultaneous inference. The optional `TEST_UI`, `TEST_CHAT` and `TEST_RAW` environment variables point at your trusted HTTPS origins without a trailing slash or `/v1`. Use only your own installation because this test submits administrator credentials.

## Change models

Supply a public repository and exact GGUF path. For a split model, use the first shard. Use trusted models compatible with the pinned llama.cpp build. Example for a small test:

```sh
cp .env .env.previous
python3 scripts/select_model.py Qwen/Qwen2.5-0.5B-Instruct-GGUF qwen2.5-0.5b-instruct-q4_k_m.gguf && scripts/activate.sh
python3 scripts/check.py
```

The activation script waits for container health and runs the API checks. If either fails, it restores `.env.previous` in CPU mode when available. Refresh this backup before each switch.

Compose recreates the service when the model path changes. Existing downloads are preserved. To roll back, run `cp .env.previous .env && docker compose up -d`. Calling the selector without arguments returns to Qwen4 Q4_K_M. The model alias stays `local` and saved conversations remain across switches.

**Switching models turns off multi-token prediction.** The selector rewrites `.env` without the `SPEC_TYPE` and `DRAFT_MODEL` lines, so the new model starts without a draft head. This is deliberate. An MTP head only works with the model it was trained for, and loading the Qwen4 head next to another model makes activation fail and roll back. After returning to Qwen4 with the selector, re-add the [MTP lines](#multi-token-prediction) to `.env` and run `docker compose up -d`. A rollback with `.env.previous` restores whatever MTP setting that file held.

## Multi-token prediction

Qwen4 decodes about 25% faster on CPU with its multi-token prediction (MTP) head enabled. The ggml-org GGUF omits the head, so it comes from a separate verified download of unsloth's Q8_0 sidecar, 2.0 GB, carrying Qwen's December 2026 MTP weights. Enable it with these `.env` lines:

```sh
SPEC_TYPE=draft-mtp
DRAFT_MODEL=/models/unsloth/Qwen4-35B-A3B-GGUF/3260a77d6f04ad2a5b227b1915b6a1d148140fad/MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf
```

Download the file to that path under `models/` with `curl -L -o <path> https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/resolve/3260a77d6f04ad2a5b227b1915b6a1d148140fad/MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf` and check SHA-256 `09ee7bbed8eb6e8108c4d5eadbfb34f24e899a74ebae65a6675e7b0d660d7cf6`. `DRAFT_N_MAX` sets drafted tokens per step and defaults to 2. To disable MTP, remove the lines or set `SPEC_TYPE=none`, then run `docker compose up -d`.

Measured on eight CPU threads with 384-token replies, single stream:

| Draft tokens | Code | Prose | Explanation | Mean tokens/s |
|---|---|---|---|---|
| Off | 14.6 | 14.6 | 14.7 | 14.7 |
| 1 | 19.2 | 16.3 | 17.9 | 17.8 |
| 2 (default) | 20.5 | 15.3 | 18.8 | 18.3 |
| 3 | 21.4 | 14.1 | 18.8 | 18.1 |

Gains depend on how predictable the text is. Code and structured explanations benefit most, while creative prose gains little and becomes slower than baseline with three draft tokens. Results at temperature 1.0 were close to greedy decoding. MTP works with both slots. Two simultaneous streams each measured 13 to 15 tokens per second. Prompt processing is about 5% slower. Look for `loading draft model` in the llama.cpp logs to confirm it is active.

## Context size

`CONTEXT` is the total for all slots. Each of the `PARALLEL` slots gets an equal share. The default of 262,144 with two slots gives 131,072 tokens per slot. `KV_TYPE` sets the KV cache precision, `q8_0` by default. Set `KV_TYPE=f16` for full precision at twice the cache memory. Set these in `.env` or the shell.

The chat UI, agent graph and account gateway read the per-slot limit from llama.cpp at runtime, so changing `CONTEXT` or `PARALLEL` needs only `docker compose up -d`. The settings dialog lists budgets up to the new limit within 30 seconds. Saved chats with a larger budget are reduced to the limit for each turn. The reply limit stays at 4,096 tokens, or half the per-slot context when that is smaller.

Measured with Qwen4 Q4_K_M, MTP and an 8-bit cache, memory is allocated when the server starts and does not grow as context fills:

| Total context | System memory used |
|---|---|
| 16,384, 16-bit cache | 19 GB |
| 1,048,576, 16-bit cache | 47 GB |
| 1,048,576, 8-bit cache | 35 GB |

Qwen4 keeps a full KV cache for only 10 of its 40 layers, so long context is cheap in memory. Other models can need several times more, so lower `CONTEXT` before switching to one. Prompt processing runs at about 64 tokens per second on CPU, so a 128K prompt takes about 35 minutes the first time. llama.cpp reuses the cached prefix of a continuing chat, but a slot that served someone else must process the history again. Generation speed was unchanged with 26,000 tokens of context.

## Compare CPU and Vulkan

CPU mode uses eight threads (`THREADS`). The optional Vulkan override maps only the render device. Try partial offload on the Radeon 780M with

```sh
GPU_LAYERS=12 docker compose -f compose.yaml -f compose.vulkan.yaml up -d
python3 scripts/check.py
```

Inspect the logs for offloaded layers. Compare identical prompts after warmup. Return to CPU with `docker compose up -d`. MTP has not been tested with the Vulkan override.

## Docker networking and optional Cloudflare Tunnel

The Aegra service uses the inference gateway over Docker DNS even for local chat. The `llm-tunnel` network and the gateway override are therefore required for chat, not only for remote access. Local use requires no Cloudflare account. For remote access, replace every example hostname with a domain you control before sending credentials.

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

4. Keep API caching disabled and host ports bound to loopback. Run the [terminal checks](user-guide.md#terminal-chat) with your own URLs. Verify unauthorized calls return 401 and authenticated streaming works before sending private prompts.

## Document search

The optional [search](../search/) stack adds offline, CPU-only retrieval with Weaviate. It is not yet connected to chat. See [document search](search.md) for setup, status and open decisions.
