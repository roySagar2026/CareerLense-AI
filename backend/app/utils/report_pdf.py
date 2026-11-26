"""PDF rendering for analysis reports (ReportLab, pure Python, works on Vercel). No database access."""

from __future__ import annotations

from datetime import UTC
from io import BytesIO
from typing import TYPE_CHECKING
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.nlp.scorer import DISCLAIMER

if TYPE_CHECKING:
    from app.models import Analysis, KeywordMatch, Recommendation

BLUE = colors.HexColor("#3978F6")
INK = colors.HexColor("#172033")
MUTED = colors.HexColor("#64748B")
BORDER = colors.HexColor("#E2E8F0")
SOFT = colors.HexColor("#F4F6FA")
GOOD = colors.HexColor("#15803D")
WARN = colors.HexColor("#B45309")
BAD = colors.HexColor("#DC2626")

DIMENSION_ORDER = ["required_skills", "preferred_skills", "experience", "responsibilities", "education", "structure"]
CATEGORY_LABEL = {
    "exact": "Exact matches",
    "semantic": "Related skills (not verified)",
    "partial": "Partial matches",
    "missing_mandatory": "Missing - required",
    "missing_preferred": "Missing - preferred",
    "contextual": "Contextual",
}


def _t(value: object) -> str:
    """Escape for ReportLab paragraphs and drop characters the built-in Helvetica font can't render."""
    text = str(value if value is not None else "")
    text = text.replace("→", "->").replace("⇒", "=>").replace("‑", "-")
    text = text.encode("cp1252", errors="replace").decode("cp1252")
    return escape(text)


def _title_case(value: str | None) -> str:
    return (value or "").replace("_", " ").title()


def _score_color(score: float | None) -> colors.Color:
    if score is None:
        return MUTED
    return GOOD if score >= 70 else WARN if score >= 45 else BAD


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "t",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=22,
            textColor=INK,
            alignment=TA_LEFT,
            spaceAfter=2,
        ),
        "sub": ParagraphStyle("s", parent=base["Normal"], fontSize=10, textColor=MUTED, leading=14),
        "h2": ParagraphStyle(
            "h2",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=13,
            textColor=INK,
            spaceBefore=14,
            spaceAfter=6,
        ),
        "h3": ParagraphStyle(
            "h3",
            parent=base["Heading3"],
            fontName="Helvetica-Bold",
            fontSize=10.5,
            textColor=INK,
            spaceBefore=8,
            spaceAfter=3,
        ),
        "body": ParagraphStyle("b", parent=base["Normal"], fontSize=9, textColor=INK, leading=12.5),
        "small": ParagraphStyle("sm", parent=base["Normal"], fontSize=8, textColor=MUTED, leading=11),
        "cell": ParagraphStyle("c", parent=base["Normal"], fontSize=8.5, textColor=INK, leading=11),
        "cellb": ParagraphStyle(
            "cb", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8.5, textColor=INK, leading=11
        ),
        "head": ParagraphStyle(
            "hd", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8, textColor=MUTED, leading=10
        ),
        "note": ParagraphStyle(
            "n",
            parent=base["Normal"],
            fontSize=8.5,
            textColor=INK,
            leading=12,
            backColor=SOFT,
            borderPadding=(6, 6, 6, 6),
        ),
        "score": ParagraphStyle("sc", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=34, leading=38),
    }


def _table(rows: list[list], widths: list[float], header: bool = True) -> Table:
    table = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), SOFT))
    table.setStyle(TableStyle(style))
    return table


def _footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 10 * mm, "CareerLens AI - heuristic alignment report, not an employer ATS score")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


