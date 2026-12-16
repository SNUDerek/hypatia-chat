"""Authenticated, streaming gateways for the two internal inference services."""

import hmac
import re
import time
from collections import Counter
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from security import digest

router = APIRouter()
agent_key = Path("/run/agent-key").read_text().strip()
llm_key = Path("/run/llm-key").read_text().strip()
active = Counter()
generating = set()
removing = set()


async def identify(request):
    db = request.app.state.db
    if request.url.path.startswith("/web/"):
        if (
            request.headers.get("x-chat-ui") != "1"
            or request.headers.get("sec-fetch-site") == "cross-site"
        ):
            raise HTTPException(403, "Use the Hypatia interface.")
        uid = await db.fetchval(
            """SELECT account FROM hypatia.sessions
            WHERE digest=$1 AND expires>now()""",
            digest("session", request.cookies.get("hypatia", "")),
        )
    else:
        scheme, _, key = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not key.startswith("hyp_"):
            raise HTTPException(401, "API token required.")
        uid = await db.fetchval(
            """UPDATE hypatia.users SET token_used=now()
            WHERE token_hash=$1 RETURNING id""",
            digest("token", key),
        )
    if not uid or uid in removing:
        raise HTTPException(401, "Please sign in or supply a valid API token.")
    return uid


def agent_authorization(uid):
    mac = hmac.digest(agent_key.encode(), uid.encode(), "sha256").hex()
    return "Bearer " + uid + "." + mac


def chat_payload(body):
    # Only a new human turn may be submitted. Never proxy caller-supplied
    # checkpoint IDs, worker config, webhooks, interrupts or graph selection.
    data = body.get("input")
    if body.get("assistant_id") != "chat" or not isinstance(data, dict):
        raise HTTPException(422, "Specify the chat assistant and a message.")
    messages = data.get("messages")
    if not isinstance(messages, list) or len(messages) != 1 or not isinstance(messages[0], dict):
        raise HTTPException(422, "Submit one user message per turn.")
    m = messages[0]
    if (
        m.get("type", m.get("role")) not in ("human", "user")
        or not isinstance(m.get("content"), str)
        or not m["content"].strip()
    ):
        raise HTTPException(422, "A user text message is required.")
    inputs = {"messages": [{"type": "human", "content": m["content"]}]}
    if "chat_settings" in data:
        inputs["chat_settings"] = data["chat_settings"]
    return {"assistant_id": "chat", "input": inputs}


async def chat_target(request, uid, path, body):
    method = request.method
    route = path
    if path.startswith("/threads/"):
        tid, _, suffix = path[len("/threads/") :].partition("/")
        if tid != "search":
            if not re.fullmatch("[0-9a-f-]{36}", tid) or not await request.app.state.db.fetchval(
                "SELECT 1 FROM public.thread WHERE thread_id=$1 AND user_id=$2", tid, uid
            ):
                raise HTTPException(404, "Thread not found.")
            route = "/threads/id" + ("/" + suffix if suffix else "")
    if route in ("/threads/id/runs/wait", "/threads/id/runs/stream") and method == "POST":
        body = chat_payload(body)
        if route.endswith("/stream"):
            body["stream_mode"] = ["messages"]
    elif (route, method) in [("/threads", "POST"), ("/threads/id", "PATCH")]:
        metadata = body.get("metadata", {})
        if not isinstance(metadata, dict):
            raise HTTPException(422, "Expected metadata object.")
        body = {
            "metadata": {
                k: v
                for k, v in metadata.items()
                if k not in ("owner", "user_id", "assistant_id", "graph_id")
            }
        }
    elif method == "POST" and route in ("/threads/search", "/assistants/search", "/threads/id/history"):
        body = {
            k: v
            for k, v in body.items()
            if k in ("limit", "offset", "metadata", "sort_by", "sort_order", "status")
        }
    elif (
        method == "GET"
        and route in ("/threads", "/threads/id", "/threads/id/state", "/threads/id/history")
    ) or (method == "DELETE" and route == "/threads/id"):
        body = None
    else:
        raise HTTPException(404, "Unknown endpoint.")
    return "http://aegra:2026" + path, agent_authorization(uid), body


REPLY_MAX = 4096
_context = {"at": 0.0, "value": None}


