"""Fikcyjny, czytelny załącznik pracownika do nieobecności chorobowej.

To oświadczenie demonstracyjne, nie dokument medyczny ani e-ZLA.
Generator nie przyjmuje dowolnego HTML; każda wartość jest escapowana.
"""
from io import BytesIO
from html import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

from app.routes.documents import _register_font


def build_demo_sick_attachment(leave, employee) -> bytes:
    """Generuj PDF na podstawie fikcyjnego pracownika i istniejącego wniosku."""
    if leave.leave_type != "SICK":
        raise ValueError("Załącznik demonstracyjny jest dostępny wyłącznie dla SICK")
    _register_font()
    output = BytesIO()
    document = SimpleDocTemplate(
        output, pagesize=A4, leftMargin=56, rightMargin=56,
        topMargin=68, bottomMargin=65,
        title=f"DEMO - oświadczenie o nieobecności - {leave.id}",
        author="HR Leave Manager - fikcyjne dane",
    )
    ink = colors.HexColor("#202b36")
    muted = colors.HexColor("#5c6872")
    line = colors.HexColor("#d5dbe0")
    label = ParagraphStyle("demo-label", fontName="HrUnicode", fontSize=8, leading=12, textColor=muted)
    text = ParagraphStyle("demo-text", fontName="HrUnicode", fontSize=10, leading=17, textColor=ink)
    small = ParagraphStyle("demo-small", parent=text, fontSize=8, leading=13, textColor=muted)
    heading = ParagraphStyle("demo-heading", parent=text, fontSize=16, leading=23, spaceAfter=12)
    subheading = ParagraphStyle("demo-section", parent=text, fontSize=10, leading=15, spaceBefore=19, spaceAfter=10)
    name = f"{employee.first_name} {employee.last_name}"
    row_data = [
        ("Pracownik", name),
        ("Numer zgłoszenia", f"HR/{leave.id:05d}"),
        ("Początek nieobecności", leave.start_date.strftime("%d.%m.%Y")),
        ("Koniec nieobecności", leave.end_date.strftime("%d.%m.%Y")),
    ]
    table = Table([
        [Paragraph(escape(key), label), Paragraph(escape(value), text)]
        for key, value in row_data
    ], colWidths=[160, 310], hAlign="LEFT")
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.45, line),
        ("TOPPADDING", (0, 0), (-1, -1), 12),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
    ]))
    story = [
        Paragraph("DOKUMENT DEMONSTRACYJNY · DANE FIKCYJNE", label),
        Spacer(1, 21),
        Paragraph("Oświadczenie o zgłoszeniu nieobecności", heading),
        Paragraph("Załącznik pracownika do zgłoszenia nieobecności chorobowej", small),
        Spacer(1, 24),
        table,
        Paragraph("Oświadczenie", subheading),
        Paragraph(
            "Zgłaszam nieobecność w pracy w podanym okresie. Niniejsze "
            "oświadczenie zostało przygotowane wyłącznie na potrzeby "
            "demonstracji działania systemu HR. Nie zawiera informacji "
            "o stanie zdrowia, rozpoznaniu ani rzeczywistych danych medycznych.",
            text,
        ),
        Spacer(1, 33),
        Paragraph("........................................................", text),
        Paragraph("Podpis pracownika (pole demonstracyjne)", small),
        Spacer(1, 55),
        Paragraph(
            "FIKCYJNY ZAŁĄCZNIK TESTOWY — nie stanowi zwolnienia lekarskiego "
            "ani zaświadczenia e-ZLA. Nie należy używać do celów kadrowych.",
            small,
        ),
    ]
    document.build(story)
    return output.getvalue()


def legacy_fake_pdf() -> bytes:
    """Dokładnie stara zawartość seeda; wyłącznie do identyfikacji migracji."""
    stream = b"BT /F1 14 Tf 50 740 Td (FIKCYJNY DOKUMENT TESTOWY) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    content = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(content))
        content.extend(f"{i} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(content)
    content.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        content.extend(f"{offset:010} 00000 n \n".encode())
    content.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(content)
