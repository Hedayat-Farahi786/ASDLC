"""GitHub integration via PyGithub.

Branch management, PR creation, commit inspection, file-tree fetching, diff
retrieval and CI status polling. Degrades to shadow mode when no token/repo is
configured so the pipeline stays demonstrable.
"""
from __future__ import annotations

from typing import Any

from config import settings
from utils.logger import get_logger

log = get_logger("github_service")


class GitHubService:
    def __init__(self):
        self.enabled = settings.github_enabled
        self._repo = None
        self._gh = None
        if self.enabled:
            try:
                from github import Github  # type: ignore

                self._gh = Github(settings.GITHUB_TOKEN)
                self._repo = self._gh.get_repo(
                    f"{settings.GITHUB_REPO_OWNER}/{settings.GITHUB_REPO_NAME}"
                )
                log.info("GitHub connected → %s", self._repo.full_name)
            except Exception as exc:  # pragma: no cover
                log.warning("GitHub init failed (%s) — shadow mode.", exc)
                self.enabled = False
        else:
            log.warning("GitHub not configured — running in shadow mode.")

    # --------------------------------------------------------------- branches
    def create_branch(self, branch_name: str, base: str = "main") -> dict:
        if not self.enabled:
            return {"branch": branch_name, "shadow": True, "created": True}
        try:
            try:
                base_ref = self._repo.get_branch(base)
            except Exception:
                base_ref = self._repo.get_branch(self._repo.default_branch)
            try:
                self._repo.get_git_ref(f"heads/{branch_name}")
                return {"branch": branch_name, "created": False, "exists": True}
            except Exception:
                pass
            self._repo.create_git_ref(
                ref=f"refs/heads/{branch_name}", sha=base_ref.commit.sha
            )
            return {"branch": branch_name, "created": True}
        except Exception as exc:
            log.error("create_branch failed: %s", exc)
            return {"branch": branch_name, "error": str(exc), "created": False}

    def delete_branch(self, branch_name: str) -> dict:
        if not self.enabled:
            return {"branch": branch_name, "deleted": True, "shadow": True}
        try:
            ref = self._repo.get_git_ref(f"heads/{branch_name}")
            ref.delete()
            return {"branch": branch_name, "deleted": True}
        except Exception as exc:
            return {"branch": branch_name, "deleted": False, "error": str(exc)}

    # --------------------------------------------------------------- file tree
    def get_file_tree(self, ref: str | None = None, max_files: int = 500) -> list[str]:
        if not self.enabled:
            return [
                "src/app.py",
                "src/services/auth.py",
                "src/services/payments.py",
                "src/models/user.py",
                "tests/test_auth.py",
            ]
        try:
            ref = ref or self._repo.default_branch
            tree = self._repo.get_git_tree(ref, recursive=True)
            return [t.path for t in tree.tree if t.type == "blob"][:max_files]
        except Exception as exc:
            log.error("get_file_tree failed: %s", exc)
            return []

    # --------------------------------------------------------------- diffs / PRs
    def get_diff(self, branch: str, base: str = "main") -> str:
        if not self.enabled:
            return "diff --git a/stub b/stub\n(no live GitHub diff in shadow mode)"
        try:
            comparison = self._repo.compare(base, branch)
            parts = []
            for f in comparison.files:
                parts.append(
                    f"--- {f.filename} (+{f.additions}/-{f.deletions})\n{f.patch or ''}"
                )
            return "\n\n".join(parts) or "(no changes)"
        except Exception as exc:
            log.error("get_diff failed: %s", exc)
            return f"(diff unavailable: {exc})"

    def get_commit_files(self, sha: str) -> list[str]:
        if not self.enabled:
            return ["src/app.py"]
        try:
            commit = self._repo.get_commit(sha)
            return [f.filename for f in commit.files]
        except Exception as exc:
            log.error("get_commit_files failed: %s", exc)
            return []

    def get_open_prs(self) -> list[dict]:
        if not self.enabled:
            return []
        try:
            return [
                {
                    "number": pr.number,
                    "title": pr.title,
                    "head": pr.head.ref,
                    "files": [f.filename for f in pr.get_files()],
                    "url": pr.html_url,
                }
                for pr in self._repo.get_pulls(state="open")
            ]
        except Exception as exc:
            log.error("get_open_prs failed: %s", exc)
            return []

    def get_file_diffs(self) -> dict[str, list[str]]:
        """Map of open-PR head branch → changed files (for conflict analysis)."""
        out: dict[str, list[str]] = {}
        for pr in self.get_open_prs():
            out[pr["head"]] = pr["files"]
        return out

    def create_pull_request(
        self,
        title: str,
        body: str,
        head: str,
        base: str = "main",
        labels: list[str] | None = None,
    ) -> dict:
        if not self.enabled:
            num = abs(hash(head)) % 9000 + 1000
            return {
                "number": num,
                "url": f"https://github.com/shadow/repo/pull/{num}",
                "shadow": True,
            }
        try:
            pr = self._repo.create_pull(title=title, body=body, head=head, base=base)
            if labels:
                try:
                    pr.add_to_labels(*labels)
                except Exception as exc:
                    log.warning("add labels failed: %s", exc)
            return {"number": pr.number, "url": pr.html_url}
        except Exception as exc:
            log.error("create_pull_request failed: %s", exc)
            return {"error": str(exc)}

    def close_pull_request(self, number: int) -> dict:
        if not self.enabled:
            return {"number": number, "closed": True, "shadow": True}
        try:
            pr = self._repo.get_pull(number)
            pr.edit(state="closed")
            return {"number": number, "closed": True}
        except Exception as exc:
            return {"number": number, "closed": False, "error": str(exc)}

    def get_ci_status(self, ref: str) -> dict:
        if not self.enabled:
            return {"state": "unknown", "shadow": True}
        try:
            commit = self._repo.get_commit(ref)
            status = commit.get_combined_status()
            return {
                "state": status.state,
                "checks": [{"context": s.context, "state": s.state} for s in status.statuses],
            }
        except Exception as exc:
            return {"state": "error", "error": str(exc)}

    def health(self) -> dict:
        if not self.enabled:
            return {"connected": False, "mode": "shadow"}
        try:
            return {"connected": True, "repo": self._repo.full_name, "mode": "live"}
        except Exception as exc:
            return {"connected": False, "error": str(exc)}


_gh_singleton: GitHubService | None = None


def get_github_service() -> GitHubService:
    global _gh_singleton
    if _gh_singleton is None:
        _gh_singleton = GitHubService()
    return _gh_singleton
