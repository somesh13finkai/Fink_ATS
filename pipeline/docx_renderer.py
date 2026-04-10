"""
pipeline/docx_renderer.py — Branded DOCX export following PRD Appendix C.

render_module(module, job_title, candidate_name) → bytes
"""

import io
import logging
from typing import Optional
from docx import Document
from docx.shared import Pt, RGBColor, Inches, Cm, Twips
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

logger = logging.getLogger(__name__)

# ── Brand constants ────────────────────────────────────────────────────────────
BRAND_PRIMARY = RGBColor(0x1F, 0x38, 0x64)   # #1F3864 dark navy
BRAND_ACCENT = RGBColor(0x2E, 0x75, 0xB6)    # #2E75B6 blue
ALT_ROW_FILL = "F2F2F2"
FOOTER_TEXT_COLOR = RGBColor(0x88, 0x88, 0x88)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
FONT_NAME = "Arial"
FONT_SIZE = Pt(10)


# ── XML helpers ────────────────────────────────────────────────────────────────

def _set_cell_bg(cell, hex_color: str):
    """Set table cell background fill color."""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color.upper())
    tcPr.append(shd)


def _set_cell_margins(cell, top=80, bottom=80, left=120, right=120):
    """Set all cell margins in twips (DXA)."""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        tcMar.append(el)
    tcPr.append(tcMar)


def _set_col_width_dxa(cell, width_dxa: int):
    """Set exact column width in DXA units (always use DXA, never percentage)."""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcW = OxmlElement("w:tcW")
    tcW.set(qn("w:w"), str(width_dxa))
    tcW.set(qn("w:type"), "dxa")
    tcPr.append(tcW)


def _para_style(para, bold=False, color: Optional[RGBColor] = None,
                size: Pt = FONT_SIZE, align=None):
    """Apply font styling to all runs in a paragraph."""
    if align:
        para.alignment = align
    for run in para.runs:
        run.font.name = FONT_NAME
        run.font.size = size
        run.font.bold = bold
        if color:
            run.font.color.rgb = color


def _heading_para(doc: Document, text: str, color: RGBColor = BRAND_ACCENT, size: Pt = Pt(11)):
    """Add a styled heading paragraph with a bottom border."""
    para = doc.add_paragraph()
    run = para.add_run(text)
    run.font.name = FONT_NAME
    run.font.size = size
    run.font.bold = True
    run.font.color.rgb = color

    # Bottom border
    pPr = para._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "2E75B6")
    pBdr.append(bottom)
    pPr.append(pBdr)
    return para


def _body_para(doc: Document, text: str, bold=False):
    """Add a plain Arial 10pt paragraph."""
    para = doc.add_paragraph()
    run = para.add_run(text)
    run.font.name = FONT_NAME
    run.font.size = FONT_SIZE
    run.font.bold = bold
    return para


# ── Public API ─────────────────────────────────────────────────────────────────

