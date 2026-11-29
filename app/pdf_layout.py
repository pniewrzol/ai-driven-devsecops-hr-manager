"""Wspólny, oszczędny układ dokumentów PDF systemu demonstracyjnego HR.

Wykorzystywany zarówno w potwierdzeniach systemowych, jak i w fikcyjnych
oświadczeniach pracownika. Nie udaje oficjalnych formularzy medycznych.
"""
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
)

INK = colors.HexColor("#25313c")
MUTED = colors.HexColor("#67727b")
HAIRLINE = colors.HexColor("#d6dde2")
A4_WIDTH = A4[0]
SIDE_MARGIN = 56
CONTENT_WIDTH = A4_WIDTH - 2 * SIDE_MARGIN


def register_font():
    if "HrUnicode" in pdfmetrics.getRegisteredFontNames():
        return
    candidates = [
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
        Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
        Path("/usr/share/fonts/liberation/LiberationSans-Regular.ttf"),
        Path("/usr/share/fonts/TTF/LiberationSans-Regular.ttf"),
    ]
    font_path = next((p for p in candidates if p.is_file()), None)
    if font_path is None:
        font_dir = Path("/usr/share/fonts")
        font_path = next(font_dir.rglob("LiberationSans-Regular.ttf"), None) if font_dir.exists() else None
    if font_path is None:
        raise RuntimeError("Missing Liberation Sans TTF font in runtime image")
    pdfmetrics.registerFont(TTFont("HrUnicode", str(font_path)))


def styles():
    register_font()
    body = ParagraphStyle(
        "hr-pdf-body", fontName="HrUnicode", fontSize=10,
        leading=16, textColor=INK,
    )
    return {
        "body": body,
        "minor": ParagraphStyle(
            "hr-pdf-minor", parent=body, fontSize=8, leading=12,
            textColor=MUTED,
        ),
        "title": ParagraphStyle(
            "hr-pdf-title", parent=body, fontSize=16, leading=22,
            spaceAfter=12,
        ),
        "section": ParagraphStyle(
            "hr-pdf-section", parent=body, fontSize=10, leading=15,
            spaceBefore=19, spaceAfter=11,
        ),
        "label": ParagraphStyle(
            "hr-pdf-label", parent=body, fontSize=9, leading=14,
            textColor=MUTED,
        ),
    }


def fields(rows, s):
    """Przejrzysta tabela bez kolorowych bloków; wartości są escapowane."""
    data = [
        [Paragraph(escape(str(label)), s["label"]),
         Paragraph(escape(str(value)), s["body"])]
        for label, value in rows
    ]
    table = Table(data, colWidths=[177, CONTENT_WIDTH - 177], hAlign="LEFT")
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, HAIRLINE),
        ("TOPPADDING", (0, 0), (-1, -1), 11),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 11),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    return table


def signature_row(labels, s):
    """Oddzielne pola podpisów, bez sztucznych kropek i zlanego tekstu."""
    rule = Table([["", ""]], colWidths=[CONTENT_WIDTH / 2 - 22] * 2)
    rule.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, -1), 0.65, MUTED),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    if len(labels) == 1:
        labels = (labels[0], "")
    name_row = Table(
        [[Paragraph(escape(value), s["minor"]) for value in labels]],
        colWidths=[CONTENT_WIDTH / 2] * 2,
    )
    name_row.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 9),
    ]))
    # Linie i podpisy w osobnych komórkach bez przesunięć typograficznych.
    pairs = []
    for value in labels:
        if value:
            pairs.append(Paragraph(
                '<font color="#67727b">________________________________</font><br/>' + escape(value),
                s["minor"],
            ))
        else:
            pairs.append("")
    t = Table([pairs], colWidths=[CONTENT_WIDTH / 2] * 2)
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 15),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
    ]))
    return t


def make_document(output, *, title, heading, subtitle, number, rows,
                  paragraph, section_label, signature_labels, footer_note):
    """Spójny A4, tę samą geometrię mają oba rodzaje dokumentów."""
    s = styles()
    doc = SimpleDocTemplate(
        output, pagesize=A4, leftMargin=SIDE_MARGIN, rightMargin=SIDE_MARGIN,
        topMargin=67, bottomMargin=74, title=title,
        author="HR Leave Manager (demo)",
    )
    story = [
        Paragraph("HR LEAVE MANAGER  /  DOKUMENT DEMONSTRACYJNY", s["minor"]),
        Spacer(1, 21),
        Paragraph(escape(heading), s["title"]),
        Paragraph(escape(subtitle), s["minor"]),
        Spacer(1, 15),
        Paragraph(escape(f"NR HR/{number:05d}"), s["minor"]),
        Spacer(1, 17),
        fields(rows, s),
        Paragraph(escape(section_label), s["section"]),
        Paragraph(escape(paragraph), s["body"]),
        Spacer(1, 50),
        signature_row(signature_labels, s),
    ]

    def page_footer(canvas, document):
        canvas.saveState()
        canvas.setStrokeColor(HAIRLINE)
        canvas.setLineWidth(0.5)
        canvas.line(SIDE_MARGIN, 62, A4_WIDTH - SIDE_MARGIN, 62)
        canvas.setFont("HrUnicode", 7.7)
        canvas.setFillColor(MUTED)
        canvas.drawString(SIDE_MARGIN, 47, "DEMO · DANE FIKCYJNE · DOKUMENT NIEOFICJALNY")
        canvas.drawRightString(A4_WIDTH - SIDE_MARGIN, 47, f"Strona {document.page}")
        canvas.restoreState()

    # Treść prawna musi pozostawać widoczna niezależnie od stopki.
    story.extend([
        Spacer(1, 38),
        Paragraph(escape(footer_note), s["minor"]),
    ])
    doc.build(story, onFirstPage=page_footer, onLaterPages=page_footer)