def build_pdf(analysis: Analysis, matches: list[KeywordMatch], recs: list[Recommendation]) -> bytes:
    s = _styles()
    width = A4[0] - 36 * mm
    story: list = []

    created = analysis.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=UTC)
    job = analysis.job
    resume = analysis.resume

    # ---- header
    story += [
        Paragraph("CareerLens AI", ParagraphStyle("brand", parent=s["sub"], textColor=BLUE, fontName="Helvetica-Bold")),
        Paragraph("Resume Analysis Report", s["title"]),
        Paragraph(
            f"{_t(job.title)}{' at ' + _t(job.company) if job.company else ''}<br/>"
            f"Resume: {_t(resume.name)} (version {resume.version}) &nbsp;|&nbsp; "
            f"Generated {created.strftime('%d %b %Y, %H:%M UTC')} &nbsp;|&nbsp; Engine v{_t(analysis.engine_version)}",
            s["sub"],
        ),
        Spacer(1, 6),
        HRFlowable(width="100%", color=BORDER, thickness=0.8),
        Spacer(1, 8),
        Paragraph(
            f"<b>Important:</b> {_t(DISCLAIMER)} Recommendations are suggestions; only add skills you genuinely have.",
            s["note"],
        ),
        Spacer(1, 10),
    ]

    # ---- score summary
    score_style = ParagraphStyle("scc", parent=s["score"], textColor=_score_color(analysis.overall_score))
    m = analysis.metrics or {}

    def metric(label: str, key: str) -> list:
        v = m.get(key)
        return [Paragraph(label, s["small"]), Paragraph("n/a" if v is None else str(round(v)), s["cellb"])]

    summary = Table(
        [
            [
                [
                    Paragraph(str(round(analysis.overall_score)), score_style),
                    Paragraph("Overall alignment (out of 100)", s["small"]),
                ],
                [
                    Table(
                        [
                            [
                                *metric("Skills alignment", "skills_alignment"),
                                *metric("Keyword coverage", "keyword_coverage"),
                            ],
                            [
                                *metric("Experience alignment", "experience_alignment"),
                                *metric("Education alignment", "education_alignment"),
                            ],
                            [*metric("Structural quality", "structural_quality"), "", ""],
                        ],
                        colWidths=[34 * mm, 14 * mm, 34 * mm, 14 * mm],
                    )
                ],
            ]
        ],
        colWidths=[width * 0.34, width * 0.66],
    )
    summary.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
                ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story += [summary]

    # ---- score breakdown
    story.append(Paragraph("Score breakdown", s["h2"]))
    rows: list[list] = [[Paragraph(h, s["head"]) for h in ("Dimension", "Score", "Weight", "Adds", "Why")]]
    for key in DIMENSION_ORDER:
        d = (analysis.dimension_scores or {}).get(key)
        if not d:
            continue
        sc = d.get("score")
        ew = d.get("effective_weight")
        rows.append(
            [
                Paragraph(_t(d.get("label", key)), s["cellb"]),
                Paragraph("n/a" if sc is None else str(round(sc)), s["cell"]),
                Paragraph("-" if ew is None else f"{round(ew)}%", s["cell"]),
                Paragraph(f"+{d.get('contribution', 0):.1f}", s["cell"]),
                Paragraph(_t(d.get("explanation", "")), s["cell"]),
            ]
        )
    story.append(_table(rows, [34 * mm, 14 * mm, 16 * mm, 14 * mm, width - 78 * mm]))
    formula = (analysis.scoring_config or {}).get("formula")
    if formula:
        story += [Spacer(1, 4), Paragraph(_t(formula), s["small"])]

    # ---- keyword summary
    story.append(Paragraph("Keyword summary", s["h2"]))
    counts = analysis.keyword_counts or {}
    rows = [[Paragraph(h, s["head"]) for h in ("Category", "Count")]]
    for key, label in CATEGORY_LABEL.items():
        rows.append([Paragraph(label, s["cell"]), Paragraph(str(counts.get(key, 0)), s["cell"])])
    story.append(_table(rows, [width * 0.7, width * 0.3]))

    # ---- skills comparison
    skills = analysis.skills_comparison or []
    if skills:
        story.append(Paragraph("Skills comparison", s["h2"]))
        status_label = {"matched": "Matched", "partial": "Partial", "missing": "Missing"}
        status_color = {"matched": GOOD, "partial": WARN, "missing": BAD}
        rows = [[Paragraph(h, s["head"]) for h in ("Skill", "Importance", "Status", "Evidence / note")]]
        for item in skills:
            st = item.get("status", "missing")
            rows.append(
                [
                    Paragraph(_t(item.get("keyword")), s["cellb"]),
                    Paragraph(_t(_title_case(item.get("importance"))), s["cell"]),
                    Paragraph(
                        f'<font color="{status_color.get(st, MUTED).hexval()}"><b>{status_label.get(st, st)}</b></font>'.replace(
                            "0x", "#"
                        ),
                        s["cell"],
                    ),
                    Paragraph(_t(item.get("note", "")), s["cell"]),
                ]
            )
        story.append(_table(rows, [32 * mm, 22 * mm, 20 * mm, width - 74 * mm]))

    # ---- missing keywords and placement
    missing = [
        x for x in matches if x.result_category in ("missing_mandatory", "missing_preferred") and x.kind == "skill"
    ]
    if missing:
        story.append(Paragraph("Missing keywords and where they could fit", s["h2"]))
        story.append(
            Paragraph(
                "Only add a keyword if you genuinely have that experience. If you don't, leave it out.", s["small"]
            )
        )
        story.append(Spacer(1, 4))
        rows = [[Paragraph(h, s["head"]) for h in ("Keyword", "Importance", "Suggested section", "Reason")]]
        for x in missing:
            rows.append(
                [
                    Paragraph(_t(x.normalized_keyword), s["cellb"]),
                    Paragraph(_t(_title_case(x.importance)), s["cell"]),
                    Paragraph(_t(_title_case(x.suggested_section) or "Skills"), s["cell"]),
                    Paragraph(_t(x.explanation), s["cell"]),
                ]
            )
        story.append(_table(rows, [32 * mm, 22 * mm, 30 * mm, width - 84 * mm]))

    related = [x for x in matches if x.result_category == "semantic"]
    if related:
        story.append(Paragraph("Related skills (not verified)", s["h3"]))
        story.append(
            Paragraph(
                "A related skill was found on the resume. This does not prove experience with the exact skill the job asks for.",
                s["small"],
            )
        )
        story.append(Spacer(1, 3))
        for x in related:
            story.append(Paragraph(f"- <b>{_t(x.normalized_keyword)}</b>: {_t(x.explanation)}", s["body"]))

    # ---- section analysis
    sections = analysis.section_analysis or []
    if sections:
        story.append(Paragraph("Resume section analysis", s["h2"]))
        for sec in sections:
            block: list = [
                Paragraph(
                    f"{_t(_title_case(sec.get('section_type')))} &nbsp;<font color='#64748B' size='8'>"
                    f"({_t(sec.get('priority', ''))} priority{'' if sec.get('present', True) else ', not found'})</font>",
                    s["h3"],
                )
            ]
            for label, key in (
                ("Strengths", "strengths"),
                ("Missing", "missing"),
                ("Recommendations", "recommendations"),
            ):
                values = sec.get(key) or []
                if values:
                    block.append(Paragraph(f"<b>{label}:</b> " + "; ".join(_t(v) for v in values), s["body"]))
            kws = sec.get("relevant_keywords") or []
            if kws:
                block.append(Paragraph("<b>Relevant keywords:</b> " + ", ".join(_t(k) for k in kws), s["body"]))
            story.append(KeepTogether(block))

    # ---- recommendations
    if recs:
        story.append(Paragraph("Recommendations (suggestions, not facts)", s["h2"]))
        for i, r in enumerate(recs, 1):
            block = [
                Paragraph(
                    f"{i}. {_t(r.title)} &nbsp;<font color='#64748B' size='8'>[{_t(r.priority)} priority | {_t(_title_case(r.section_type))}]</font>",
                    s["cellb"],
                ),
                Paragraph(_t(r.detail), s["body"]),
            ]
            if r.caveat:
                block.append(Paragraph(f"<i>Note: {_t(r.caveat)}</i>", s["small"]))
            if r.example_template:
                block.append(
                    Paragraph(
                        f"Template (replace the [bracketed] parts with your real details): {_t(r.example_template)}",
                        s["small"],
                    )
                )
            block.append(Spacer(1, 5))
            story.append(KeepTogether(block))

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title=f"CareerLens report - {job.title}",
        author="CareerLens AI",
    )
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()
