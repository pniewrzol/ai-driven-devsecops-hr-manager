# Plan testów funkcjonalnych i bezpieczeństwa — HR Leave Manager

> **Ważne (29.11.2026):** ten plik zachowuje szczegółowe historyczne wyniki poprzednich przebiegów. Bieżące testy po scaleniach PR #29, #30 i #31 należy rejestrować w [checkliście zespołowej](team-qa-checklist.md) na konkretnym SHA `main`. Nie zakładamy zaliczenia scenariuszy bez dowodów.

**Stan (28.11.2026):** automatyczne testy A01–A05 potwierdzono w GitHub Actions dla commita `11bb65c78f3c76ff0419d481fbd95a903e1125d4`. Wyniki testów na późniejszych commitach wymagają oddzielnego przebiegu. Testy manualne mają status **NIE WYKONANO**, dopóki nie zostaną udokumentowane. Używamy tylko fikcyjnych danych i osobnego środowiska do testów destrukcyjnych. Nie resetujemy istniejących baz ani wolumenów.

## Środowiska

- **CI / automatyczne** — osobne PostgreSQL, pytest, Node, Semgrep, pip-audit, Trivy i kontenerowy smoke-test, z wynikami przypiętymi do SHA commita.
- **Test E2E** — izolowany projekt Compose przygotowany przez `tests/keycloak-browser-smoke.sh`; skrypt **sam tworzy i usuwa tylko swój losowo nazwany projekt i jego testowe wolumeny**. Nigdy nie uruchamiać go na produkcyjnym Compose ani nie przekazywać mu katalogu z realnymi danymi.
- **Manualne** — istniejące środowisko lokalne `https://hr.localhost/portal`, tylko fikcyjne konta; przed testami zmieniającymi dane przygotować backup albo osobną instalację.

## Automatyczne — potwierdzone wyniki

**Dowody:** [główne CI `main`](https://github.com/pniewrzol/ai-driven-devsecops-hr-manager/actions/runs/46159334130) oraz [Keycloak i Chromium w PR #25](https://github.com/pniewrzol/ai-driven-devsecops-hr-manager/actions/runs/46158531616). Na wskazanym commicie pytest zakończył się wynikiem **124 PASS, 1 SKIP**, a Node — **22 PASS, 0 FAIL**. Pominięty test integracji z Keycloak jest uruchamiany osobno w izolowanym E2E; nie liczymy SKIP jako PASS. Zaliczone testy nie stanowią gwarancji całkowitego bezpieczeństwa.

| ID | Zakres | Polecenie / zadanie | Oczekiwany wynik | Wynik |
| --- | --- | --- | --- | --- |
| A01 | Funkcjonalne API i RBAC | `python -m pytest -q` w CI z PostgreSQL | 124 PASS, 1 SKIP (opcjonalny live Keycloak) | **PASS z 1 SKIP** |
| A02 | Interfejs JS | `node --test tests/test_portal.cjs tests/test_theme.cjs tests/test_ui_validation.cjs tests/test_admin_ui.cjs tests/test_calendar_ui.cjs tests/test_team_ui.cjs` | 22 PASS, 0 FAIL | **PASS** |
| A03 | SAST i zależności | GitHub Actions: Semgrep, pip-audit | Zadanie security gate zakończone sukcesem | **PASS** |
| A04 | Obrazy i kontenery | GitHub Actions: Trivy i `scripts/ci-smoke.sh` | Budowanie, skany i smoke na jednorazowych danych zakończone sukcesem | **PASS** |
| A05 | OIDC/Keycloak/Chromium | `bash tests/keycloak-browser-smoke.sh` w odizolowanym środowisku Docker | Przepływ PKCE, TLS, logowanie i cofnięcie dostępu | **PASS** |
| A06 | Dokumentacja | `tests/test_docs_integrity.py` | Linki względne, nazwy plików i znaczniki kodu Markdown | **PASS** (kontrola poleceń operacyjnych nadal manualna) |

**Rejestr dowodów:** data, pełny SHA, URL przebiegu Actions, liczba testów (PASS/FAIL/SKIP), raporty skanerów, wyniki E2E. `SKIP` nie jest równoznaczne z `PASS`.

## Manualne — scenariusze

| ID | Rola | Czynność i oczekiwany wynik | Wynik | Dowód |
| --- | --- | --- | --- | --- |
| M01 | Każdy | Otwórz HTTPS, sprawdź zaufany certyfikat, logowanie i wylogowanie | NIE WYKONANO | — |
| M02 | EMPLOYEE | Złóż VACATION, sprawdź status i zmianę salda | NIE WYKONANO | — |
| M03 | EMPLOYEE | Zgłoś SICK, dodaj poprawny PDF i sprawdź odczyt | NIE WYKONANO | — |
| M04 | EMPLOYEE | Spróbuj podejrzeć cudzy wniosek/PDF/API — odmowa 403/404 | NIE WYKONANO | — |
| M05 | EMPLOYEE | Spróbuj zatwierdzić wniosek lub zmienić limit — odmowa 403 | NIE WYKONANO | — |
| M06 | MANAGER | Zatwierdź lub odrzuć oczekujący wniosek podwładnego; druga decyzja — 409 | NIE WYKONANO | — |
| M07 | MANAGER | Próba decyzji dotyczącej obcego zespołu — odmowa | NIE WYKONANO | — |
| M08 | ADMIN | Utwórz pracownika i powiąż UUID Keycloak, sprawdź role i przypisanie managera | NIE WYKONANO | — |
| M09 | ADMIN | Dodaj dzień wolny i limit urlopu, sprawdź kalendarz | NIE WYKONANO | — |
| M10 | Każdy | Filtrowanie, sortowanie, paginacja i przełączanie motywu po odświeżeniu | NIE WYKONANO | — |
| M11 | EMPLOYEE | PDF niepoprawny, aktywny lub ponad 5 MiB — odrzucenie | NIE WYKONANO | — |
| M12 | Każdy | Po wylogowaniu brak dostępu do chronionego API; test wygaśnięcia sesji | NIE WYKONANO | — |
| M13 | Operator | Zweryfikuj brak hostowych portów baz, wersję migracji i stabilność restartu aplikacji | NIE WYKONANO | — |
| M14 | Operator | Odtwarzanie backupu **tylko na osobnej, pustej instalacji**; zgodność trzech magazynów | NIE WYKONANO | — |

Zrzuty ekranu powinny pokazywać efekt testu, ale nie powinny zawierać haseł, tokenów, danych dostępowych, prawdziwych danych osobowych ani dokumentów medycznych. Dla każdej niezgodności utwórz issue z krokami odtworzenia i oczekiwanym rezultatem.

## Kryterium zakończenia

- Zielony pełny przebieg CI na badanym SHA; udokumentowane SKIP i osobna walidacja niewykonanych w głównym CI testów.
- Osobny, ukończony test Keycloak/Chromium i podane wyniki.
- Wszystkie scenariusze M01–M14 wykonane; ewentualne błędy zarejestrowane i poprawione albo świadomie zaakceptowane.
- Dopiero wtedy uzupełniamy końcowe wyniki w `docs/devsecops-report.md`.
