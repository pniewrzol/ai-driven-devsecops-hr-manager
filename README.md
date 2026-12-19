# HR Leave Manager — projekt AI-Driven DevSecOps

HR Leave Manager to projekt zaliczeniowy. Aplikacja pozwala pracownikom składać wnioski o nieobecność, a przełożonym je zatwierdzać lub odrzucać. Do zwolnienia lekarskiego można dodać plik PDF. Używamy wyłącznie fikcyjnych danych.

**Stan projektu (04.12.2026):** aplikacja ma wariant lokalny i Remote Demo z obrazów GHCR. Wdrożenie zdalne oraz wyniki testów infrastruktury opisano w [dokumentacji infrastruktury i bezpieczeństwa](docs/deployment/remote-infrastructure-security.md). Testy infrastruktury nie zastępują pełnych testów funkcjonalnych zespołu.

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

Dane HR i dane logowania są przechowywane oddzielnie. Tylko Caddy publikuje porty na komputerze. Bardziej szczegółowy [diagram architektury](docs/architecture/architecture.svg) znajduje się w dokumentacji.

## Co można zrobić w portalu

- **Pracownik** składa własne wnioski, pobiera systemowe PDF-y i dodaje załączniki do oczekującego zwolnienia. Domyślne limity wynoszą 5 MiB na plik oraz 5 plików i 15 MiB na wniosek.
- **Manager** ma własny pulpit. Decyzje, historia, dostępność zespołu i filtry kalendarza działają niezależnie od pulpitu.
- **HR** prowadzi miesięczną ewidencję, eksportuje CSV i edytuje dane kadrowe oraz limity. Filtr raportu nie zmienia właściciela pulpitu.
- **Administrator** zarządza pracownikami, kontami, przypisaniem managerów, dniami wolnymi i limitami. Tylko ta rola ma wybór pracownika na pulpicie. Podgląd nie zmienia tożsamości i nie pozwala składać cudzych wniosków.
- Każda rola może korzystać z kalendarza i dostępnych dla niej filtrów wniosków.
- Portal ma interfejs dostosowany do komputera i telefonu z jasnym i ciemnym motywem, ikonami akcji i polskimi komunikatami formularzy.
- Fikcyjne załączniki wygenerowane dla nowego zestawu demo są wyraźnie oznaczone jako demonstracyjne, nie stanowią zaświadczeń e-ZLA; starsze zapisane PDF-y nie zmieniają się samoczynnie po aktualizacji aplikacji.

Zasady urlopowe są uproszczone do demonstracji: poniedziałek–piątek, 8 godzin dziennie i domyślnie 26 dni w roku. Nie jest to pełne naliczanie urlopów zgodne z indywidualnym grafikiem pracy. Szczegóły: [kalendarz i limity](docs/features/leave-calendar-and-limits.md).

## Demonstracja z gotowych obrazów GHCR

Na dedykowanej VM Debian użyj [instrukcji jednopoleceniowego wdrożenia GHCR](docs/deployment/ghcr-demo.md). Po instalacji pakietu `acl` i udostępnieniu zatwierdzonych obrazów w GHCR wystarczy `bash scripts/deploy-demo.sh`. Skrypt wykonuje kontrolowaną inicjalizację nowej bazy, migracje, konfigurację Keycloak i jednokrotny import fikcyjnych danych HR. Istniejące dane pozostają w wolumenach; nie obsługujemy automatycznego resetu. Nadal wymagana jest lokalna domena `hr.localhost`.

## Demonstracja zdalna

Osobny wariant GHCR: [instrukcja Remote Demo](docs/deployment/remote-demo.md). Nie zmienia lokalnego trybu demo.

[Infrastruktura i bezpieczeństwo Remote Demo](docs/deployment/remote-infrastructure-security.md) — architektura, segmentacja, TLS, wyniki odbioru z 4 i 11 grudnia 2026 r., incydent IPAM i ograniczenia (źródło v1.3.1).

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

Dla nowej, pustej bazy migracje wykonujemy zgodnie z [instrukcją operatora](docs/operations/local-operations.md), używając konta właściciela bazy i pliku sekretu. Obecna wersja schematu powinna być na rewizji `20261213_08`. Przed zmianami istniejących danych robimy kopię zapasową.

