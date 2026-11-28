# Jak czytać dokumentację projektu

Dokumentacja opisuje projekt **HR Leave Manager** wykonany w ramach zajęć AI-Driven DevSecOps. Część plików powstała podczas wcześniejszych faz, kiedy system miał inną architekturę. Zostawiliśmy je jako dowód wykonanej pracy, a nie aktualne instrukcje instalacji.

## Aktualna wersja

| Dokument | Zawartość |
| --- | --- |
| [Sprawozdanie](SPRAWOZDANIE_DEVSECOPS.md) | Podsumowanie wymagań, trzech faz, wyników i braków |
| [README główne](../README.md) | Funkcje, architektura i lokalny start |
| [Architektura](ops/architecture.svg) | Schemat bieżących usług i przepływów |
| [Obsługa systemu](ops/PHASE3_OPS.md) | Start, diagnostyka, kopie zapasowe, odtwarzanie |
| [Kalendarz i limity](leave-calendar-and-limits.md) | Uproszczone zasady urlopowe i API |
| [Konta HR](ops/RESTORED_UI_KEYCLOAK_PL.md) | Różnica między administracją w Keycloak a rolami HR |
| [Dane demo](ops/DEMO_KEYCLOAK_POSTGRES_PL.md) | Tworzenie fikcyjnych danych wyłącznie w nowym środowisku testowym |
| [Bezpieczeństwo obrazów](security/image-scan-remediation.md) | Historia skanów i aktualny sposób weryfikacji |
| [Aktualny model zagrożeń](security/THREAT_MODEL_KEYCLOAK.md) | STRIDE dla Keycloak, Caddy, dwóch PostgreSQL i PDF |
| [Plan testów](TESTY_AKCEPTACYJNE.md) | Testy automatyczne i manualne, kryteria akceptacji i miejsce na wyniki |
| [Proxmox + Cloudflare — propozycja](ops/DEPLOYMENT_OPTION_PROXMOX_CLOUDFLARE.md) | Niewdrożony wariant przyszłej publikacji aplikacji |

## Materiały historyczne — nie stosować jako instrukcji obecnego systemu

- `Phases/Phase1/` — pierwszy działający, celowo podatny prototyp FastAPI/SQLite.
- `Phases/phase2-audit-deliverable/` — audyt i model STRIDE przygotowane dla prototypu.
- `docs/security/06_AUTOMATED_BASELINE_RESULTS.md`, `07_SEC_R1_IMPLEMENTATION.md`, `PHASE2_FINAL_REPORT.md`, `AI_RED_TEAM_METHODOLOGY.md`, `VULNERABILITIES_BEFORE_AFTER.md` — wyniki, dowody i opis zmian w Fazie 2.
- `docs/ops/FRESH_DEMO_DATA.md`, `SPLIT_DATABASES.md`, `REVIEW_2026-11-18.md`, `DEVSECOPS_AUDIT_2026-11-18.md` — wcześniejsza Faza 3, gdy wykorzystywano SQLite HR i osobny PostgreSQL do logowania.
- `docs/ops/evidence/` — zachowane wyniki skanów z określonych dni. Nie świadczą o stanie dzisiejszych obrazów.

Skrypty `scripts/migrate_auth_db.py` i `scripts/reset_demo_dataset.py` były przygotowane dla starej architektury. Usunęliśmy je z bieżącego drzewa projektu, ponieważ nie działają z aktualnym Keycloak. Ich historyczne wersje są dostępne w historii Git; nie należy ich uruchamiać na obecnych bazach.

**Obecnie** logowaniem zajmuje się Keycloak, baza HR działa w PostgreSQL, a Keycloak ma drugą bazę PostgreSQL. Historyczne wyniki testów i skanów pozostają wynikami historycznymi. Nie zastępujemy ich nowymi liczbami.

## Czego jeszcze brakuje

Aplikacja działa lokalnie i ma CI/CD. Końcowe testy E2E i manualne są [zaplanowane](TESTY_AKCEPTACYJNE.md), ale nie wolno uznawać ich za zaliczone bez dowodów. **Wdrożenie w chmurze zostało odłożone**. Instrukcja uczelniana wymaga również działającej aplikacji w chmurze. Na razie opisujemy ten warunek jako niespełniony.
