"""WebSocket connection manager + event broadcaster.

A single process-wide manager keeps the set of connected dashboard clients and a
replay buffer of the last 50 events so a reconnecting client can catch up.
Agents call :func:`broadcast` (sync-safe) to stream activity to the UI.
"""
from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket

from utils.logger import get_logger

log = get_logger("ws")


class ConnectionManager:
    def __init__(self, replay: int = 50):
        self.active: list[WebSocket] = []
        self.buffer: deque[dict] = deque(maxlen=replay)
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.append(ws)
        # replay recent events to the freshly connected client
        for event in list(self.buffer):
            try:
                await ws.send_json(event)
            except Exception:
                break

    def disconnect(self, ws: WebSocket) -> None:
        if ws in self.active:
            self.active.remove(ws)

    async def send(self, event: dict[str, Any]) -> None:
        self.buffer.append(event)
        dead = []
        for ws in list(self.active):
            try:
                await ws.send_json(event)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


manager = ConnectionManager()


def _normalise(event: dict[str, Any]) -> dict[str, Any]:
    event.setdefault("timestamp", datetime.now(timezone.utc).isoformat())
    return event


async def broadcast(event: dict[str, Any]) -> None:
    await manager.send(_normalise(event))


def broadcast_threadsafe(event: dict[str, Any]) -> None:
    """Fire-and-forget broadcast usable from sync code / background threads."""
    event = _normalise(event)
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(manager.send(event))
    except RuntimeError:
        # no running loop (called from a worker thread) — run a transient loop
        try:
            asyncio.run(manager.send(event))
        except Exception as exc:  # pragma: no cover
            log.debug("threadsafe broadcast skipped: %s", exc)
