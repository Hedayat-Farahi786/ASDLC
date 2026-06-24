"""Shared API dependencies and background-task helpers."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from database import session_scope
from utils.logger import get_logger

log = get_logger("api.deps")


def run_in_background(coro_factory: Callable[[object], Awaitable]) -> None:
    """Launch a pipeline coroutine with its own DB session, fully detached.

    ``coro_factory`` receives a fresh Session and returns the coroutine to await.
    The session is closed when the task finishes.
    """

    async def _runner():
        db = session_scope()
        try:
            await coro_factory(db)
        except Exception as exc:  # never let a background crash go silent
            log.exception("background pipeline failed: %s", exc)
        finally:
            db.close()

    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_runner())
    except RuntimeError:
        asyncio.run(_runner())