### 4. Logowanie

- Portal: **https://hr.localhost/portal**
- Panel administracyjny Keycloak: **https://hr.localhost/identity/admin/**
- Administrator techniczny Keycloak działa w realmie `master`. Jego nazwa to domyślnie `kc-admin`, a hasło startowe znajduje się lokalnie w `deploy/secrets/keycloak-bootstrap-admin-password`. Nie publikujemy go w repozytorium.
- Użytkownicy portalu są w realmie `hr` i muszą mieć konto powiązane z odpowiednim rekordem HR.

Instrukcja zakładania i wiązania kont: [panel HR i Keycloak](docs/operations/keycloak-hr-administration.md). Dane demonstracyjne: [opis generatora](docs/operations/keycloak-postgres-demo.md).

## Aktualizacja działającej instalacji lokalnej

Dla obrazów GHCR używamy osobnej [procedury aktualizacji i wycofania Remote Demo](docs/deployment/remote-demo.md#aktualizacja-i-wycofanie). Poniższe polecenia dotyczą wyłącznie wariantu budowanego lokalnie.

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

Adres `/health` informuje, czy proces aplikacji działa. Nie potwierdza jednak samodzielnie działania bazy danych ani logowania Keycloak.

W projekcie są testy Python i JavaScript. GitHub Actions uruchamia testy, skanowanie Semgrep i pip-audit, a następnie buduje obrazy, sprawdza je Trivy i wykonuje test kontenerowy. Workflow `Isolated Keycloak browser E2E` jest wywoływany przez Phase 3 CI i może być uruchomiony ręcznie. Sprawdza logowanie i przepływ Keycloak w Chromium; jego sukces jest wymagany przed publikacją GHCR. CI skanuje również bieżący checkout pod kątem sekretów i zapisuje SBOM obrazów. **Nie uruchamiamy go na działającej instalacji z danymi** — tworzy i usuwa odizolowany projekt Compose z własnymi wolumenami. Zasady i lista testów: [plan testów](docs/testing/acceptance-test-plan.md).

Zabezpieczenia obejmują między innymi: uwierzytelnianie przez Keycloak, uprawnienia do danych, kontrolę dostępu do PDF, limit 5 MiB na plik i zablokowanie historycznej trasy Path Traversal. Weryfikacja PDF jest podstawowa — nie zastępuje antywirusa ani pełnej analizy dokumentów.

## Projektowanie interfejsu w Codex

Repozytorium zawiera [Apple HIG Frontend](.agents/skills/apple-hig-frontend/SKILL.md). Po pobraniu zmian otwórz projekt w Codex i rozpocznij nową sesję. Możesz użyć `$apple-hig-frontend` bez osobnej instalacji. Przykładowe polecenie

```text
$apple-hig-frontend Oceń formularz „Złóż wniosek” na telefonie i komputerze.
Sprawdź obsługę klawiaturą i czytelność błędów w obu motywach. Nie zmieniaj kodu.
```

Jeśli pracujesz bez Codex, możesz skorzystać bezpośrednio z zasad [wyglądu](.agents/skills/apple-hig-frontend/references/visual-system.md), [interakcji](.agents/skills/apple-hig-frontend/references/interactions.md) i [weryfikacji dostępności](.agents/skills/apple-hig-frontend/references/verification.md).

## Dokumentacja i dalsze etapy

**[Otwórz centralny spis dokumentacji](docs/README.md)** — jeden punkt startowy dla programistów, operatorów i testerów.

- [Architektura](docs/architecture/README.md)
- [Instrukcje operacyjne](docs/operations/README.md)
- [Funkcjonalności i kalendarz](docs/features/README.md)
- [Testy zespołowe](docs/testing/README.md)
- [Bezpieczeństwo](docs/security/README.md)
- [Publikacja GHCR/Cloudflare](docs/deployment/README.md)
- [Sprawozdanie i materiały historyczne](docs/archive/README.md)

**Status:** zmiany funkcjonalne i interfejs scalone; infrastruktura Remote Demo opisana wraz z wynikami odbioru. Pełne testy zespołowe pozostają do udokumentowania.

Testy zespołowe i kontrolowane testy po wdrożeniu: [Remote QA](docs/testing/remote-qa.md).
