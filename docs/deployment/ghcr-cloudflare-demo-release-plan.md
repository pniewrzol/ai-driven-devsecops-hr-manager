# Plan wydania demonstracyjnego: GitHub Container Registry i Cloudflare

**Status:** plan na przyszły etap. Nie jest instrukcją aktualnego wdrożenia. Decyzja o publikacji nastąpi po testach zespołu i akceptacji [checklisty](../testing/team-qa-checklist.md).

## Cel

Po zatwierdzeniu aplikacji przygotować instalację demonstracyjną możliwą do uruchomienia **z opublikowanych obrazów GHCR**, bez budowania kodu na hoście. Dostęp HTTPS ma zostać udostępniony przez Cloudflare (np. Cloudflare Tunnel) z odpowiednimi ograniczeniami. Lokalna architektura pozostaje punktem wyjścia, ale konfiguracja demo wymaga osobnego przeglądu.

## Co trzeba przygotować przed publikacją

1. Zamrożony commit, tag i changelog, zamknięta lista błędów krytycznych/wysokich.
2. Zielone CI oraz podpisana checklista manualna i automatyczna.
3. Uzgodnione obrazy i wersje: FastAPI, Keycloak, Caddy i PostgreSQL. Obecny proces publikacji GHCR **nie oznacza**, że kompletny wielousługowy Compose jest gotowy do wdrożenia z samych obrazów.
4. Instrukcja inicjalizacji/odtworzenia PostgreSQL HR oraz PostgreSQL Keycloak; wolumen `uploads`; idempotentne tworzenie fikcyjnych danych demonstracyjnych na nowej instalacji.
5. Oddzielny plik Compose dla demo wykorzystujący obrazy oznaczone tagiem/digestem GHCR, z **bez budowania na serwerze** i bez publikowania portów baz danych.
6. Sekrety i konta administratorów przekazywane w bezpieczny sposób; żadne hasło i token nie są zapisane wewnątrz obrazu.
7. Zweryfikowany publiczny URL issuer OIDC Keycloak, callback `redirect_uri`, `post_logout_redirect_uri`, zaufanie TLS, reverse proxy i nagłówki forwardowane.
8. Ograniczony dostęp do demo (np. Cloudflare Access), oddzielna polityka dostępu do konsoli administracyjnej Keycloak, uwzględnienie publicznego endpointu API.
9. Backup i procedura odtworzenia, monitoring, aktualizacje obrazów, logowanie i sposób wyłączenia demo.

## Zadania na następny etap

| ID | Zadanie | Oczekiwany artefakt | Status |
| --- | --- | --- | --- |
| R01 | Ustalenie tagów i wersji obrazów GHCR | Lista obrazów i digestów | PLAN |
| R02 | Zewnętrzny Compose bez `build:` | `compose.demo.yaml`, przykładowy env i secrets | PLAN |
| R03 | Automatyczna inicjalizacja lub import odizolowanych danych demo | Dokumentacja i testy na pustych wolumenach | PLAN |
| R04 | Test czystej instalacji na Debianie/Proxmox | Raport bez lokalnego kodu źródłowego | PLAN |
| R05 | Konfiguracja Cloudflare Tunnel i DNS | Instrukcja i zweryfikowany routing HTTPS | PLAN |
| R06 | Uzgodnienie OIDC przez publiczną domenę | Keycloak login/logout i poprawne przekierowania | PLAN |
| R07 | Kontrola Cloudflare Access / sieci / RBAC | Raport kontroli dostępu | PLAN |
| R08 | Odtwarzanie, aktualizacja oraz rollback | Instrukcja operatorska i wyniki testów | PLAN |
| R09 | Release notes i instrukcja pobrania obrazu | Wersjonowane wydanie demonstracyjne | PLAN |

## Kiedy możemy opublikować demonstrację

Nie wdrażamy publicznie, dopóki nie przejdą testy zespołu, nie ma niezaakceptowanych błędów wysokiego ryzyka, konfiguracja OIDC dla domeny nie jest potwierdzona, a backup i odtwarzanie nie zostały sprawdzone. Podanie obrazu GHCR nie tworzy automatycznie działającego systemu z dwiema bazami i Keycloak.

**Stan na 29.11.2026:** wdrożenie Cloudflare nie zostało wykonane. Publikacja obrazów w CI, jeśli następuje, jest osobnym procesem od uruchomienia dostępnego przez internet demo.
