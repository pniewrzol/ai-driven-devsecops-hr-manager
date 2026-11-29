# HR Leave Manager — projekt AI-Driven DevSecOps

HR Leave Manager to projekt zaliczeniowy. Aplikacja pozwala pracownikom składać wnioski o nieobecność, a przełożonym je zatwierdzać lub odrzucać. Do zwolnienia lekarskiego można dodać plik PDF. Używamy wyłącznie fikcyjnych danych.

**Stan projektu (29.11.2026):** PR #29 (PDF/Keycloak), #30 (dokumenty demonstracyjne, ikony) i #31 (redesign całego portalu) są scalone z `main`. Aplikacja działa lokalnie przez Docker Compose; automatyczne CI poprzedzające scalenie PR przeszło, natomiast **testy manualne i dodatkowe testy zespołowe są jeszcze do wykonania**. Uruchomienie demonstracji z obrazów GHCR przez Cloudflare planujemy dopiero po ich akceptacji. Nie używamy rzeczywistych danych kadrowych ani medycznych.

## Jak zbudowana jest aplikacja

| Element | Do czego służy |
| --- | --- |
| FastAPI | Portal i API do obsługi pracowników oraz wniosków |
| Keycloak | Logowanie i przechowywanie haseł użytkowników |
| PostgreSQL HR | Pracownicy, role, wnioski, limity i powiązania z kontami Keycloak |
| PostgreSQL Keycloak | Konta i konfiguracja usługi logowania |
| Caddy | Dostęp HTTPS do portalu i Keycloak |
| Wolumen uploads | Pliki PDF dołączone do wniosków |

Obie bazy działają w oddzielnych sieciach kontenerowych. Role **ADMIN**, **MANAGER** i **EMPLOYEE** sprawdzamy w aplikacji HR, nie na podstawie samego zalogowania do Keycloak. Hasła użytkowników nie są przechowywane w bazie HR.

Poniższy schemat pokazuje, jak komunikują się główne usługi w lokalnym Docker Compose.

```mermaid
flowchart LR
    Browser["Przeglądarka"] -->|HTTPS| Caddy["Caddy — reverse proxy"]
    Caddy -->|Portal i API| App["FastAPI — aplikacja HR"]
    Caddy -->|Logowanie /identity/| Keycloak["Keycloak"]
    App -->|Dane HR i role| HR[("PostgreSQL HR")]
    App -->|Załączniki| PDFs[("Wolumen PDF")]
    App -->|Sprawdzenie tokenu przez HTTPS| Caddy
    Keycloak -->|Konta i hasła| IdentityDB[("PostgreSQL Keycloak")]
```

Dane HR i dane logowania są przechowywane oddzielnie. Tylko Caddy publikuje porty na komputerze. Bardziej szczegółowy [diagram architektury](docs/ops/architecture.svg) znajduje się w dokumentacji.

## Co można zrobić w portalu

- **Pracownik**: widzi swoje wnioski, składa wnioski o urlop, nieobecność chorobową i pracę zdalną, pobiera systemowe PDF-y oraz dodaje załączniki PDF do oczekujących zgłoszeń chorobowych.
- **Manager**: widzi uprawniony zespół, zatwierdza lub odrzuca jego wnioski i przegląda planowaną dostępność pracowników.
- **Administrator**: zarządza pracownikami, rolami HR, przypisaniem managerów, dodatkowymi dniami wolnymi i limitami urlopu.
- Każda rola może korzystać z kalendarza i dostępnych dla niej filtrów wniosków.
- Portal ma przebudowany, responsywny interfejs z jasnym i ciemnym motywem, ikonami akcji i polskimi komunikatami formularzy.
- Fikcyjne załączniki wygenerowane dla nowego zestawu demo są wyraźnie oznaczone jako demonstracyjne, nie stanowią zaświadczeń e-ZLA; starsze zapisane PDF-y nie zmieniają się samoczynnie po aktualizacji aplikacji.

Zasady urlopowe są uproszczone do demonstracji: poniedziałek–piątek, 8 godzin dziennie i domyślnie 26 dni w roku. Nie jest to pełne naliczanie urlopów zgodne z indywidualnym grafikiem pracy. Szczegóły: [kalendarz i limity](docs/leave-calendar-and-limits.md).

## Uruchomienie lokalne

Potrzebne są Docker z Compose, Git i OpenSSL. Polecenia wykonujemy w katalogu repozytorium.

### 1. Przygotowanie

```bash
git switch main
git pull --ff-only origin main
cp -n .env.example .env
```

Jeżeli plik `.env` już istnieje, **nie nadpisujemy go**. Porównujemy go z `.env.example`. Dla lokalnego demo używamy domeny `hr.localhost` i nasłuchu na `127.0.0.1`.

### 2. Uruchomienie usług

```bash
sh scripts/local-compose-up.sh
docker compose ps
```

