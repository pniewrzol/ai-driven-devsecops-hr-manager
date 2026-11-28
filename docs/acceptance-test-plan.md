# Plan testów funkcjonalnych i bezpieczeństwa — HR Leave Manager

**Stan:** plan do wykonania. Wynik ręczny ma status **NIE WYKONANO**, dopóki nie zostanie udokumentowany. Używamy tylko fikcyjnych danych i osobnego środowiska do testów destrukcyjnych. Nie resetujemy istniejących baz ani wolumenów.

## Środowiska

- **CI / automatyczne** — osobne PostgreSQL, pytest, Node, Semgrep, pip-audit, Trivy i kontenerowy smoke-test, z wynikami przypiętymi do SHA commita.
- **Test E2E** — izolowany projekt Compose przygotowany przez `tests/keycloak-browser-smoke.sh`; script **sam tworzy i usuwa tylko swój losowo nazwany projekt i jego testowe wolumeny**. Nigdy nie uruchamiać go na produkcyjnym Compose ani nie przekazywać mu katalogu z realnymi danymi.
- **Manualne** — istniejące środowisko lokalne `https://hr.localhost/portal`, tylko fikcyjne konta; przed testami zmieniającymi dane przygotować backup albo osobną instalację.

## Automatyczne — plan i dowody

| ID | Zakres | Polecenie / zadanie | Oczekiwany wynik | Wynik |
| --- | --- | --- | --- | --- |
| A01 | Funkcjonalne API i RBAC | `python -m pytest -q` na izolowanym środowisku testowym | Wszystkie testy PASS; PostgreSQL dostępny dla testów integracyjnych | DO POTWIERDZENIA |
| A02 | Interfejs JS | `node --test tests/test_portal.cjs tests/theme.test.cjs tests/ui_validation.test.cjs tests/test_admin_ui.cjs` | Wszystkie PASS | DO POTWIERDZENIA |
| A03 | SAST i zależności | GitHub Actions: Semgrep, pip-audit | Brak błędów blokujących | DO POTWIERDZENIA |
| A04 | Obrazy i kontenery | GitHub Actions: Trivy i `scripts/ci-smoke.sh` | PASS, raporty i smoke na jednorazowych danych | DO POTWIERDZENIA |
| A05 | OIDC/Keycloak/Chromium | `bash tests/keycloak-browser-smoke.sh` w odizolowanym środowisku Docker | Przepływ PKCE, test TLS, API, logowanie i cofnięcie dostępu PASS | DO POTWIERDZENIA |
| A06 | Dokumentacja | Kontrola linków i zgodności poleceń | Brak błędnych odnośników, brak nieaktualnych poleceń w instrukcjach bieżących | DO POTWIERDZENIA |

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

- Zielony pełny przebieg CI na badanym SHA; bez nieoczekiwanych SKIP.
- Osobny, ukończony test Keycloak/Chromium i podane wyniki.
- Wszystkie scenariusze M01–M14 wykonane; ewentualne błędy zarejestrowane i poprawione albo świadomie zaakceptowane.
- Dopiero wtedy uzupełniamy końcowe wyniki w `docs/SPRAWOZDANIE_DEVSECOPS.md`.
