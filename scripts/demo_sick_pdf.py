"""Fikcyjny, czytelny załącznik pracownika do nieobecności chorobowej.

To oświadczenie demonstracyjne, nie dokument medyczny ani e-ZLA.
Generator nie przyjmuje dowolnego HTML; każda wartość jest escapowana.
"""
from io import BytesIO


from app.pdf_layout import make_document


def build_demo_sick_attachment(leave, employee) -> bytes:
    """Fikcyjne oświadczenie pracownika w tym samym stylu co PDF wniosku."""
    if leave.leave_type != "SICK":
        raise ValueError("Załącznik demonstracyjny jest dostępny wyłącznie dla SICK")
    output = BytesIO()
    make_document(
        output,
        title=f"DEMO - oświadczenie o nieobecności - {leave.id}",
        heading="Oświadczenie o zgłoszeniu nieobecności",
        subtitle="Załącznik pracownika do zgłoszenia nieobecności chorobowej",
        number=leave.id,
        rows=[
            ("Numer zgłoszenia", f"HR/{leave.id:05d}"),
            ("Pracownik", f"{employee.first_name} {employee.last_name}"),
            ("Data od", leave.start_date.strftime("%d.%m.%Y")),
            ("Data do", leave.end_date.strftime("%d.%m.%Y")),
        ],
        paragraph=(
            "Zgłaszam nieobecność w pracy w podanym okresie. Niniejsze "
            "oświadczenie jest fikcyjnym załącznikiem demonstracyjnym. "
            "Nie zawiera diagnozy ani danych medycznych."
        ),
        section_label="Oświadczenie pracownika",
        signature_labels=("Podpis pracownika (demo)", ""),
        footer_note=(
            "Fikcyjny załącznik testowy. Nie stanowi zwolnienia lekarskiego "
            "ani zaświadczenia e-ZLA i nie może służyć do celów kadrowych."
        ),
    )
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