Skrypt przygotowuje potrzebne lokalne sekrety, certyfikat Caddy i usługi. Przy pierwszym uruchomieniu trzeba zaufać **własnemu** certyfikatowi z `deploy/local-ca/root.crt`. Nie wyłączamy weryfikacji TLS. Dla nowej instalacji przed użyciem portalu wykonujemy migracje nowej bazy, tworzymy konto Keycloak i wiążemy je z kontem HR. Sam start kontenerów nie tworzy wszystkich danych kadrowych.

### 3. Tabele bazy — tylko nowa instalacja

**Tego kroku nie wykonujemy automatycznie na działającej bazie.** Najpierw sprawdzamy obecną wersję migracji:

```bash
docker compose exec app python -m alembic current
```

Dla nowej, pustej bazy migracje wykonujemy zgodnie z [instrukcją operatora](docs/ops/local-operations.md), używając konta właściciela bazy i pliku sekretu. Obecna wersja schematu powinna być na rewizji `20261127_04`. Przed zmianami istniejących danych robimy kopię zapasową.

### 4. Logowanie

- Portal: **https://hr.localhost/portal**
- Panel administracyjny Keycloak: **https://hr.localhost/identity/admin/**
- Administrator techniczny Keycloak działa w realmie `master`. Jego nazwa to domyślnie `kc-admin`, a hasło startowe znajduje się lokalnie w `deploy/secrets/keycloak-bootstrap-admin-password`. Nie publikujemy go w repozytorium.
- Użytkownicy portalu są w realmie `hr` i muszą mieć konto powiązane z odpowiednim rekordem HR.

Instrukcja zakładania i wiązania kont: [panel HR i Keycloak](docs/ops/keycloak-hr-administration.md). Dane demonstracyjne: [opis generatora](docs/ops/keycloak-postgres-demo.md).

## Aktualizacja działającej instalacji

Najpierw sprawdzamy zmiany Git i stan bazy. Polecenia poniżej dotyczą istniejącej instalacji z poprawnie wykonanymi migracjami:

```bash
git status
git pull --ff-only origin main
export COMPOSE_PROJECT_NAME=hr-leave-manager
docker compose config --quiet
docker compose exec app python -m alembic current
docker compose build app
docker compose up -d --no-deps app
docker compose ps
docker compose logs --tail=80 app
```

`hr-leave-manager` jest tylko przykładem. W poleceniu powyżej wpisujemy **rzeczywistą nazwę** dotychczas działającego projektu z `docker compose ls`. Zmiana nazwy projektu może uruchomić inne kontenery i wolumeny. Nie używamy `docker compose down -v` i nie uruchamiamy ponownie generatora danych na istniejącej bazie.

## Testy i bezpieczeństwo

Metadane `/health` i Swagger opisują bieżącą wersję DevSecOps. `/health` jest testem działania procesu, a nie pełną kontrolą gotowości bazy i Keycloak.

W projekcie są testy Python i JavaScript. GitHub Actions uruchamia testy, skanowanie Semgrep i pip-audit, a następnie buduje obrazy, sprawdza je Trivy i wykonuje test kontenerowy. Oddzielny workflow `Isolated Keycloak browser E2E` uruchamia test logowania i przepływu Keycloak w Chromium. **Nie uruchamiamy go na działającej instalacji z danymi** — tworzy i usuwa odizolowany projekt Compose z własnymi wolumenami. Zasady i lista testów: [plan testów](docs/acceptance-test-plan.md).

Zabezpieczenia obejmują między innymi: uwierzytelnianie przez Keycloak, uprawnienia do danych, kontrolę dostępu do PDF, limit 5 MiB na plik i zablokowanie historycznej trasy Path Traversal. Weryfikacja PDF jest podstawowa — nie zastępuje antywirusa ani pełnej analizy dokumentów.

## Dokumentacja projektu

Najlepiej zacząć od [sprawozdania końcowego](docs/devsecops-report.md) i [spisu dokumentacji](docs/README.md).

- [Faza 1 — podatne MVP](phases/phase-1/phase-1-report.md)
- [Faza 2 — raport bezpieczeństwa](docs/security/phase-2-final-report.md)
- [Faza 3 — uruchomienie, backup i odzyskiwanie](docs/ops/local-operations.md)
- [Historia poprawek i dokumenty archiwalne](docs/README.md)
- [Aktualny model zagrożeń STRIDE](docs/security/keycloak-threat-model.md)
- [Plan dotychczasowych testów](docs/acceptance-test-plan.md)
- [Checklista testów zespołowych — wizualne, funkcjonalne, bezpieczeństwa](docs/team-qa-checklist.md)
- [PR #31 — przebudowa interfejsu](docs/pr-31-frontend-redesign.md)
- [Plan wydania GHCR i Cloudflare po testach](docs/ops/ghcr-cloudflare-demo-release-plan.md)
- [Proxmox VM i Cloudflare Tunnel — propozycja, nie wdrożenie](docs/ops/proxmox-cloudflare-deployment-option.md)

**Chmura:** wymaganie uczelniane pozostaje niezrealizowane. Nie mamy potwierdzenia wdrożenia na GCE ani innym środowisku chmurowym. Nie przedstawiamy publikacji obrazu do GHCR jako wdrożenia aplikacji.
