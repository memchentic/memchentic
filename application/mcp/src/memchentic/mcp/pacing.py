"""Capture pacing: remind an active caller to save after a stretch without writes."""

from __future__ import annotations

import time
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from memchentic.models.entities import Memory

WRITE_TOOLS = frozenset({"remember", "guide_write", "revise"})

# A gap this long between tool calls starts a new working stretch.
_IDLE_RESET_SECONDS = 3600.0


@dataclass
class _Stretch:
    active_since: float
    last_seen: float
    last_nudged: float = 0.0


# Per-process state. With several replicas a caller may get a nudge slightly
# early or late; the last-write time always comes from the database.
_stretches: dict[UUID, _Stretch] = {}


def reset() -> None:
    """Forget all working stretches (tests)."""
    _stretches.clear()


async def capture_nudge(
    session: AsyncSession,
    user_id: UUID,
    tool: str,
    *,
    threshold_minutes: int,
    now: float | None = None,
) -> str | None:
    """Return a capture nudge for ``tool``'s result, or ``None``.

    A nudge is due when the caller has been calling tools for at least
    ``threshold_minutes`` without saving anything, and no nudge was sent in
    the last ``threshold_minutes``.

    Args:
        session: Request database session (RLS-scoped to the caller).
        user_id: Caller's user id.
        tool: Name of the tool that was just called.
        threshold_minutes: Minutes without a write before nudging; 0 disables.
        now: Current epoch seconds (tests).

    Returns:
        Nudge text, or ``None`` when no nudge is due.
    """
    if threshold_minutes <= 0:
        return None
    now = time.time() if now is None else now
    stretch = _stretches.get(user_id)
    if stretch is None or now - stretch.last_seen > _IDLE_RESET_SECONDS:
        stretch = _Stretch(active_since=now, last_seen=now)
        _stretches[user_id] = stretch
    stretch.last_seen = now
    if tool in WRITE_TOOLS:
        stretch.active_since = now
        return None

    threshold = threshold_minutes * 60.0
    if now - stretch.active_since < threshold or now - stretch.last_nudged < threshold:
        return None
    last_write = await session.scalar(
        select(func.max(Memory.updated_at)).where(
            or_(Memory.created_by_user_id == user_id, Memory.updated_by_user_id == user_id)
        )
    )
    if last_write is not None and now - last_write.timestamp() < threshold:
        stretch.active_since = max(stretch.active_since, last_write.timestamp())
        return None

    stretch.last_nudged = now
    minutes = int((now - stretch.active_since) // 60)
    return (
        f"memchentic nudge: nothing saved in {minutes} min of activity. If you learned "
        "anything durable since your last save (a root cause, decision, workflow, "
        "preference or quirk), save it now with remember or guide_write, then continue."
    )
