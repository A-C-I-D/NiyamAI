"""Professional PDF compliance report generation (ReportLab)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .. import APP_NAME, APP_TAGLINE, config
from ..models import ComplianceReport, STATUS_LABELS

STATUS_COLORS = {
    "COMPLIANT": colors.HexColor("#1b7f4b"),
    "NON_COMPLIANT": colors.HexColor("#b42318"),
    "INCOMPLETE": colors.HexColor("#b54708"),
    "UNABLE_TO_DETERMINE": colors.HexColor("#475467"),
    "CONFLICT": colors.HexColor("#7a2e8e"),
}

STATUS_BG = {
    "COMPLIANT": colors.HexColor("#e7f6ee"),
    "NON_COMPLIANT": colors.HexColor("#fdecea"),
    "INCOMPLETE": colors.HexColor("#fef3e2"),
    "UNABLE_TO_DETERMINE": colors.HexColor("#eef0f3"),
    "CONFLICT": colors.HexColor("#f6eaf9"),
}

DISCLAIMER = (
    "This report is a preliminary, technology-assisted compliance assessment. It does not "
    "replace the official building-plan approval process, statutory interpretation by a "
    "competent authority, or the professional judgment of a licensed architect, engineer or "
    "legal adviser. Regulatory values must be verified against the official UDCPR, its "
    "amendments, corrigenda and the applicable local authority notifications. Where verified "
    "evidence is unavailable, the report explicitly declines to determine compliance."
)


def _safe(text: Any) -> str:
    value = "" if text is None else str(text)
    value = (value.replace("²", "2").replace("₹", "Rs ").replace("–", "-")
             .replace("—", "-").replace("’", "'").replace("“", '"').replace("”", '"'))
    return escape(value)


def _fmt(value: Any, unit: str = "") -> str:
    if value in (None, ""):
        return "Not provided"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return _safe(value)
    if unit == "ratio":
        return f"{number:.3f}"
    if unit == "%":
        return f"{number:.2f}%"
    if unit == "m":
        return f"{number:.2f} m"
    if unit == "sq.m":
        return f"{number:.2f} sq.m"
    if unit == "spaces":
        return f"{number:.0f}"
    if number.is_integer():
        return f"{int(number)}"
    return f"{number:g}"


class ReportBuilder:
    def __init__(self):
        base = getSampleStyleSheet()
        self.styles = {
            "title": ParagraphStyle("NTitle", parent=base["Title"], fontName="Helvetica-Bold",
                                    fontSize=22, leading=26, textColor=colors.HexColor("#123b5d"),
                                    spaceAfter=2),
            "subtitle": ParagraphStyle("NSub", parent=base["Normal"], fontSize=10.5,
                                       textColor=colors.HexColor("#475467"), spaceAfter=10),
            "h1": ParagraphStyle("NH1", parent=base["Heading1"], fontName="Helvetica-Bold",
                                 fontSize=13.5, leading=17, textColor=colors.HexColor("#123b5d"),
                                 spaceBefore=12, spaceAfter=6),
            "h2": ParagraphStyle("NH2", parent=base["Heading2"], fontName="Helvetica-Bold",
                                 fontSize=11, leading=14, textColor=colors.HexColor("#1f2937"),
                                 spaceBefore=8, spaceAfter=4),
            "body": ParagraphStyle("NBody", parent=base["BodyText"], fontSize=9.2, leading=12.6,
                                   alignment=TA_LEFT, textColor=colors.HexColor("#1f2937")),
            "small": ParagraphStyle("NSmall", parent=base["BodyText"], fontSize=8, leading=10.5,
                                    textColor=colors.HexColor("#475467")),
            "cell": ParagraphStyle("NCell", parent=base["BodyText"], fontSize=8.4, leading=10.8),
            "cell_bold": ParagraphStyle("NCellB", parent=base["BodyText"], fontName="Helvetica-Bold",
                                        fontSize=8.4, leading=10.8),
            "quote": ParagraphStyle("NQuote", parent=base["BodyText"], fontSize=8, leading=10.5,
                                    leftIndent=8, textColor=colors.HexColor("#344054"),
                                    borderPadding=3),
        }

    def _table(self, rows: list[list[Any]], widths: list[float] | None = None,
               header: bool = False, style_extra: list | None = None) -> Table:
        data = []
        for row in rows:
            data.append([
                cell if isinstance(cell, Paragraph) else Paragraph(_safe(cell), self.styles["cell"])
                for cell in row
            ])
        table = Table(data, colWidths=widths, repeatRows=1 if header else 0)
        commands = [
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d0d5dd")),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
        if header:
            commands += [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#123b5d")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ]
        if style_extra:
            commands += style_extra
        table.setStyle(TableStyle(commands))
        return table

    def build(self, report: ComplianceReport, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        project = report.project or {}
        ctx = report.context or {}
        story: list[Any] = []
        s = self.styles

        story.append(Paragraph(f"{_safe(APP_NAME)}", s["title"]))
        story.append(Paragraph(_safe(APP_TAGLINE) + " - Compliance Assessment Report", s["subtitle"]))
        story.append(Paragraph(
            f"Generated {datetime.now().strftime('%d %b %Y, %H:%M')} | "
            f"Engine v{_safe(report.engine_version)} | Run ID {report.run_id or 'n/a'}", s["small"]))
        story.append(Spacer(1, 8))

        demo = report.demo_data_used
        banner_color = "#b54708" if demo else "#123b5d"
        banner_bg = "#fef3e2" if demo else "#eaf2fa"
        banner_text = (
            "DEMONSTRATION / UNVERIFIED EVIDENCE: this report used regulatory data that has not "
            "been verified. It must not be used for statutory approval."
            if demo else
            "Evidence-based assessment. Verify the cited sources and the approved drawings before "
            "relying on this report."
        )
        banner = Table([[Paragraph(_safe(banner_text), ParagraphStyle(
            "Banner", parent=s["body"], textColor=colors.HexColor(banner_color),
            fontName="Helvetica-Bold"))]], colWidths=[170 * mm])
        banner.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(banner_bg)),
            ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor(banner_color)),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ]))
        story.append(banner)
        story.append(Spacer(1, 10))

        # Overall status
        status = report.overall_status
        color = STATUS_COLORS.get(status, colors.HexColor("#475467"))
        bg = STATUS_BG.get(status, colors.HexColor("#eef0f3"))
        status_box = Table([[
            Paragraph("OVERALL COMPLIANCE STATUS", ParagraphStyle(
                "SLabel", parent=s["small"], textColor=colors.white, fontName="Helvetica-Bold")),
            Paragraph(_safe(STATUS_LABELS.get(status, status)).upper(), ParagraphStyle(
                "SValue", parent=s["h2"], textColor=colors.white, fontName="Helvetica-Bold")),
        ]], colWidths=[70 * mm, 100 * mm])
        status_box.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), color),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        story.append(status_box)
        story.append(Spacer(1, 6))
        story.append(Paragraph(_safe(report.summary), s["body"]))

        counts = report.counts()
        story.append(Spacer(1, 6))
        count_cells = []
        for key in ("COMPLIANT", "NON_COMPLIANT", "INCOMPLETE", "UNABLE_TO_DETERMINE", "CONFLICT"):
            count_cells.append(Paragraph(
                f"<b>{counts.get(key, 0)}</b><br/>{_safe(STATUS_LABELS.get(key, key))}",
                ParagraphStyle("Count", parent=s["small"], alignment=1,
                               textColor=STATUS_COLORS.get(key, colors.black))))
        count_table = Table([count_cells], colWidths=[34 * mm] * 5)
        count_table.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#d0d5dd")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d0d5dd")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(count_table)

        # Project information
        story.append(Paragraph("1. Project and Building Information", s["h1"]))
        info_rows = [
            ["Project", project.get("name", "Not provided")],
            ["Description", project.get("description", "")],
            ["Building type", ctx.get("building_type", project.get("building_type", ""))],
            ["Location", ctx.get("location", "")],
            ["Local authority", ctx.get("local_authority", "")],
            ["Plot area", _fmt(ctx.get("plot_area"), "sq.m")],
            ["Plot dimensions", f"{_fmt(ctx.get('plot_length'), 'm')} x {_fmt(ctx.get('plot_width'), 'm')}"],
            ["Road width", _fmt(ctx.get("road_width"), "m")],
            ["Number of floors", _fmt(ctx.get("floors"))],
            ["Building height", _fmt(ctx.get("building_height"), "m")],
            ["Total built-up area", _fmt(ctx.get("builtup_area"), "sq.m")],
            ["Ground coverage area", _fmt(ctx.get("coverage_area"), "sq.m")],
            ["Parking provided", _fmt(ctx.get("parking_provided"))],
            ["Front setback", _fmt(ctx.get("front_setback"), "m")],
            ["Side setbacks (L / R)", f"{_fmt(ctx.get('side_setback_left'), 'm')} / {_fmt(ctx.get('side_setback_right'), 'm')}"],
            ["Rear setback", _fmt(ctx.get("rear_setback"), "m")],
        ]
        info_table = Table(
            [[Paragraph(_safe(label), s["cell_bold"]), Paragraph(_safe(value), s["cell"])]
             for label, value in info_rows],
            colWidths=[45 * mm, 125 * mm],
        )
        info_table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#e4e7ec")),
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f8fafc")),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(info_table)

        # Results summary table
        story.append(Paragraph("2. Parameter-wise Compliance Results", s["h1"]))
        rows: list[list[Any]] = [["Parameter", "Proposed", "Required", "Status"]]
        style_extra = []
        for index, result in enumerate(report.results, start=1):
            rows.append([
                Paragraph(_safe(result.title), s["cell"]),
                Paragraph(_safe(result.proposed_display), s["cell"]),
                Paragraph(_safe(result.required_display), s["cell"]),
                Paragraph(f"<b>{_safe(STATUS_LABELS.get(result.status, result.status))}</b>", s["cell"]),
            ])
            style_extra.append(("BACKGROUND", (3, index), (3, index),
                                STATUS_BG.get(result.status, colors.white)))
        story.append(self._table(rows, widths=[58 * mm, 38 * mm, 48 * mm, 26 * mm],
                                 header=True, style_extra=style_extra))

        # Detailed results
        story.append(Paragraph("3. Detailed Findings and Evidence", s["h1"]))
        for index, result in enumerate(report.results, start=1):
            color = STATUS_COLORS.get(result.status, colors.HexColor("#475467"))
            heading = Paragraph(
                f"{index}. {_safe(result.title)} - "
                f"<font color='{color.hexval()}'>{_safe(STATUS_LABELS.get(result.status, result.status))}</font>",
                s["h2"])
            detail_rows = [
                ["Proposed value", result.proposed_display or "Not provided"],
                ["Required / permissible value", result.required_display or "Not available"],
                ["Rule / comparison", f"{result.rule_id} - {result.comparison}"],
                ["Regulatory source", self._citation(result)],
            ]
            detail = Table(
                [[Paragraph(_safe(a), s["cell_bold"]), Paragraph(_safe(b), s["cell"])]
                 for a, b in detail_rows],
                colWidths=[40 * mm, 130 * mm],
            )
            detail.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#e4e7ec")),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f8fafc")),
            ]))
            block: list[Any] = [heading, detail, Spacer(1, 4),
                                Paragraph("<b>Explanation.</b> " + _safe(result.explanation), s["body"])]
            if result.corrective:
                block.append(Paragraph("<b>Possible corrective action.</b> " + _safe(result.corrective), s["body"]))
            if result.missing:
                block.append(Paragraph("<b>Missing information.</b> " + _safe(", ".join(result.missing)), s["body"]))
            if result.quote:
                block.append(Spacer(1, 2))
                block.append(Paragraph("<b>Supporting text:</b> " + _safe(result.quote), s["quote"]))
            evidence_chunks = [e for e in result.evidence if e.get("kind") == "chunk"][:2]
            for evidence in evidence_chunks:
                label = evidence.get("document_title") or "Source"
                clause = evidence.get("clause")
                page = evidence.get("page")
                meta = ", ".join(str(x) for x in (
                    f"Clause {clause}" if clause else None,
                    f"p. {page}" if page else None,
                ) if x)
                snippet = (evidence.get("text") or "")[:600]
                block.append(Paragraph(
                    f"<b>Retrieved context:</b> {_safe(label)}"
                    + (f" ({_safe(meta)})" if meta else "") + ": " + _safe(snippet), s["small"]))
            story.append(KeepTogether(block))
            story.append(Spacer(1, 6))

        # Missing info / conflicts
        if report.missing_information:
            story.append(Paragraph("4. Missing Information", s["h1"]))
            for item in report.missing_information:
                story.append(Paragraph("• " + _safe(item), s["body"]))
        if report.conflicts:
            story.append(Paragraph("5. Conflicting or Unresolved Regulatory Issues", s["h1"]))
            for item in report.conflicts:
                story.append(Paragraph("• " + _safe(item), s["body"]))
            story.append(Paragraph(
                "These conflicts were not silently resolved. A qualified professional must verify "
                "the applicable provision before a compliance decision is made.", s["small"]))

        # Sources
        story.append(Paragraph("6. Sources and Evidence Register", s["h1"]))
        sources: dict[tuple, dict] = {}
        for result in report.results:
            for evidence in result.evidence:
                if evidence.get("kind") not in ("parameter", "conflict"):
                    continue
                key = (evidence.get("document_id"), evidence.get("clause"), evidence.get("page"))
                if key not in sources:
                    sources[key] = evidence
        if sources:
            source_rows: list[list[Any]] = [["Document", "Clause", "Page", "Status", "Value"]]
            for evidence in sources.values():
                source_rows.append([
                    evidence.get("document_title", ""),
                    evidence.get("clause") or "-",
                    evidence.get("page") or "-",
                    evidence.get("document_status") or "-",
                    f"{evidence.get('value')} {evidence.get('unit') or ''}".strip(),
                ])
            story.append(self._table(source_rows, widths=[70 * mm, 24 * mm, 16 * mm, 26 * mm, 34 * mm],
                                     header=True))
        else:
            story.append(Paragraph("No source evidence was available for the reported rules.", s["body"]))

        # Disclaimer
        story.append(Paragraph("7. Disclaimer", s["h1"]))
        story.append(Paragraph(_safe(DISCLAIMER), s["body"]))
        if demo:
            story.append(Spacer(1, 4))
            story.append(Paragraph(
                "<b>Demonstration data notice:</b> the regulatory knowledge base used for this run "
                "contains unverified demonstration values. Ingest the official UDCPR documents and "
                "verify their extracted parameters before any real-world use.", s["body"]))

        doc = SimpleDocTemplate(
            str(path), pagesize=A4,
            leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
            title=f"{APP_NAME} Compliance Report - {project.get('name', '')}",
            author=APP_NAME,
            subject="UDCPR compliance assessment",
        )

        def footer(canvas, doc_obj):
            canvas.saveState()
            canvas.setFont("Helvetica", 7.5)
            canvas.setFillColor(colors.HexColor("#667085"))
            canvas.drawString(20 * mm, 10 * mm, f"{APP_NAME} - {APP_TAGLINE}")
            canvas.drawRightString(190 * mm, 10 * mm, f"Page {doc_obj.page}")
            canvas.restoreState()

        doc.build(story, onFirstPage=footer, onLaterPages=footer)
        return path

    def _citation(self, result) -> str:
        if not result.document_title:
            return "No verified regulatory source available"
        bits = [result.document_title]
        if result.clause:
            bits.append(f"Clause {result.clause}")
        if result.page:
            bits.append(f"p. {result.page}")
        if result.document_version:
            bits.append(result.document_version)
        return ", ".join(bits)


def build_report_pdf(report: ComplianceReport, path: str | Path | None = None) -> Path:
    if path is None:
        project_name = (report.project or {}).get("name", "project")
        safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in project_name)[:50]
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = config.reports_dir() / f"compliance_{safe}_{stamp}.pdf"
    return ReportBuilder().build(report, Path(path))
