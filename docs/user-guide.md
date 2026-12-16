# User guide

[Quick start](../README.md) · [API reference](api.md) · [Host operations](operations.md)

This guide covers the browser chat, its settings and the terminal clients. To make API calls from your own code, see the [README examples](../README.md#example-requests) and the [API reference](api.md).

## Join with an invitation

Open the chat URL your host shared and select **Have an invite? Create account**. Enter your username, password, password confirmation and one-time code. Your display name is optional. Sign in with your username and password on subsequent visits.

Open **Account** at the bottom of the sidebar. On mobile, tap the menu icon first. Expand **Edit profile** or **Change password** to see the fields and Save button for that action. Both require your current password. The same page lets you sign out and generate, rotate or revoke your personal API token.

## Browser chat

The top-right controls are **Theme → API Docs → Settings**. On small screens, look for the moon or sun, book and sliders icons. The theme initially follows your device and the browser remembers your choice.

- **Conversations** appear in the sidebar. Search by title or select **New chat**. Press Enter to send and Shift+Enter for a new line.
- **Copy** below a reply copies its original Markdown, including tables, links and code fences. **Copy** inside a code block copies just the code.
- **Formatting** appears as the reply streams and when you reopen the conversation. User input stays literal. The browser loads markdown-it 15.1.0 locally with raw HTML and image loading disabled.

## Manage conversations and model settings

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

The browser saves preferences in thread metadata and sends them as `input.chat_settings` with each new turn. The graph checkpoints the last settings used. The system prompt is stored with the conversation, so keep secrets out of it. The context control changes how much history the graph sends. Large budgets can take minutes to process on CPU when a long history is not already cached. Reasoning options depend on the active model template.

## Python example scripts

Sign in and open **API Docs** in the header. It opens a new tab with **Copy** and **Download** buttons for each script. On the server itself, use [local API Docs](http://127.0.0.1:8090/docs.html).

1. Choose **Account → Generate token** in the chat sidebar. Save the token privately. The same token works for both examples.
2. Install Requests with `python3 -m pip install requests`. Download the script you want and open a terminal in the download directory.
3. Check the script's `base` URL, then run one of the commands below. The script prompts for your token without displaying it, or reads `HYPATIA_TOKEN` if set.

| Command | What it does |
| --- | --- |
| `python3 llm.py` | Streams a direct model reply. Supply earlier turns in `messages` for follow-ups. This does not create a sidebar chat. |
| `python3 chat.py` | Creates a saved thread, prints its ID and sends two messages. Refresh the sidebar to see it. |
| `HYPATIA_THREAD="<thread-id>" python3 chat.py` | Resumes a thread owned by your account. Replace the placeholder with the printed ID. |

The [LLM](../ui/public/examples/llm.py) and [chat](../ui/public/examples/chat.py) source files contain placeholder URLs. API Docs fills them in when you copy or download a script. On loopback it uses port 8091. For `chat.example.com` or `ui.example.com`, it uses `llm.example.com/v1` and `chat-api.example.com`. Adjust the URLs if your host uses a different naming scheme.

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

Aegra prints a thread ID on the first message. Resume with `python3 scripts/agent_chat.py --thread <UUID>`, optionally adding `--url`. Use `/new` to start another conversation without deleting the previous one and `/quit` to exit. The llama.cpp scripts accept a base URL with or without `/v1`.

`scripts/chat.py` streams replies as they arrive and keeps history in memory until you type `/clear` or exit with `/quit`. Ctrl+C during generation discards the current turn. Use `/clear` when nearing the context limit or after a model switch. Optional flags include `--max-tokens 2048` for longer replies and `--think` to request reasoning on supported models.
