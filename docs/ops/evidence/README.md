# Archiwalne wyniki lokalnych testów — 14 listopada 2026 r.

W tym katalogu zachowaliśmy raporty z początku Fazy OPS. Nie są to wyniki obecnej architektury z Keycloak ani dowód wdrożenia w chmurze.

| Plik | Co zawiera |
| --- | --- |
| `semgrep.json` | Wynik skanowania kodu narzędziem Semgrep |
| `pip-audit.json` | Wynik kontroli zależności Pythona |
| `requirements-resolved.txt` | Wersje zależności użyte w tamtym teście |
| `trivy-summary.json` | Informacje o podatnościach w testowanym obrazie Docker |
| `negative-semgrep-finding.json` | Próba kontrolna pokazująca, że Semgrep zgłasza znaną niebezpieczną konstrukcję |
| `negative-pip-audit-finding.json` | Próba kontrolna z podatną wersją biblioteki |

W tamtym momencie skaner Trivy zablokował pierwotny obraz oparty na Debian Bookworm. Później zmieniliśmy obraz bazowy i sposób budowania aplikacji. Nie można więc używać starego błędu jako dowodu, że obecna wersja jest podatna.

Również brak wykryć Semgrep lub pip-audit nie gwarantuje pełnego bezpieczeństwa aplikacji.

**Aktualny pipeline:** `/.github/workflows/ci.yml`. Wyniki testów należy sprawdzać dla konkretnego commita w GitHub Actions. Opis obecnej wersji znajduje się w [sprawozdaniu](../../SPRAWOZDANIE_DEVSECOPS.md).
