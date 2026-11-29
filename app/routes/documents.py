"""Generowane dokumenty dla wniosków HR. Nie są załącznikami medycznymi.

Każde żądanie przechodzi ten sam RBAC co odczyt wniosku.
PDF powstaje w pamięci, bez zapisywania w wolumenie uploads.
"""
from io import BytesIO
from pathlib import Path
from html import escape

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from ..access import ensure_leave_access
from ..auth import require_user
from ..database import get_db
from ..models import Account, Employee

router = APIRouter(prefix="/leaves", tags=["Dokumenty PDF"])

LABELS = {
    "VACATION": ("Wniosek o urlop wypoczynkowy", "Urlop wypoczynkowy"),
    "SICK": ("Potwierdzenie zgłoszenia nieobecności chorobowej", "Nieobecność chorobowa"),
    "REMOTE_WORK": ("Wniosek o pracę zdalną", "Praca zdalna"),
}
STATUSES = {
    "PENDING": "Oczekujący",
    "APPROVED": "Zatwierdzony",
    "REJECTED": "Odrzucony",
}


def _register_font():
    """Liberation Sans is installed in the runtime image, supports Polish glyphs."""
    if "HrUnicode" in pdfmetrics.getRegisteredFontNames():
        return
    candidates = [
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
        Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
        Path("/usr/share/fonts/liberation/LiberationSans-Regular.ttf"),
        Path("/usr/share/fonts/TTF/LiberationSans-Regular.ttf"),
    ]
    font_path = next((path for path in candidates if path.is_file()), None)
    if font_path is None:
        # Distros do not agree on the TTF subfolder name (Wolfi, Alpine, Ubuntu).
        font_path = next(Path("/usr/share/fonts").rglob("LiberationSans-Regular.ttf"), None)
    if font_path is None:
        raise RuntimeError("Missing Liberation Sans TTF font in runtime image")
    pdfmetrics.registerFont(TTFont("HrUnicode", str(font_path)))


def build_document(leave, employee: Employee) -> bytes:
    if leave.leave_type not in LABELS:
        raise HTTPException(422, "Brak szablonu PDF dla tego typu wniosku.")
    _register_font()
    heading, kind = LABELS[leave.leave_type]
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=46, leftMargin=46,
        topMargin=67, bottomMargin=56,
        title=f"HR Leave Manager - wniosek {leave.id}",
        author="HR Leave Manager (demo)",
    )
    title_style = ParagraphStyle(
        "hr-title", fontName="HrUnicode", fontSize=15, leading=22,
        textColor=colors.HexColor("#202b36"), spaceAfter=12,
    )
    body_style = ParagraphStyle("hr-body", fontName="HrUnicode", fontSize=10.5, leading=17)
    info_style = ParagraphStyle(
        "hr-info", parent=body_style, fontSize=8,
        textColor=colors.HexColor("#596879"),
    )
    name = f"{employee.first_name} {employee.last_name}"
    rows = [
        ("Numer wniosku", str(leave.id)),
        ("Pracownik", name),
        ("Rodzaj", kind),
        ("Data od", leave.start_date.strftime("%d.%m.%Y")),
        ("Data do", leave.end_date.strftime("%d.%m.%Y")),
        ("Status", STATUSES.get(leave.status, leave.status)),
    ]
    # Use Paragraph to escape untrusted names, preventing markup injection.
    table = Table(
        [[Paragraph(escape(label), body_style), Paragraph(escape(value), body_style)]
         for label, value in rows],
        colWidths=[155, 335], hAlign="LEFT",
    )
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f3f5")),
        ("ROWBACKGROUNDS", (1, 0), (1, -1), [
            colors.white, colors.white,
        ]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#d5dbe0")),
        ("TOPPADDING", (0, 0), (-1, -1), 12),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
    ]))
    story = [
        Paragraph("DOKUMENT WEWNĘTRZNY · WERSJA DEMONSTRACYJNA", info_style),
        Spacer(1, 18),
        Paragraph(escape(heading), title_style),
        Paragraph("Nr HR/%05d   |   Dokument wygenerowany z danych zgłoszenia" % leave.id, info_style),
        Spacer(1, 22),
        table,
        Spacer(1, 24),
    ]
    if leave.leave_type == "SICK":
        story.append(Paragraph(
            "Dokument potwierdza zgłoszenie nieobecności. "
            "Nie jest zaświadczeniem lekarskim ani zwolnieniem e-ZLA.", body_style,
        ))
    elif leave.leave_type == "REMOTE_WORK":
        story.append(Paragraph(
            "Dokument dotyczy wniosku o pracę zdalną. "
            "Ostateczna decyzja wynika ze statusu w systemie HR.", body_style,
        ))
    else:
        story.append(Paragraph(
            "Dokument dotyczy wniosku o urlop. "
            "Ostateczna decyzja wynika ze statusu w systemie HR.", body_style,
        ))
    story.extend([
        Spacer(1, 40),
        Paragraph("........................................                   ........................................", body_style),
        Paragraph("Podpis pracownika                                            Potwierdzenie przełożonego", info_style),
        Spacer(1, 48),
        Paragraph(
            "Wygenerowano w systemie demonstracyjnym HR Leave Manager. "
            "Dokument nie zastępuje dokumentacji kadrowej ani medycznej.",
            info_style,
        ),
    ])
    doc.build(story)
    return buffer.getvalue()


@router.get("/{leave_id}/document")
def download_document(
    leave_id: int,
    db: Session = Depends(get_db),
    account: Account = Depends(require_user),
):
    leave = ensure_leave_access(db, account, leave_id)
    if leave.leave_type not in LABELS:
        raise HTTPException(404, "Dokument nie jest dostępny dla tego typu wniosku.")
    employee = db.get(Employee, leave.employee_id)
    if employee is None:
        raise HTTPException(404, "Nie znaleziono pracownika.")
    pdf = build_document(leave, employee)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="wniosek-{leave.id}.pdf"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