async def server_limits(client):
    """Per-slot context of the running llama.cpp server, cached for 30 seconds."""
    if time.monotonic() - _context["at"] > 30 or _context["value"] is None:
        try:
            r = await client.get(
                "http://llm-api:8081/props", headers={"Authorization": "Bearer " + llm_key}, timeout=5
            )
            r.raise_for_status()
            _context["value"] = int(r.json()["default_generation_settings"]["n_ctx"])
            _context["at"] = time.monotonic()
        except (httpx.HTTPError, KeyError, TypeError, ValueError):
            if _context["value"] is None:
                raise HTTPException(503, "The model is starting. Please retry shortly.")
    context = _context["value"]
    return {"context": context, "max_reply": min(REPLY_MAX, context // 2)}


def raw_target(request, path, body):
    if request.method == "GET" and path == "/v1/models":
        body = None
    elif request.method == "POST" and path in ("/v1/chat/completions", "/v1/completions"):
        allowed = (
            "model",
            "messages",
            "prompt",
            "temperature",
            "top_p",
            "top_k",
            "min_p",
            "max_tokens",
            "max_completion_tokens",
            "stream",
            "stream_options",
            "stop",
            "seed",
            "frequency_penalty",
            "presence_penalty",
            "response_format",
            "tools",
            "tool_choice",
            "reasoning_effort",
            "chat_template_kwargs",
            "logprobs",
            "top_logprobs",
        )
        body = {k: v for k, v in body.items() if k in allowed}
        limit = body.pop("max_completion_tokens", body.get("max_tokens", 1024))
        if type(limit) is not int or not 1 <= limit <= REPLY_MAX:
            raise HTTPException(422, f"Use a reply limit from 1 to {REPLY_MAX} tokens.")
        body["max_tokens"] = limit
        if "prompt" in body and not isinstance(body["prompt"], str):
            raise HTTPException(422, "Submit one text prompt.")
        if path == "/v1/chat/completions":
            msgs = body.get("messages")
            if not isinstance(msgs, list) or not all(isinstance(m, dict) for m in msgs):
                raise HTTPException(422, "Expected a list of messages.")
    else:
        raise HTTPException(404, "Unknown endpoint.")
    return "http://llm-api:8081" + path, "Bearer " + llm_key, body


class GatewayResponse(StreamingResponse):
    """Release the account slot even if the downstream client disconnects."""

    def __init__(self, upstream, finish):
        self.finish = finish
        super().__init__(
            upstream.aiter_bytes(),
            status_code=upstream.status_code,
            headers={
                "Content-Type": upstream.headers.get("content-type", "application/json"),
                "Cache-Control": "no-store",
                "X-Accel-Buffering": "no",
            },
        )

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            await self.finish()


async def forward(request, path):
    uid = await identify(request)
    run = path.endswith(("/runs/stream", "/runs/wait", "/completions"))
    if run and uid in generating:
        raise HTTPException(429, "Wait for your current answer to finish.")
    if run:
        generating.add(uid)
    active[uid] += 1
    stream = None

    async def finish():
        if run:
            generating.discard(uid)
        active[uid] -= 1
        if not active[uid]:
            del active[uid]
        if stream:
            await stream.aclose()

    try:
        body = {}
        if request.method in ("POST", "PATCH"):
            try:
                body = await request.json()
            except ValueError:
                raise HTTPException(400, "JSON required.")
            if not isinstance(body, dict):
                raise HTTPException(422, "Expected an object.")
        if path.startswith("/v1/"):
            url, auth, body = raw_target(request, path, body)
        else:
            url, auth, body = await chat_target(request, uid, path, body)
        client = request.app.state.client
        upstream = client.build_request(
            request.method,
            url,
            json=body,
            headers={"Authorization": auth, "Accept-Encoding": "identity"},
        )
        stream = await client.send(upstream, stream=True)
        return GatewayResponse(stream, finish)
    except BaseException as exc:
        await finish()
        if isinstance(exc, httpx.HTTPError):
            raise HTTPException(502, "Service unavailable. Retry shortly.") from None
        raise


@router.api_route("/web/threads{tail:path}", methods=["GET", "POST", "DELETE", "PATCH"])
@router.api_route("/threads{tail:path}", methods=["GET", "POST", "DELETE", "PATCH"])
async def threads(request: Request, tail: str):
    return await forward(request, "/threads" + tail)


@router.post("/assistants/search")
async def assistants(request: Request):
    return await forward(request, "/assistants/search")


@router.api_route("/v1/{path:path}", methods=["GET", "POST"])
async def inference(request: Request, path: str):
    return await forward(request, "/v1/" + path)
