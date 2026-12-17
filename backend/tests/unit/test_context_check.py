from typing import Any

import httpx
import pytest

from app.llm import connection_check
from app.llm.connection_check import _check_context

MODEL = "gpt-oss:20b"


def _ollama(monkeypatch: pytest.MonkeyPatch, status: int, body: Any) -> list[str]:
    urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        urls.append(str(request.url))
        return httpx.Response(status, json=body)

    real = httpx.AsyncClient
    monkeypatch.setattr(
        connection_check.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw)
    )
    return urls


@pytest.mark.asyncio
async def test_small_context_window_warns(monkeypatch: pytest.MonkeyPatch) -> None:
    urls = _ollama(monkeypatch, 200, {"models": [{"name": MODEL, "model": MODEL, "context_length": 32768}]})
    check = await _check_context("http://h:11434/v1", MODEL)
    assert urls == ["http://h:11434/api/ps"]
    assert check is not None and check.status == "warn"
    assert "32,768" in check.title and "OLLAMA_CONTEXT_LENGTH" in check.detail


@pytest.mark.asyncio
async def test_large_context_window_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    _ollama(monkeypatch, 200, {"models": [{"name": MODEL, "model": MODEL, "context_length": 65536}]})
    check = await _check_context("http://h:11434/v1", MODEL)
    assert check is not None and check.status == "ok" and "65,536" in check.title


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "body"),
    [
        (404, {"error": "not found"}),  # not Ollama
        (200, {"models": [{"name": MODEL}]}),  # an Ollama too old to report it
        (200, {"models": [{"name": "other:7b", "context_length": 2048}]}),  # only another model loaded
        (200, ["unexpected"]),
    ],
)
async def test_nothing_shown_when_the_server_does_not_say(
    monkeypatch: pytest.MonkeyPatch, status: int, body: Any
) -> None:
    _ollama(monkeypatch, status, body)
    assert await _check_context("http://h:11434/v1", MODEL) is None
