"""One inference call per turn. Aegra supplies the per-thread checkpointer."""
import time
from pathlib import Path
from typing import Literal, NotRequired

import httpx
from langchain_core.messages import SystemMessage, trim_messages
from langchain_core.messages.utils import count_tokens_approximately
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, MessagesState, StateGraph
from pydantic import BaseModel, Field


class ChatSettings(BaseModel):
    system_prompt: str = Field("You are Hypatia, a chat assistant", max_length=4000)
    temperature: float = Field(0.6, ge=0, le=2)
    top_p: float = Field(0.9, gt=0, le=1)
    reasoning: Literal["off", "low", "high", "xhigh"] = "off"
    # Upper bound is the live server context, applied per turn in respond().
    context: int = Field(6144, ge=2048, le=1_048_576)
    max_tokens: int = Field(1024, ge=64, le=4096)


class ChatState(MessagesState):
    chat_settings: NotRequired[dict]


LLM_KEY = Path("/run/llm-key").read_text().strip()
model = ChatOpenAI(
    model="local",
    base_url="http://llm-api:8081/v1",
    api_key=LLM_KEY,
    timeout=240,
    max_retries=1,
)


_server = {"at": 0.0, "context": None}


async def server_context():
    """Per-slot context of the running llama.cpp server, cached for 30 seconds."""
    if time.monotonic() - _server["at"] > 30 or _server["context"] is None:
        try:
            async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
                r = await client.get(
                    "http://llm-api:8081/props", headers={"Authorization": "Bearer " + LLM_KEY}
                )
                r.raise_for_status()
                n_ctx = int(r.json()["default_generation_settings"]["n_ctx"])
                _server.update(at=time.monotonic(), context=n_ctx)
        except (httpx.HTTPError, KeyError, TypeError, ValueError):
            pass  # Keep the last known value. llama.cpp still rejects oversized prompts.
    return _server["context"]


async def respond(state: ChatState):
    settings = ChatSettings.model_validate(state.get("chat_settings") or {})
    system = [SystemMessage(content=settings.system_prompt)] if settings.system_prompt else []
    # Saved budgets above the current server limit shrink to fit it.
    limit = await server_context()
    context = min(settings.context, limit) if limit else settings.context
    # Reserve space for the reply and template overhead before selecting turns.
    budget = context - settings.max_tokens - 256 - count_tokens_approximately(system)
    if budget < 256:
        raise ValueError("Increase context or shorten the system prompt or reply limit.")
    history = trim_messages(
        state["messages"],
        strategy="last",
        start_on="human",
        token_counter=count_tokens_approximately,
        max_tokens=budget,
    )
    if not history:
        raise ValueError("Shorten the message or increase the context budget.")
    template = {"enable_thinking": settings.reasoning != "off"}
    if template["enable_thinking"]:
        template["reasoning_effort"] = settings.reasoning
    reply = await model.ainvoke(
        system + history,
        temperature=settings.temperature,
        top_p=settings.top_p,
        max_tokens=settings.max_tokens,
        extra_body={"chat_template_kwargs": template},
    )
    if not reply.content:
        raise ValueError("No answer returned. Reduce reasoning or raise the reply limit.")
    return {"messages": [reply]}


builder = StateGraph(ChatState)
builder.add_node("respond", respond)
builder.add_edge(START, "respond")
builder.add_edge("respond", END)
graph = builder.compile()
