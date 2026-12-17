"""Checks that the configured Ollama or OpenRouter connection can run agents: the host answers, the key is
accepted, the model exists, it replies in reasonable time and it can call tools (agents depend on that)."""

import time
from typing import Any

import httpx

from app.api.schemas.ai_mode import VerifyCheck, VerifyResult
from app.domain.enums import AssistantProvider
from app.llm.client import LLMRequestError, call_chat_completions, list_models

REPLY_TIMEOUT_SECONDS = 60.0
SLOW_SECONDS = 20.0
# The largest agent conversation measured (prompt, tools, nmap and SSH output, reasoning) was about 40,000
# tokens. Above the window Ollama drops the start of it without an error.
MIN_CONTEXT_TOKENS = 65536

PING_TOOL = {
    "type": "function",
    "function": {
        "name": "ping",
        "description": "Replies pong. Call it when asked to ping.",
        "parameters": {"type": "object", "properties": {}},
    },
}


async def _check_key(base_url: str, api_key: str | None) -> VerifyCheck:
    if not api_key:
        return VerifyCheck(
            id="key", status="fail", title="No OpenRouter API key", detail="Enter or save a key."
        )
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                base_url.rstrip("/") + "/auth/key", headers={"Authorization": f"Bearer {api_key}"}
            )
    except httpx.HTTPError as exc:
        return VerifyCheck(id="key", status="fail", title="OpenRouter is not reachable", detail=str(exc))
    if response.status_code in (401, 403):
        return VerifyCheck(id="key", status="fail", title="OpenRouter rejected the API key")
    if response.is_error:
        return VerifyCheck(
            id="key",
            status="fail",
            title="OpenRouter key check failed",
            detail=f"HTTP {response.status_code}",
        )
    return VerifyCheck(id="key", status="ok", title="OpenRouter accepted the API key")


async def _check_reply(base_url: str, api_key: str | None, model: str, timeout: float) -> VerifyCheck:
    started = time.monotonic()
    try:
        data = await call_chat_completions(
            base_url=base_url,
            api_key=api_key,
            model=model,
            messages=[{"role": "user", "content": "Reply with just: ok"}],
            timeout=timeout,
            max_tokens=16,
        )
    except LLMRequestError as exc:
        return VerifyCheck(id="reply", status="fail", title="Model did not respond", detail=str(exc))
    elapsed = time.monotonic() - started
    message: dict[str, Any] = (data.get("choices") or [{}])[0].get("message") or {}
    # A thinking model can spend the whole small budget before answering. Servers name that field differently.
    if not any(message.get(field) for field in ("content", "reasoning", "reasoning_content")):
        return VerifyCheck(id="reply", status="fail", title="Model returned an empty reply")
    if elapsed > SLOW_SECONDS:
        return VerifyCheck(
            id="reply",
            status="warn",
            title=f"Model is slow ({elapsed:.1f}s for a trivial reply)",
            detail="A real run sends much larger prompts and may exceed the model call timeout.",
        )
    return VerifyCheck(id="reply", status="ok", title=f"Model replied in {elapsed:.1f}s")


async def _check_context(base_url: str, model: str) -> VerifyCheck | None:
    """The context size Ollama loaded the model with (its /api/ps, right after the reply check loaded it).
    Other OpenAI-compatible servers have no such endpoint and an older Ollama does not report it: then
    there is nothing to check, so no line is shown."""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(base_url.rstrip("/").removesuffix("/v1") + "/api/ps")
        loaded = response.json().get("models") or []
    except (httpx.HTTPError, ValueError, AttributeError):
        return None
    size = next((m.get("context_length") for m in loaded if model in (m.get("name"), m.get("model"))), None)
    if not isinstance(size, int):
        return None
    if size < MIN_CONTEXT_TOKENS:
        return VerifyCheck(
            id="context",
            status="warn",
            title=f"Context window is only {size:,} tokens",
            detail=f"Agents need {MIN_CONTEXT_TOKENS:,} or more: a long run reaches about 40,000, and Ollama "
            "drops the start of a longer conversation without an error. Set OLLAMA_CONTEXT_LENGTH=65536 (or "
            "Context length in the Ollama app) on the Ollama host, restart Ollama and test again.",
        )
    return VerifyCheck(id="context", status="ok", title=f"Context window is {size:,} tokens")


async def _check_tools(base_url: str, api_key: str | None, model: str, timeout: float) -> VerifyCheck:
    try:
        data = await call_chat_completions(
            base_url=base_url,
            api_key=api_key,
            model=model,
            messages=[{"role": "user", "content": "Call the ping tool."}],
            tools=[PING_TOOL],
            timeout=timeout,
            max_tokens=512,
        )
    except LLMRequestError as exc:
        return VerifyCheck(id="tools", status="fail", title="Tool calling request failed", detail=str(exc))
    message: dict[str, Any] = (data.get("choices") or [{}])[0].get("message") or {}
    calls = message.get("tool_calls") or []
    if any((call.get("function") or {}).get("name") == "ping" for call in calls):
        return VerifyCheck(id="tools", status="ok", title="Model can call tools")
    return VerifyCheck(
        id="tools",
        status="fail",
        title="Model did not call the test tool",
        detail="Agents work through tool calls; pick a model that supports tool calling.",
    )


async def check_connection(
    provider: AssistantProvider,
    base_url: str,
    model: str,
    api_key: str | None,
    timeout: float = REPLY_TIMEOUT_SECONDS,
    *,
    for_chat_assistant: bool = True,
) -> VerifyResult:
    """`for_chat_assistant=True` (the chat panel's own connection) appends a note that AI Mode
    agents are a separate connection, on Ollama by default. Callers testing an agents' own
    connection (the agents' default LLM, or one specific agent) pass `for_chat_assistant=False` -
    that note would be actively wrong there: the whole point of that test is confirming what
    agents actually use, which may well be OpenRouter."""
    checks: list[VerifyCheck] = []

    if provider == AssistantProvider.OPENROUTER:
        checks.append(await _check_key(base_url, api_key))
    try:
        models = await list_models(base_url, timeout=10, api_key=api_key)
    except LLMRequestError as exc:
        checks.append(
            VerifyCheck(
                id="host",
                status="fail",
                title="Host did not list its models",
                detail=f"{base_url}: {exc}",
            )
        )
        return VerifyResult(ok=False, checks=checks)
    checks.append(
        VerifyCheck(
            id="host", status="ok", title="Host answers", detail=f"{base_url} lists {len(models)} model(s)."
        )
    )

    if model not in models:
        shown = ", ".join(models[:10]) + (" ..." if len(models) > 10 else "")
        checks.append(
            VerifyCheck(
                id="model",
                status="fail",
                title=f"Model {model} is not available",
                detail=f"Available: {shown or 'none'}.",
            )
        )
        return VerifyResult(ok=False, checks=checks)
    checks.append(VerifyCheck(id="model", status="ok", title=f"Model {model} is available"))

    if all(c.status != "fail" for c in checks):
        checks.append(await _check_reply(base_url, api_key, model, timeout))
        if provider == AssistantProvider.OLLAMA and checks[-1].status != "fail":
            context = await _check_context(base_url, model)
            if context is not None:
                checks.append(context)
        checks.append(await _check_tools(base_url, api_key, model, timeout))
    if provider == AssistantProvider.OPENROUTER and for_chat_assistant:
        checks.append(
            VerifyCheck(
                id="agents",
                status="info",
                title="AI Mode agents run on Ollama",
                detail="This connection serves the chat assistant; agents use the Ollama provider.",
            )
        )
    return VerifyResult(ok=all(c.status != "fail" for c in checks), checks=checks)
