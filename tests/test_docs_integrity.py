"""Kontrola wewnętrznych odnośników i bloków kodu w dokumentacji."""
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
DOCS = [ROOT / "README.md", *ROOT.glob("docs/**/*.md"), *ROOT.glob("phases/**/*.md"),
        *ROOT.glob("tools/**/*.md"), *ROOT.glob("scripts/**/*.md")]
LINK = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")


def test_documentation_relative_links_exist():
    missing = []
    for doc in DOCS:
        content = doc.read_text(encoding="utf-8")
        for raw in LINK.findall(content):
            target = raw.strip().split()[0].strip("<>")
            if target.startswith(("#", "mailto:", "http:", "https:")):
                continue
            path = unquote(urlsplit(target).path)
            if not path:
                continue
            destination = (doc.parent / path).resolve()
            if not destination.is_relative_to(ROOT) or not destination.exists():
                missing.append(f"{doc.relative_to(ROOT)} -> {raw}")
    assert not missing, "Niepoprawne linki dokumentacji:\n" + "\n".join(missing)


def test_documentation_filenames_follow_convention():
    """Dokumenty są po angielsku, małymi literami, w kebab-case."""
    invalid = []
    for file in DOCS:
        if file.name == "README.md":
            continue
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*\.md", file.name):
            invalid.append(str(file.relative_to(ROOT)))
    assert not invalid, "Niepoprawne nazwy dokumentów: " + ", ".join(invalid)


def test_documentation_code_fences_balanced():
    unbalanced = []
    for doc in DOCS:
        content = doc.read_text(encoding="utf-8")
        blocks = sum(line.lstrip().startswith("```") for line in content.splitlines())
        if blocks % 2:
            unbalanced.append(str(doc.relative_to(ROOT)))
    assert not unbalanced, "Niezamknięte bloki Markdown: " + ", ".join(unbalanced)


def _github_heading_anchors(markdown: str) -> set[str]:
    """Typowe identyfikatory nagłówków Markdown generowane przez GitHub.

    Zachowujemy polskie litery, usuwamy interpunkcję, zamieniamy spacje na
    myślniki i numerujemy powtarzające się nagłówki (-1, -2, ...).
    """
    anchors: set[str] = set()
    occurrences: dict[str, int] = {}
    fenced = False
    for line in markdown.splitlines():
        stripped = line.lstrip()
        if stripped.startswith(("~~~", "```")):
            fenced = not fenced
            continue
        if fenced:
            continue
        match = re.match(r"^#{1,6}\s+(.+?)\s*#*\s*$", line)
        if not match:
            continue
        heading = match.group(1).lower()
        heading = re.sub(r"!?(?:\[([^\]]+)\]\([^)]*\))", r"\1", heading)
        heading = re.sub(r"<[^>]+>", "", heading)
        heading = re.sub(r"[^\w\- ]", "", heading, flags=re.UNICODE)
        slug = heading.replace(" ", "-")
        count = occurrences.get(slug, 0)
        occurrences[slug] = count + 1
        anchors.add(f"{slug}-{count}" if count else slug)
    return anchors


def test_documentation_section_links_match_headings():
    """Wykrywa linki do nieistniejących sekcji (także z polskimi znakami)."""
    missing = []
    for doc in DOCS:
        content = doc.read_text(encoding="utf-8")
        for raw in LINK.findall(content):
            target = raw.strip().split()[0].strip("<>")
            if target.startswith(("mailto:", "http:", "https:")):
                continue
            url = urlsplit(target)
            if not url.fragment:
                continue
            if url.scheme or url.netloc:
                continue
            fragment = unquote(url.fragment)
            path = unquote(url.path)
            destination = (doc.parent / path).resolve() if path else doc.resolve()
            if not destination.is_relative_to(ROOT) or not destination.is_file():
                continue  # Nieistniejące pliki sprawdza poprzedni test.
            if destination.suffix.lower() != ".md":
                continue
            headings = _github_heading_anchors(destination.read_text(encoding="utf-8"))
            if fragment not in headings:
                missing.append(f"{doc.relative_to(ROOT)} -> {raw}")
    assert not missing, "Niepoprawne odnośniki do nagłówków:\n" + "\n".join(missing)


def test_polish_heading_anchors_and_duplicates():
    text = "## E. Bezpieczeństwo — Security\n## Starsze materiały\n## Starsze materiały\n"
    assert _github_heading_anchors(text) == {
        "e-bezpieczeństwo--security", "starsze-materiały", "starsze-materiały-1"
    }


def test_operational_tool_documentation_is_included():
    assert ROOT / "tools/demo-control/README.md" in DOCS
    assert ROOT / "scripts/README.md" in DOCS
