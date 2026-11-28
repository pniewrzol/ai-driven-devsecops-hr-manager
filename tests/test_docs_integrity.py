"""Kontrola wewnętrznych odnośników i bloków kodu w dokumentacji."""
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
DOCS = [ROOT / "README.md", *ROOT.glob("docs/**/*.md"), *ROOT.glob("phases/**/*.md")]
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
    for file in [*ROOT.glob("docs/**/*.md"), *ROOT.glob("phases/**/*.md")]:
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
