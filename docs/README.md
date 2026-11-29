# Jak czytać dokumentację projektu

Dokumentacja opisuje projekt **HR Leave Manager** wykonany w ramach zajęć AI-Driven DevSecOps. Część plików powstała podczas wcześniejszych faz, kiedy system miał inną architekturę. Zostawiliśmy je jako dowód wykonanej pracy, a nie aktualne instrukcje instalacji.

## Standard nazw plików

- Dokumenty i diagramy: **angielskie nazwy**, małe litery, wyrazy rozdzielone myślnikami (`kebab-case`), np. `keycloak-threat-model.md`.
- Pliki indeksowe zachowują `README.md`; pliki wymagane przez Docker, Python, Alembic i GitHub Actions zachowują konwencje swoich narzędzi (`Dockerfile`, `test_*.py`, `*.yml`).
- Polskie pozostają **treści dokumentów**, nazwy katalogów i plików są techniczne i angielskie.
- Dawne nazwy i lokalizacje są nadal odtwarzalne z historii Git, ale bieżące linki prowadzą do nowych ścieżek.

## Aktualna wersja

| Dokument | Zawartość |
| --- | --- |
| [Sprawozdanie](devsecops-report.md) | Podsumowanie wymagań, trzech faz, wyników i braków |
| [README główne](../README.md) | Funkcje, architektura i lokalny start |
| [Architektura](ops/architecture.svg) | Schemat bieżących usług i przepływów |
| [Obsługa systemu](ops/local-operations.md) | Start, diagnostyka, kopie zapasowe, odtwarzanie |
| [Kalendarz i limity](leave-calendar-and-limits.md) | Uproszczone zasady urlopowe i API |
| [Praca zdalna i zespół](remote-work-team-availability.md) | Typ REMOTE_WORK, zasady widoczności i panel managera |
| [Konta HR](ops/keycloak-hr-administration.md) | Różnica między administracją w Keycloak a rolami HR |
| [Dane demo](ops/keycloak-postgres-demo.md) | Tworzenie fikcyjnych danych wyłącznie w nowym środowisku testowym |
| [Bezpieczeństwo obrazów](security/image-scan-remediation.md) | Historia skanów i aktualny sposób weryfikacji |
| [Aktualny model zagrożeń](security/keycloak-threat-model.md) | STRIDE dla Keycloak, Caddy, dwóch PostgreSQL i PDF |
| [Plan historycznych testów](acceptance-test-plan.md) | Udokumentowany wcześniejszy przebieg i scenariusze bazowe |
| [Checklista zespołu QA](team-qa-checklist.md) | Scenariusze do wykonania: UI/UX, funkcje, bezpieczeństwo, CI, statusy i dowody |
| [Redesign portalu — PR #31](pr-31-frontend-redesign.md) | Zmiany w jasnym i ciemnym motywie, responsywność i nawigacja |
| [GHCR + Cloudflare — plan wydania](ops/ghcr-cloudflare-demo-release-plan.md) | Etap wdrożeniowy po akceptacji testów zespołowych |
| [Proxmox + Cloudflare — propozycja](ops/proxmox-cloudflare-deployment-option.md) | Niewdrożony wariant przyszłej publikacji aplikacji |

## Materiały historyczne — nie stosować jako instrukcji obecnego systemu

- `phases/phase-1/` — pierwszy działający, celowo podatny prototyp FastAPI/SQLite.
- `phases/phase-2-audit-deliverable/` — audyt i model STRIDE przygotowane dla prototypu.
- `phases/legacy-tools/seed-demo-sqlite.py.txt` — archiwalny generator SQLite, zachowany jako plik tekstowy. **Nie jest częścią obecnego środowiska**; używamy `scripts/provision-demo.py`.
- `docs/security/automated-baseline-results.md`, `sec-r1-implementation.md`, `phase-2-final-report.md`, `ai-red-team-methodology.md`, `vulnerabilities-before-after.md` — wyniki, dowody i opis zmian w Fazie 2.
- `docs/ops/legacy-demo-data.md`, `legacy-split-databases.md`, `implementation-review-2026-11-18.md`, `devsecops-audit-2026-11-18.md` — wcześniejsza Faza 3, gdy wykorzystywano SQLite HR i osobny PostgreSQL do logowania.
- `docs/ops/evidence/` — zachowane wyniki skanów z określonych dni. Nie świadczą o stanie dzisiejszych obrazów.

Skrypty `scripts/migrate_auth_db.py` i `scripts/reset_demo_dataset.py` były przygotowane dla starej architektury. Usunęliśmy je z bieżącego drzewa projektu, ponieważ nie działają z aktualnym Keycloak. Ich historyczne wersje są dostępne w historii Git; nie należy ich uruchamiać na obecnych bazach.

**Obecnie** logowaniem zajmuje się Keycloak, baza HR działa w PostgreSQL, a Keycloak ma drugą bazę PostgreSQL. Historyczne wyniki testów i skanów pozostają wynikami historycznymi. Nie zastępujemy ich nowymi liczbami.

## Stan po scaleniu PR #29–#31 (29.11.2026)

Połączenie gałęzi PDF/Keycloak, dokumentów demonstracyjnych i nowego frontendu zostało zakończone. Automatyczne workflow na commitach PR przeszły, ale nowa wersja wymaga **osobnej walidacji zespołu na docelowym SHA**. Testy są rozdzielone na wizualne, funkcjonalne i bezpieczeństwa w [checkliście](team-qa-checklist.md). Nowe funkcje dotyczą m.in. pracy zdalnej i planowanej dostępności, trzech szablonów PDF, załączników demonstracyjnych i responsywnego UI. Wdrożenie GHCR/Cloudflare pozostaje w planie.

## Czego jeszcze brakuje

Aplikacja działa lokalnie i ma CI/CD. Izolowany test Keycloak/Chromium przeszedł w [GitHub Actions PR #24](https://github.com/pniewrzol/ai-driven-devsecops-hr-manager/actions/runs/46157138433). Testy manualne i pełna akceptacja zespołu pozostają [do wykonania](team-qa-checklist.md); nie wolno uznawać ich za zaliczone bez dowodów. **Wdrożenie w chmurze zostało odłożone**. Instrukcja uczelniana wymaga również działającej aplikacji w chmurze. Na razie opisujemy ten warunek jako niespełniony.
