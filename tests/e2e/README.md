# Testy przeglądarkowe portalu (symulowany IAM)

Opracowane na podstawie 11 scenariuszy przekazanych przez członka zespołu 7 grudnia 2026 r. Prawdziwy frontend i API, tymczasowa SQLite, testowy adapter tożsamości. Nie testują Keycloak, TLS, PostgreSQL ani infrastruktury. Nigdy nie wystawiaj server.py do sieci. Serwer wiąże tylko 127.0.0.1, wymaga flagi izolacji i katalogu tymczasowego. Nie jest częścią obrazu aplikacji.

W katalogu repozytorium (Python 3.12, Node.js 24):

```bash
python3 -m venv .venv-e2e
.venv-e2e/bin/pip install -r requirements-dev.txt
npm ci
npx playwright install --with-deps chromium firefox webkit
E2E_PYTHON="$PWD/.venv-e2e/bin/python" node --test --test-reporter=tap tests/e2e/portal.test.cjs
```

Na Windows ustaw E2E_PYTHON na ścieżkę .venv-e2e/Scripts/python.exe. E2E_BROWSER_PATH opcjonalnie wskazuje Edge/Chromium. E05–E07 przygotowują własne wnioski; nie wymagają sukcesu E04. E08 czeka na aktualizację DOM bez przechodzenia do innej zakładki. Testy współdzielą tymczasową bazę, ale używają odrębnych terminów. Po przerwaniu mogą pozostać lokalne katalogi hr-e2e-*.

Rzeczywisty Keycloak testujemy oddzielnie przez tests/keycloak-browser-smoke.sh. Testy zdalne opisano w [Remote QA](../../docs/testing/remote-qa.md).

[Audyt G3](../../docs/testing/g3-ui-ux-audit.md) obejmuje też próby trzech silników, stany błędów oraz porównanie obrazów.
