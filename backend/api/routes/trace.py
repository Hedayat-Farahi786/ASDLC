"""Traceability chain + PDF audit export."""
from __future__ import annotations

import io
import json

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from database import get_db
from services.trace_service import trace_service

router = APIRouter(prefix="/api/trace", tags=["trace"])


@router.get("/{ticket_key}")
async def get_trace(ticket_key: str, db: Session = Depends(get_db)):
    return trace_service.build_chain(db, ticket_key)


@router.get("/{ticket_key}/pdf")
async def export_pdf(ticket_key: str, db: Session = Depends(get_db)):
    chain = trace_service.build_chain(db, ticket_key)
    pdf_bytes = _render_pdf(ticket_key, chain)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="trace_{ticket_key}.pdf"'},
    )


def _render_pdf(ticket_key: str, chain: dict) -> bytes:
    """Render a trace report. Uses reportlab when available; otherwise emits a
    minimal valid single-page PDF containing the JSON so the endpoint never fails."""
    try:
        from reportlab.lib.pagesizes import letter  # type: ignore
        from reportlab.pdfgen import canvas  # type: ignore

        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=letter)
        width, height = letter
        y = height - 50
        c.setFont("Helvetica-Bold", 16)
        c.drawString(50, y, f"ASDLC Audit Report — {ticket_key}")
        y -= 30
        c.setFont("Helvetica", 10)
        for line in _flatten(chain):
            if y < 50:
                c.showPage()
                y = height - 50
                c.setFont("Helvetica", 10)
            c.drawString(50, y, line[:110])
            y -= 14
        c.showPage()
        c.save()
        return buf.getvalue()
    except Exception:
        return _minimal_pdf(f"ASDLC Trace {ticket_key}\n\n" + json.dumps(chain, indent=2, default=str)[:3000])


def _flatten(chain: dict) -> list[str]:
    lines = [
        f"Ticket: {chain.get('ticket_key')}  Type: {chain.get('type')}  Risk: {chain.get('risk_level')}",
        f"Status: {chain.get('status')}  Points: {chain.get('story_points')}",
        f"Title: {chain.get('title')}",
        "",
        "TIMELINE:",
    ]
    for n in chain.get("timeline", []):
        lines.append(f"  - {n.get('node')} [{n.get('phase')}] run#{n.get('run_number')} {n.get('status')} ({n.get('duration_ms')}ms)")
        if n.get("output_summary"):
            lines.append(f"      out: {n['output_summary']}")
    lines.append("")
    lines.append("VALIDATION:")
    for v in chain.get("validation", []):
        lines.append(f"  - action={v.get('recommended_action')} conf={v.get('confidence')} flags={len(v.get('flags', []))}")
    lines.append("")
    lines.append("GATES:")
    for g in chain.get("gates", []):
        lines.append(f"  - {g.get('gate_type')} {g.get('status')} by {g.get('reviewer_id')}")
    lines.append("")
    lines.append("AUDIT EVENTS:")
    for a in chain.get("audit", []):
        lines.append(f"  - {a.get('at')} {a.get('event_type')} ({a.get('actor')})")
    return lines


def _minimal_pdf(text: str) -> bytes:
    """Construct a minimal valid PDF without external deps."""
    safe = text.replace("\\", "").replace("(", "[").replace(")", "]")
    lines = safe.split("\n")[:50]
    content = "BT /F1 9 Tf 40 740 Td 12 TL\n" + "\n".join(f"({l[:100]}) Tj T*" for l in lines) + "\nET"
    objs = []
    objs.append("<< /Type /Catalog /Pages 2 0 R >>")
    objs.append("<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objs.append("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>")
    objs.append(f"<< /Length {len(content)} >>\nstream\n{content}\nendstream")
    objs.append("<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>")
    out = "%PDF-1.4\n"
    offsets = []
    for i, o in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n"
    xref_pos = len(out)
    out += f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n"
    out += f"trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF"
    return out.encode("latin-1", errors="replace")
