"""Observability stats (LangFuse-backed, local-derived fallback)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from services.observability_service import observability_service

router = APIRouter(prefix="/api/observability", tags=["observability"])


@router.get("/stats")
async def stats(db: Session = Depends(get_db)):
    return observability_service.stats(db)


@router.get("/dashboard-url")
async def dashboard_url():
    return {"url": observability_service.dashboard_url()}
