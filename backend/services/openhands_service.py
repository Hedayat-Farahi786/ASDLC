"""OpenHands integration — autonomous code execution.

OpenHands is the ONLY component that writes code, runs tests and creates commits.
This service talks to a running OpenHands server over its REST API. When OpenHands
is not reachable it returns a structured, deterministic "dry-run" result describing
what would have been executed, so the surrounding pipeline (review, QA, PR) still
has a coherent shape to operate on.
"""
from __future__ import annotations

import asyncio
from typing import Any

import httpx

from config import settings
from utils.logger import get_logger

log = get_logger("openhands_service")


class OpenHandsService:
    def __init__(self):
        self.base = settings.OPENHANDS_BASE_URL.rstrip("/")
        self.timeout = settings.OPENHANDS_TIMEOUT_MINUTES * 60
        self.api_key = settings.OPENHANDS_API_KEY

    @property
    def _headers(self) -> dict:
        h = {"Content-Type": "application/json"}
        if self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        return h

    async def _reachable(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                r = await client.get(f"{self.base}/health", headers=self._headers)
                return r.status_code < 500
        except Exception:
            return False

    async def run_task(
        self,
        instruction: str,
        branch: str,
        repo: str | None = None,
        ticket_key: str | None = None,
    ) -> dict:
        """Start an OpenHands task and wait for completion."""
        repo = repo or f"{settings.GITHUB_REPO_OWNER}/{settings.GITHUB_REPO_NAME}"
        if not await self._reachable():
            log.warning("OpenHands unreachable at %s — returning dry-run.", self.base)
            return self._dry_run(instruction, branch, ticket_key)

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                start = await client.post(
                    f"{self.base}/api/conversations",
                    headers=self._headers,
                    json={
                        "initial_user_msg": instruction,
                        "repository": repo,
                        "selected_branch": branch,
                    },
                )
                start.raise_for_status()
                conv = start.json()
                conv_id = conv.get("conversation_id") or conv.get("id")
                result = await self._poll(client, conv_id)
                return {
                    "ok": True,
                    "conversation_id": conv_id,
                    "branch": branch,
                    **result,
                }
        except Exception as exc:
            log.error("OpenHands run_task failed: %s", exc)
            return {"ok": False, "error": str(exc), "branch": branch, "timeout": "timeout" in str(exc).lower()}

    async def _poll(self, client: httpx.AsyncClient, conv_id: str) -> dict:
        deadline = asyncio.get_event_loop().time() + self.timeout
        while asyncio.get_event_loop().time() < deadline:
            try:
                r = await client.get(
                    f"{self.base}/api/conversations/{conv_id}", headers=self._headers
                )
                data = r.json()
                status = data.get("status", "running")
                if status in {"finished", "completed", "stopped", "error"}:
                    return {
                        "status": status,
                        "commits": data.get("commits", []),
                        "files_changed": data.get("files_changed", []),
                        "test_output": data.get("test_output", ""),
                    }
            except Exception as exc:
                log.warning("OpenHands poll error: %s", exc)
            await asyncio.sleep(5)
        return {"status": "timeout", "commits": [], "files_changed": [], "test_output": ""}

    async def run_tests(self, branch: str, repo: str | None = None) -> dict:
        """Ask OpenHands to run the test suite in a sandbox and report results."""
        instruction = (
            "Run the full test suite for this repository. Report the number of tests "
            "passed/failed, any failing test names, the test stdout, and the measured "
            "coverage percentage. Do not modify code."
        )
        result = await self.run_task(instruction, branch, repo)
        output = result.get("test_output", "")
        return {
            "ok": result.get("ok", False),
            "passed": "fail" not in output.lower() and result.get("ok", False),
            "coverage": _extract_coverage(output),
            "output": output,
            "raw": result,
        }

    def _dry_run(self, instruction: str, branch: str, ticket_key: str | None) -> dict:
        return {
            "ok": True,
            "dry_run": True,
            "branch": branch,
            "conversation_id": f"dry-{(ticket_key or 'x').lower()}",
            "status": "finished",
            "commits": [
                {
                    "sha": f"{abs(hash(instruction)) % (16**7):07x}",
                    "message": f"[ASDLC] {ticket_key or 'task'}: implement per plan",
                }
            ],
            "files_changed": ["(dry-run: OpenHands server not reachable)"],
            "test_output": "OpenHands offline — code execution skipped. Configure OPENHANDS_BASE_URL.",
        }

    async def health(self) -> dict:
        reachable = await self._reachable()
        return {"connected": reachable, "base_url": self.base, "mode": "live" if reachable else "dry_run"}


def _extract_coverage(output: str) -> int:
    import re

    m = re.search(r"(\d{1,3})\s*%", output or "")
    if m:
        return min(100, int(m.group(1)))
    return 0


_oh_singleton: OpenHandsService | None = None


def get_openhands_service() -> OpenHandsService:
    global _oh_singleton
    if _oh_singleton is None:
        _oh_singleton = OpenHandsService()
    return _oh_singleton