def render_module(module: dict, job_title: str, candidate_name: str) -> bytes:
    """
    Build a complete branded A4 DOCX assessment report.

    Args:
        module:         Validated Candidate Assessment Module dict.
        job_title:      Job title string for the header.
        candidate_name: Candidate display name.

    Returns:
        Raw bytes of the .docx file (in-memory BytesIO).
    """
    doc = Document()

    # ── Page setup: A4, 1-inch margins ────────────────────────────────────────
    section = doc.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    for attr in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(section, attr, Inches(1))

    # (1) ── HEADER ──────────────────────────────────────────────────────────────
    header_para = doc.add_paragraph()
    run = header_para.add_run("finkraft.ai  |  Candidate Assessment Report")
    run.font.name = FONT_NAME
    run.font.size = Pt(12)
    run.font.bold = True
    run.font.color.rgb = BRAND_PRIMARY
    header_para.alignment = WD_ALIGN_PARAGRAPH.CENTER

    subtitle = doc.add_paragraph()
    sr = subtitle.add_run(f"Role: {job_title}")
    sr.font.name = FONT_NAME
    sr.font.size = FONT_SIZE
    sr.font.color.rgb = BRAND_ACCENT
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_paragraph()  # spacer

    # (2) ── CANDIDATE NAME BOX ───────────────────────────────────────────────────
    name_table = doc.add_table(rows=1, cols=1)
    name_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    name_cell = name_table.rows[0].cells[0]
    _set_cell_bg(name_cell, "1F3864")
    _set_cell_margins(name_cell, top=120, bottom=120, left=200, right=200)
    np_ = name_cell.paragraphs[0]
    nr = np_.add_run(candidate_name.upper())
    nr.font.name = FONT_NAME
    nr.font.size = Pt(14)
    nr.font.bold = True
    nr.font.color.rgb = WHITE
    np_.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_paragraph()

    # (3) ── CONFIDENTIAL LINE ────────────────────────────────────────────────────
    conf = doc.add_paragraph()
    cr = conf.add_run("CONFIDENTIAL — FOR INTERNAL USE ONLY")
    cr.font.name = FONT_NAME
    cr.font.size = Pt(8)
    cr.font.color.rgb = FOOTER_TEXT_COLOR
    conf.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_paragraph()

    # (4) ── PROFILE TIER BADGE ───────────────────────────────────────────────────
    _heading_para(doc, "PROFILE ASSESSMENT")
    tier_para = _body_para(doc, f"Tier: {module.get('profile_tier', 'N/A')}", bold=True)
    _body_para(doc, module.get("tier_rationale", ""))

    # (5) ── SNAPSHOT ─────────────────────────────────────────────────────────────
    _heading_para(doc, "EXECUTIVE SNAPSHOT")
    _body_para(doc, module.get("snapshot", ""))

    # (6) ── WEIGHTED SCORECARD TABLE ─────────────────────────────────────────────
    _heading_para(doc, "WEIGHTED FIT SCORECARD")
    scorecard = module.get("scorecard", [])

    if scorecard:
        sc_table = doc.add_table(rows=1 + len(scorecard), cols=5)
        sc_table.style = "Table Grid"

        headers = ["Dimension", "Weight (%)", "Raw Score (0-10)", "Weighted Score", "Signal"]
        header_widths = [3500, 1500, 2000, 2000, 2000]

        # Header row
        hdr_row = sc_table.rows[0]
        for idx, (hdr, w) in enumerate(zip(headers, header_widths)):
            cell = hdr_row.cells[idx]
            _set_cell_bg(cell, "1F3864")
            _set_col_width_dxa(cell, w)
            _set_cell_margins(cell)
            p = cell.paragraphs[0]
            r = p.add_run(hdr)
            r.font.name = FONT_NAME
            r.font.size = FONT_SIZE
            r.font.bold = True
            r.font.color.rgb = WHITE
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER

        # Data rows
        for i, item in enumerate(scorecard):
            row = sc_table.rows[i + 1]
            fill = ALT_ROW_FILL if i % 2 == 0 else "FFFFFF"
            values = [
                item.get("dimension", ""),
                f"{item.get('weight', 0)}%",
                str(item.get("raw_score", 0)),
                str(item.get("weighted_score", 0)),
                item.get("signal", ""),
            ]
            for idx, (val, w) in enumerate(zip(values, header_widths)):
                cell = row.cells[idx]
                _set_cell_bg(cell, fill)
                _set_col_width_dxa(cell, w)
                _set_cell_margins(cell)
                p = cell.paragraphs[0]
                r = p.add_run(val)
                r.font.name = FONT_NAME
                r.font.size = FONT_SIZE
                if idx == 0:
                    r.font.bold = True

        # Overall fit score row
        total_row = sc_table.add_row()
        _set_cell_bg(total_row.cells[0], "2E75B6")
        tr_p = total_row.cells[0].paragraphs[0]
        trr = tr_p.add_run(f"OVERALL FIT SCORE: {module.get('overall_fit_score', 0):.2f} / 10.0")
        trr.font.name = FONT_NAME
        trr.font.size = FONT_SIZE
        trr.font.bold = True
        trr.font.color.rgb = WHITE
        total_row.cells[0].merge(total_row.cells[4])
        _set_cell_margins(total_row.cells[0])

    # (7) ── COMPETENCY MATCH ANALYSIS ────────────────────────────────────────────
    _heading_para(doc, "COMPETENCY MATCH ANALYSIS")
    for comp in module.get("competency_analysis", []):
        _body_para(doc, f"{comp.get('dimension', '')} — {comp.get('match_label', '')}", bold=True)
        _body_para(doc, comp.get("narrative", ""))

    # (8) ── INTERVIEW GUIDE ───────────────────────────────────────────────────────
    _heading_para(doc, "INTERVIEW GUIDE")
    guide = module.get("interview_guide", {})
    round_labels = {
        "screening": "Round 1: Screening (15–20 min)",
        "hm_round": "Round 2: Hiring Manager (35–45 min)",
        "founder_round": "Round 3: Founder / Exec (45–60 min)",
    }

    for round_key, round_label in round_labels.items():
        questions = guide.get(round_key, [])
        if not questions:
            continue

        _body_para(doc, round_label, bold=True)
        tbl = doc.add_table(rows=1 + len(questions), cols=3)
        tbl.style = "Table Grid"

        # Header
        for idx, hdr in enumerate(["#", "Question", "What to Look For"]):
            cell = tbl.rows[0].cells[idx]
            _set_cell_bg(cell, "2E75B6")
            _set_cell_margins(cell)
            p = cell.paragraphs[0]
            r = p.add_run(hdr)
            r.font.name = FONT_NAME
            r.font.size = FONT_SIZE
            r.font.bold = True
            r.font.color.rgb = WHITE

        for q_idx, q in enumerate(questions):
            row = tbl.rows[q_idx + 1]
            fill = ALT_ROW_FILL if q_idx % 2 == 0 else "FFFFFF"
            vals = [str(q_idx + 1), q.get("question", ""), q.get("what_to_look_for", "")]
            for cidx, val in enumerate(vals):
                cell = row.cells[cidx]
                _set_cell_bg(cell, fill)
                _set_cell_margins(cell)
                p = cell.paragraphs[0]
                r = p.add_run(val)
                r.font.name = FONT_NAME
                r.font.size = FONT_SIZE

        doc.add_paragraph()

    # (9) ── DECISION FRAMEWORK ───────────────────────────────────────────────────
    _heading_para(doc, "DECISION FRAMEWORK")
    df = module.get("decision_framework", {})
    rec = module.get("recommendation", "")

    rec_para = _body_para(doc, f"Recommendation: {rec}", bold=True)
    if "Strong Hire" in rec:
        rec_para.runs[0].font.color.rgb = RGBColor(0x00, 0x70, 0x00)
    elif "Conditional" in rec:
        rec_para.runs[0].font.color.rgb = RGBColor(0xCC, 0x88, 0x00)
    elif "Do Not" in rec:
        rec_para.runs[0].font.color.rgb = RGBColor(0xCC, 0x00, 0x00)

    if isinstance(df, dict):
        strengths = df.get("key_strengths", [])
        gaps = df.get("key_gaps", [])
        conditions = df.get("conditions")

        if strengths:
            _body_para(doc, "Key Strengths: " + " | ".join(strengths))
        if gaps:
            _body_para(doc, "Key Gaps: " + " | ".join(gaps))
        if conditions:
            _body_para(doc, f"Conditions: {conditions}")
    else:
        _body_para(doc, str(df))

    # (10) ── FOOTER ──────────────────────────────────────────────────────────────
    doc.add_paragraph()
    # Horizontal rule
    foot_rule = doc.add_paragraph()
    pPr = foot_rule._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    top = OxmlElement("w:top")
    top.set(qn("w:val"), "single")
    top.set(qn("w:sz"), "6")
    top.set(qn("w:space"), "1")
    top.set(qn("w:color"), "2E75B6")
    pBdr.append(top)
    pPr.append(pBdr)

    footer_text = doc.add_paragraph()
    fr = footer_text.add_run("Generated by finkraft.ai ATS Pipeline  |  Confidential")
    fr.font.name = FONT_NAME
    fr.font.size = Pt(8)
    fr.font.color.rgb = FOOTER_TEXT_COLOR
    footer_text.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # ── Serialize ─────────────────────────────────────────────────────────────
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.read()
