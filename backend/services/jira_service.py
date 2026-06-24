"""Jira REST API v3 client.

Source of truth for all work items. Implements epic/story/task creation, status
transitions, comments and story points. Uses basic auth (email + API token) per
Atlassian Cloud. When Jira is not configured the service operates in a local
"shadow" mode: it returns deterministic synthetic keys so the rest of the
pipeline (and the UI) remains fully functional for demos.
"""
from __future__ import annotations

import asyncio
import base64
from typing import Any

import httpx

from config import settings
from utils.logger import get_logger

log = get_logger("jira_service")


class JiraService:
    def __init__(self):
        self.base = settings.JIRA_BASE_URL
        self.project_key = settings.JIRA_PROJECT_KEY
        self.sp_field = settings.JIRA_STORY_POINTS_FIELD
        self.enabled = settings.jira_enabled
        self._shadow_counter = 1000
        if self.enabled:
            token = base64.b64encode(
                f"{settings.JIRA_EMAIL}:{settings.JIRA_API_TOKEN}".encode()
            ).decode()
            self._headers = {
                "Authorization": f"Basic {token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            }
        else:
            log.warning("Jira not configured — running in shadow mode.")

    # --------------------------------------------------------------- transport
    async def _request(self, method: str, path: str, **kwargs) -> Any:
        url = f"{self.base}/rest/api/3/{path.lstrip('/')}"
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                async with httpx.AsyncClient(timeout=30) as client:
                    resp = await client.request(method, url, headers=self._headers, **kwargs)
                if resp.status_code >= 400:
                    raise httpx.HTTPStatusError(
                        f"{resp.status_code}: {resp.text[:300]}",
                        request=resp.request,
                        response=resp,
                    )
                if resp.status_code == 204 or not resp.content:
                    return {}
                return resp.json()
            except Exception as exc:  # network / 5xx → backoff retry
                last_exc = exc
                wait = 2 ** attempt
                log.warning("Jira %s %s failed (%s); retry in %ss", method, path, exc, wait)
                await asyncio.sleep(wait)
        raise RuntimeError(f"Jira request failed after retries: {last_exc}")

    @staticmethod
    def _adf(text: str) -> dict:
        """Convert plain text to Atlassian Document Format."""
        paragraphs = []
        for line in (text or "").split("\n"):
            paragraphs.append(
                {
                    "type": "paragraph",
                    "content": ([{"type": "text", "text": line}] if line else []),
                }
            )
        return {"type": "doc", "version": 1, "content": paragraphs or [{"type": "paragraph", "content": []}]}

    def _shadow_key(self) -> str:
        self._shadow_counter += 1
        return f"{self.project_key}-{self._shadow_counter}"

    # --------------------------------------------------------------- issues
    async def create_issue(
        self,
        summary: str,
        description: str,
        issue_type: str = "Task",
        story_points: int | None = None,
        labels: list[str] | None = None,
        priority: str | None = None,
        parent_key: str | None = None,
    ) -> dict:
        if not self.enabled:
            key = self._shadow_key()
            return {
                "key": key,
                "url": f"{self.base or 'https://shadow.local'}/browse/{key}",
                "shadow": True,
            }

        fields: dict[str, Any] = {
            "project": {"key": self.project_key},
            "summary": summary[:255],
            "description": self._adf(description),
            "issuetype": {"name": issue_type},
        }
        if story_points is not None:
            fields[self.sp_field] = story_points
        if labels:
            fields["labels"] = [l.replace(" ", "-") for l in labels]
        if priority:
            fields["priority"] = {"name": priority}
        if parent_key:
            fields["parent"] = {"key": parent_key}

        data = await self._request("POST", "issue", json={"fields": fields})
        key = data.get("key")
        return {"key": key, "url": f"{self.base}/browse/{key}", "shadow": False}

    async def get_issue(self, key: str) -> dict:
        if not self.enabled:
            return {"key": key, "fields": {"summary": "(shadow)", "status": {"name": "To Do"}}}
        return await self._request("GET", f"issue/{key}")

    async def get_all_tickets(self, max_results: int = 100) -> list[dict]:
        """Return existing tickets (used for duplicate detection)."""
        if not self.enabled:
            return []
        jql = f"project = {self.project_key} ORDER BY created DESC"
        data = await self._request(
            "GET",
            "search",
            params={"jql": jql, "maxResults": max_results, "fields": "summary,description,status,issuetype"},
        )
        out = []
        for issue in data.get("issues", []):
            f = issue.get("fields", {})
            out.append(
                {
                    "key": issue.get("key"),
                    "summary": f.get("summary", ""),
                    "description": _adf_to_text(f.get("description")),
                    "status": (f.get("status") or {}).get("name", ""),
                    "type": (f.get("issuetype") or {}).get("name", ""),
                }
            )
        return out

    async def add_comment(self, key: str, comment: str) -> dict:
        if not self.enabled:
            return {"ok": True, "shadow": True}
        return await self._request("POST", f"issue/{key}/comment", json={"body": self._adf(comment)})

    async def transition_status(self, key: str, target_status: str) -> dict:
        if not self.enabled:
            return {"ok": True, "shadow": True, "status": target_status}
        transitions = await self._request("GET", f"issue/{key}/transitions")
        match = next(
            (
                t
                for t in transitions.get("transitions", [])
                if t["to"]["name"].lower() == target_status.lower()
            ),
            None,
        )
        if not match:
            log.warning("No transition to '%s' for %s", target_status, key)
            return {"ok": False, "reason": "transition_not_found"}
        await self._request(
            "POST", f"issue/{key}/transitions", json={"transition": {"id": match["id"]}}
        )
        return {"ok": True, "status": target_status}

    async def cancel_issue(self, key: str, reason: str) -> dict:
        await self.add_comment(key, f"Cancelled by ASDLC rollback: {reason}")
        return await self.transition_status(key, "Cancelled")

    async def health(self) -> dict:
        if not self.enabled:
            return {"connected": False, "mode": "shadow"}
        try:
            me = await self._request("GET", "myself")
            return {"connected": True, "user": me.get("displayName"), "mode": "live"}
        except Exception as exc:
            return {"connected": False, "error": str(exc), "mode": "error"}


def _adf_to_text(adf: Any) -> str:
    if not adf or not isinstance(adf, dict):
        return ""
    chunks: list[str] = []

    def walk(node: Any):
        if isinstance(node, dict):
            if node.get("type") == "text":
                chunks.append(node.get("text", ""))
            for child in node.get("content", []) or []:
                walk(child)
        elif isinstance(node, list):
            for n in node:
                walk(n)

    walk(adf)
    return " ".join(chunks).strip()


_jira_singleton: JiraService | None = None


def get_jira_service() -> JiraService:
    global _jira_singleton
    if _jira_singleton is None:
        _jira_singleton = JiraService()
    return _jira_singleton
