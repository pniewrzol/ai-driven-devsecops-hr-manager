"""Kontrakt UI: zachowane wejścia, dostępność i tryby wizualne."""
from pathlib import Path
import re

WEB = Path(__file__).resolve().parents[1] / "app" / "web"
HTML = (WEB / "index.html").read_text(encoding="utf-8")
CSS = (WEB / "redesign.css").read_text(encoding="utf-8")
JS = (WEB / "app.js").read_text(encoding="utf-8")


def test_all_critical_screens_and_controls_survive_redesign():
    required = (
        "appShell", "loginScreen", "authLoading", "loginForm", "logoutButton",
        "dashboard", "requests", "calendarView", "new", "approvals",
        "teamView", "administration", "leaveSearchForm", "approvalSearchForm",
        "allRequests", "recentRequests", "approvalRequests", "calendarGrid",
        "employeeSelect", "teamAvailability", "accountBadge", "feedback",
    )
    for element in required:
        assert re.search(r'\bid="' + element + r'"', HTML), element
    ids = re.findall(r'\bid="([^"]+)"', HTML)
    assert len(ids) == len(set(ids)), "Duplicated HTML IDs break JS selection"


def test_navigation_is_accessible_and_permission_gating_is_retained():
    assert 'id="primarySidebar"' in HTML
    assert 'aria-label="Główne sekcje"' in HTML
    for protected in ("approvalNav", "teamNav", "adminNav"):
        assert re.search(r'\bid="' + protected + r'"[^>]*hidden', HTML), protected
    for section in ("dashboard", "requests", "calendarView", "new", "approvals", "teamView", "administration"):
        assert f'data-section="{section}"' in HTML
    assert 'aria-controls="primarySidebar"' in HTML
    assert 'aria-expanded="false"' in HTML
    assert "setMobileNav" in JS
    assert "'aria-current','page'" in JS
    assert "event.key==='Escape'" in JS


def test_new_design_uses_shared_tokens_and_responsive_reduced_motion():
    assert 'href="/portal/static/redesign.css"' in HTML
    for token in ("--ui-bg", "--ui-surface", "--ui-ink", "--ui-muted", "--ui-border",
                  "--ui-focus", "--ui-nav-current"):
        assert CSS.count(token) >= 2, token
    assert ':root[data-theme="dark"]' in CSS
    assert '@media(max-width:800px)' in CSS
    assert '@media(max-width:560px)' in CSS
    assert 'prefers-reduced-motion' in CSS
    assert '.shell.nav-open .sidebar' in CSS
    assert 'visibility:hidden' in CSS
    assert ':focus-visible' in CSS


def test_no_new_remote_stylesheets_or_client_side_dependencies():
    assert "fonts.googleapis" not in HTML
    assert "cdn.jsdelivr" not in HTML
    assert "unpkg.com" not in HTML
    assert 'https://' not in CSS
    assert "innerHTML" not in (WEB / "redesign.css").read_text(encoding="utf-8")


def test_favicon_is_local_and_present():
    from xml.etree import ElementTree
    assert 'rel="icon" type="image/svg+xml" href="/portal/static/favicon.svg"' in HTML
    root = ElementTree.parse(WEB / "favicon.svg").getroot()
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert root.attrib["viewBox"] == "0 0 64 64"


def test_portal_sections_are_not_nested_inside_filter_disclosure():
    from html.parser import HTMLParser

    class PortalParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.details = []
            self.sections = set()
            self.filters = 0

        def handle_starttag(self, tag, attrs):
            values = dict(attrs)
            if tag == "details":
                self.details.append(values.get("class", ""))
                if "filter-disclosure" in self.details[-1].split():
                    self.filters += 1
            if tag == "section" and "section" in values.get("class", "").split():
                assert not self.details, f"Section {values.get('id')} nested inside details"
                self.sections.add(values.get("id"))

        def handle_endtag(self, tag):
            if tag == "details":
                assert self.details, "Unmatched closing details tag"
                self.details.pop()

    parser = PortalParser()
    parser.feed(HTML)
    assert not parser.details, "Unclosed details element"
    assert parser.filters == 1
    assert {"requests", "approvals", "calendarView", "profileView", "hrView",
            "administration", "new", "teamView"} <= parser.sections
