"""Use-case: render the PDF report for an analysis the user owns."""

from __future__ import annotations

import re
import uuid

from sqlalchemy.orm import Session

from app.models import Analysis, User
from app.repositories import analyses as analyses_repo
from app.services import analysis_service, audit
from app.utils.report_pdf import build_pdf


def _filename(analysis: Analysis) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", analysis.job.title).strip("-")[:50] or "analysis"
    return f"CareerLens-Report-{slug}.pdf"


def render(db: Session, user: User, analysis_id: uuid.UUID) -> tuple[bytes, str]:
    """Return (pdf_bytes, filename). Ownership is enforced by analysis_service.get."""
    analysis = analysis_service.get(db, user, analysis_id)
    matches = analyses_repo.all_matches(db, analysis.id)
    matches.sort(key=lambda x: x.order_index)
    recs = analyses_repo.recommendations(db, analysis.id, None, None)
    pdf = build_pdf(analysis, matches, recs)
    audit.record(
        db,
        user.id,
        "report_download",
        resource_type="analysis",
        resource_id=analysis.id,
        label="Downloaded an analysis report",
    )
    return pdf, _filename(analysis)
