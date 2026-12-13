"""Generowane dokumenty dla wniosków HR. Nie są załącznikami medycznymi.

Każde żądanie przechodzi ten sam RBAC co odczyt wniosku.
PDF powstaje w pamięci, bez zapisywania w wolumenie uploads.
"""
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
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
    "CANCEL_REQUESTED": "Zatwierdzony – prośba o cofnięcie",
    "CANCELLED": "Anulowany",
}


def _register_font():
    """Zgodność ze starszymi testami i importami."""
    from ..pdf_layout import register_font
    return register_font()


def build_document(leave, employee: Employee) -> bytes:
    if leave.leave_type not in LABELS:
        raise HTTPException(422, "Brak szablonu PDF dla tego typu wniosku.")
    heading, kind = LABELS[leave.leave_type]
    if leave.leave_type == "SICK":
        description = (
            "Zarejestrowano zgłoszenie nieobecności chorobowej w podanym "
            "terminie. Dokument potwierdza wpis w systemie, nie jest "
            "zaświadczeniem lekarskim ani zwolnieniem e-ZLA."
        )
    elif leave.leave_type == "REMOTE_WORK":
        description = (
            "Wniosek dotyczy wykonywania pracy zdalnej w podanym terminie. "
            "Ostateczna decyzja jest odzwierciedlona w statusie zgłoszenia."
        )
    else:
        description = (
            "Wniosek dotyczy urlopu wypoczynkowego w podanym terminie. "
            "Ostateczna decyzja jest odzwierciedlona w statusie zgłoszenia."
        )
    from ..pdf_layout import make_document
    output = BytesIO()
    make_document(
        output,
        title=f"HR Leave Manager - wniosek {leave.id}",
        heading=heading,
        subtitle="Dokument wygenerowany z danych zgłoszenia w systemie HR",
        number=leave.id,
        rows=[
            ("Numer wniosku", str(leave.id)),
            ("Pracownik", f"{employee.first_name} {employee.last_name}"),
            ("Rodzaj", kind),
            ("Data od", leave.start_date.strftime("%d.%m.%Y")),
            ("Data do", leave.end_date.strftime("%d.%m.%Y")),
            ("Status", STATUSES.get(leave.status, leave.status)),
        ],
        paragraph=description,
        section_label="Informacja o zgłoszeniu",
        signature_labels=("Podpis pracownika", "Potwierdzenie przełożonego"),
        footer_note=(
            "Wygenerowano w demonstracyjnym HR Leave Manager. "
            "Dokument nie zastępuje dokumentacji kadrowej ani medycznej."
        ),
    )
    return output.getvalue()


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
