"""MODE 1 — project kickoff intake."""
from __future__ import annotations

import os
import tempfile

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from agents.orchestrator import get_orchestrator
from api.deps import run_in_background
from database import get_db
from services.knowledge_service import knowledge_service

router = APIRouter(prefix="/api/kickoff", tags=["kickoff"])


@router.post("")
async def start_kickoff(
    project_name: str = Form(...),
    text: str = Form(""),
    files: list[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
):
    proj = knowledge_service.get_or_create_project(db, project_name)
    sources: list[dict] = []
    if text.strip():
        sources.append({"name": "brief", "content": text})

    tmpdir = tempfile.mkdtemp(prefix="asdlc_kickoff_")
    for f in files or []:
        path = os.path.join(tmpdir, f.filename or "upload.txt")
        with open(path, "wb") as fh:
            fh.write(await f.read())
        sources.append({"name": f.filename or "upload", "path": path})

    if not sources:
        sources.append({"name": "empty", "content": f"Project: {project_name}"})

    orch = get_orchestrator()
    run_in_background(lambda bg: orch.run_kickoff(bg, proj.id, sources))
    return {"started": True, "project_id": proj.id, "project_name": project_name, "source_count": len(sources)}


@router.get("/status/{project_id}")
async def kickoff_status(project_id: str, db: Session = Depends(get_db)):
    kb = knowledge_service.get_kb(db, project_id)
    if not kb:
        return {"project_id": project_id, "ready": False}
    return {
        "project_id": project_id,
        "ready": bool(kb.prd_json),
        "has_context": bool(kb.context_json),
        "has_prd": bool(kb.prd_json),
        "has_architecture": bool(kb.arch_json),
    }
