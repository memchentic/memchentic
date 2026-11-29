"""MCP capture pacing: tool results carry a nudge after a stretch without writes."""

from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from memchentic.mcp import pacing
from support import register_user

_MINUTE = 60.0


def _call(client: TestClient, token: str, name: str, args: dict[str, Any]) -> list[str]:
    """Call an MCP tool and return the text of every content block."""
    resp = client.post(
        "/mcp",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
        },
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": args},
        },
    )
    resp.raise_for_status()
    result = resp.json()["result"]
    assert result.get("isError") is not True, result
    return [block.get("text", "") for block in result["content"]]


def _nudged(texts: list[str]) -> bool:
    return any(text.startswith("memchentic nudge:") for text in texts)


def test_nudge_after_stretch_without_writes_and_not_after_a_write(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A read gets a nudge after 20 min without writes; a fresh write clears it."""
    pacing.reset()
    offset = [0.0]
    real_time = time.time
    monkeypatch.setattr(pacing.time, "time", lambda: real_time() + offset[0])
    token = register_user(client).token
    query = {"query": uuid.uuid4().hex}

    assert not _nudged(_call(client, token, "find", query))

    offset[0] = 25 * _MINUTE
    assert _nudged(_call(client, token, "find", query))
    assert not _nudged(_call(client, token, "find", query)), "nudge is rate-limited"

    _call(client, token, "remember", {"title": "pacing check", "body": uuid.uuid4().hex})
    offset[0] = 30 * _MINUTE
    assert not _nudged(_call(client, token, "find", query))


def test_nudge_disabled_when_threshold_is_zero() -> None:
    """A threshold of 0 never nudges and never touches the database."""
    pacing.reset()
    nudge = asyncio.run(
        pacing.capture_nudge(None, uuid.uuid4(), "find", threshold_minutes=0)  # type: ignore[arg-type]
    )
    assert nudge is None
