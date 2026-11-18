"""UI regression checks that do not require a browser or external dependencies.

These complement the API RBAC/CSRF tests and JavaScript syntax check in CI.
Visual behavior must still be manually verified in real browsers.
"""
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "app" / "web"


def test_initial_date_fields_do_not_show_errors():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    css = (WEB / "style.css").read_text(encoding="utf-8")
    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert "input:invalid:not(:placeholder-shown)" not in css
    assert "input.field-invalid" in css
    assert 'id="leaveDateError"' in html
    assert 'aria-describedby="leaveDateError"' in html
    assert "dateTo.classList.toggle('field-invalid',wrong)" in js
    assert "dateTo.setCustomValidity(wrong?message:'')" in js
    assert "field.validity.customError" in js
    assert "Data zakończenia nie może być wcześniejsza" in js
    assert ".formgrid .date-error" in css
    assert "border-left:4px solid #c62828" in css


def test_multiple_pdf_ux_still_shows_polish_labels():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    js = (WEB / "app.js").read_text(encoding="utf-8")
    css = (WEB / "style.css").read_text(encoding="utf-8")
    assert html.count('class="file-trigger"') == 3
    assert "Wybierz pliki PDF" in html
    assert "multiple" in html
    assert "attachment-item" in js
    assert ".attachment-item" in css
    assert "Nie wybrano plików." in js


def test_theme_toggle_and_pdf_contrast_present_in_both_modes():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    js = (WEB / "app.js").read_text(encoding="utf-8")
    css = (WEB / "style.css").read_text(encoding="utf-8")
    assert html.count('data-theme-toggle') == 2
    assert html.count('data-theme-icon') == 2
    assert 'aria-pressed' in js and "prefers-color-scheme: dark" in js
    assert "hr-leave-manager-theme" in js
    assert ':root[data-theme="light"]' in css
    assert ':root[data-theme="dark"]' in css
    assert ".attachment-item a.linkbtn" in css
    assert "color:#164e88" in css  # light contrast
    assert "color:#b5dbff" in css  # dark contrast
