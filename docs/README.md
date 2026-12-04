# Dokumentacja HR Leave Manager

Bieżąca wersja projektu: **FastAPI, Keycloak, dwie bazy PostgreSQL, Caddy i frontend HTML/CSS/JavaScript**. Wszystkie dane w demonstracji są fikcyjne. Korzystaj z poniższych sekcji — materiały archiwalne są wyraźnie oddzielone od aktualnych instrukcji.

## Najczęstsze zadania

| Potrzebuję… | Przejdź do |
| --- | --- |
| Uruchomić aplikację i poznać jej funkcje | [README główne](../README.md) |
| Zrozumieć architekturę i przepływy | [Architektura](architecture/README.md) |
| Zarządzać serwerem, Keycloak i bazami | [Instrukcje operacyjne](operations/README.md) |
| Poznać zasady wniosków i kalendarza | [Funkcjonalności](features/README.md) |
| Przetestować system ze swoim zespołem | [Testy i checklista](testing/README.md) |
| Sprawdzić model zagrożeń i kontrole | [Bezpieczeństwo](security/README.md) |
| Poznać wdrożoną infrastrukturę i wyniki odbioru | [Infrastruktura i bezpieczeństwo Remote Demo](deployment/remote-infrastructure-security.md) |
| Zainstalować lub aktualizować Remote Demo | [Instrukcja Remote Demo](deployment/remote-demo.md) |
| Zaplanować GHCR i Cloudflare | [Publikacja demonstracyjna](deployment/README.md) |
| Znaleźć raporty faz i stare PR-y | [Archiwum](archive/README.md) |

## Aktualna dokumentacja

- [Sprawozdanie trzech faz DevSecOps](devsecops-report.md)
- [Diagram usług](architecture/architecture.svg)
- [Kalendarz i limity](features/leave-calendar-and-limits.md)
- [Praca zdalna i dostępność zespołu](features/remote-work-team-availability.md)
- [Uruchamianie, aktualizacja, logi, backup](operations/local-operations.md)
- [Keycloak: zarządzanie kontami HR](operations/keycloak-hr-administration.md)
- [Generator fikcyjnego środowiska](operations/keycloak-postgres-demo.md)
- [Checklista do wypełnienia przez zespół](testing/team-qa-checklist.md)
- [Aktualny model zagrożeń STRIDE](security/keycloak-threat-model.md)
- [Plan wydania GHCR + Cloudflare](deployment/ghcr-cloudflare-demo-release-plan.md)

## Co jest historyczne?

Dokumenty z faz DEV/SEC/OPS, zapisane wyniki skanów, dawne schematy SQLite/Auth oraz notatki po zamkniętych PR-ach to **materiały dowodowe, nie aktualne instrukcje uruchamiania**. Są opisane w [archiwum](archive/README.md). Pełna historia kodu pozostaje dostępna w Git.

## Zasady dla nowych zmian

1. Aktualny przewodnik umieszczamy w odpowiedniej sekcji: architektura, funkcje, operacje, testy, bezpieczeństwo lub wydanie.
2. Historii i notatek po zakończonych PR-ach nie mieszamy z instrukcjami bieżącej aplikacji.
3. Nie kopiujemy identycznych poleceń do wielu plików: podstawowa instrukcja operacyjna jest jedna.
4. Nazwy plików Markdown pozostają angielskie, małymi literami, w `kebab-case`; treść piszemy po polsku.
5. Wyniki testów zespołu i infrastruktury odnosimy do konkretnej wersji. Publiczne demo korzysta tylko z fikcyjnych danych; zakres i czas publikacji zatwierdza operator. Pełne testy zespołowe pozostają do udokumentowania.
