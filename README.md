# HR Leave Manager — AI-Driven DevSecOps (projekt akademicki)

Demonstracyjny portal wniosków o nieobecności pracowników z podziałem uprawnień. Technologie: **FastAPI, Python 3.12, SQLite HR, PostgreSQL Auth, JavaScript, Docker Compose i GitHub Actions**. Kod nie jest przeznaczony do użytku produkcyjnego; w repozytorium występują wyłącznie fikcyjne dane i testowe hasła.

## Stan projektu — 18 listopada 2026

| Etap | Stan |
|---|---|
| Faza 1 DEV | Zakończona; punkt referencyjny `phase-1-vulnerable` |
| Faza 2 SEC | Zakończona; PR #1 i tag `phase-2-secured` |
| Faza 3 OPS | **Lokalny PoC działający z SQLite + PostgreSQL**, CI/CD, kontener non-root, testy i audyty automatyczne; chmurowe GCE i publiczny HTTPS pozostają do zrealizowania |

Aktualna gałąź rozwojowa: `feature/phase-3-ops`. `main` pozostaje bazą do finalnego zatwierdzenia prac OPS. Na GitHubie są historyczne fazy i wynikowe pliki archiwalne, których nie należy mylić z aktualnymi testami.

**[Aktualna instrukcja Fazy 3](docs/ops/PHASE3_OPS.md)** · **[Architektura dwóch baz](docs/ops/SPLIT_DATABASES.md)** · **[Przegląd kodu i testów](docs/ops/REVIEW_2026-11-18.md)**

## Architektura

```mermaid
flowchart LR
    B[Przeglądarka] -->|HTTP lokalnie / HTTPS docelowo| A[FastAPI - non-root]
    A -->|SQLAlchemy| H[(SQLite HR: pracownicy / wnioski / metadane PDF)]
    A -->|SQLAlchemy| P[(PostgreSQL Auth: konta / hashe / sesje)]
    A -->|Filesystem| U[(Wolumen: pliki PDF)]
    subgraph Docker Compose
        A
        P
        H
        U
    end
```

- `hr-instance` — trwały wolumen SQLite HR (`employees`, `leave_requests`, `attachments`);
- `auth-db-data` — trwały wolumen PostgreSQL (`accounts`, `login_sessions`);
- `hr-uploads` — pliki PDF; aplikacja udostępnia je tylko przez kontrolowane API;
- `auth-db` nie publikuje portu `5432` na hoście.

Baza **nie jest wypalana w Dockerfile**: obraz zawiera kod i środowisko uruchomieniowe, zaś dane znajdują się w osobnych wolumenach. To realizuje separację wymaganą przez prowadzącego bez utraty trwałości danych.

## Instalacja i aktualizacja — Docker Compose

W katalogu repozytorium:

```bash
cp .env.example .env   # tylko przy pierwszej instalacji
docker compose config -q
docker compose build hr-app
docker compose up -d
docker compose ps
curl -f http://127.0.0.1:8080/health
curl -f http://127.0.0.1:8080/ready
```

Domyślnie portal: `http://127.0.0.1:8080/portal`, Swagger: `http://127.0.0.1:8080/docs`. Własne mapowanie portów hosta (np. **8082:8080**) można ustawić w `compose.yaml`; wewnątrz kontenera API nadal nasłuchuje na `8080`.

Przy aktualizacji istniejącej instalacji:

```bash
git switch feature/phase-3-ops
git pull --ff-only origin feature/phase-3-ops
docker compose build hr-app
docker compose up -d hr-app
docker compose ps
```

**Aktualizacja obrazu nie resetuje danych**. Nie uruchamiaj ponownie migratora ani generatora demonstracyjnej bazy. Nie używaj `docker compose down -v`. Przed większymi zmianami twórz backup **SQLite, PostgreSQL i załączników**; nazwany wolumen nie jest kopią zapasową.

- Migracja starej, wspólnej SQLite do dwóch baz: [SPLIT_DATABASES.md](docs/ops/SPLIT_DATABASES.md). Dotyczy **wyłącznie jednorazowej migracji** wcześniejszej Fazy 2.
- Nowy kompletny zestaw fikcyjnych danych: [FRESH_DEMO_DATA.md](docs/ops/FRESH_DEMO_DATA.md) — **reset destrukcyjny, tylko na życzenie i po backupie**.
- `seed_demo.py` to stary, idempotentny generator 6 przykładowych kont; **nie** uruchamiaj go po załadowaniu nowego zestawu 19 kont.

### Uruchomienie bez Dockera (lokalne development)

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
./start-project.sh
```

Deweloperska baza Auth musi być oddzielna od HR nawet wtedy, gdy obie korzystają z SQLite. Dla docelowego Compose używamy PostgreSQL. Serwer development: `http://127.0.0.1:8001/portal`.

## Role i funkcje

| Rola | Dostęp |
|---|---|
| EMPLOYEE | Własne dane i wnioski; dodawanie/usuwanie PDF tylko z własnych oczekujących zwolnień |
| MANAGER | Własne wnioski i zespół; zatwierdzanie/odrzucanie oczekujących wniosków podwładnych; wgląd w ich PDF, bez modyfikacji |
| ADMIN | Pełna ewidencja, tworzenie pracowników i kont, przypisywanie managerów, rozpatrywanie wniosków i edycja PDF tylko przed ich finalizacją |

Typy: `VACATION`, `SICK`, `OTHER`. Statusy: `PENDING`, `APPROVED`, `REJECTED`; decyzje finalne nie są odwracalne w obecnym MVP.

- Pole dat kontroluje kolejność **przed wysłaniem**; nie zaznacza pustych pól na czerwono przed interakcją. Backend nadal zwraca `422` dla nieprawidłowych wartości.
- Zgłoszenia o nakładających się terminach są odrzucane (`409`), z pominięciem wcześniejszych wniosków `REJECTED`.
- Możliwe jest dodawanie **wielu PDF-ów** tylko do zwolnień `SICK`: każdy plik do **5 MiB**, uproszczona weryfikacja zawartości; przy statusie `PENDING` uprawniony właściciel lub admin może usunąć pomyłkowy PDF. Manager nie może modyfikować dokumentów zespołu.
- PDF-y odczytuje się przez `/attachments/{id}` po sprawdzeniu sesji i dostępu do wniosku, nie przez publiczny katalog plików.
- UI pokazuje przetłumaczone błędy i polskie przyciski wyboru plików; natywny systemowy kalendarz może mieć język zależny od przeglądarki.
- Przycisk **Tryb jasny / Tryb ciemny** jest dostępny także przed zalogowaniem. Domyślnie motyw podąża za systemem, po ręcznym wyborze preferencja zapisywana jest lokalnie w przeglądarce. Linki PDF mają czytelny kontrast w obu wariantach.

## Demonstracyjne konta i testy

Nowy zestaw danych: **1 administrator, 3 managerów, 15 pracowników (18 rekordów HR), 19 kont, 81 wniosków, 30 PDF-ów** przed testami manualnymi. Testy mogą zwiększyć liczbę rekordów w lokalnych wolumenach. Wspólne hasło demonstracyjne: `Demo-HR-2026!ChangeMe`.

| Konto | Rola i zespół |
|---|---|
| `admin@example.test` | Administrator |
| `manager.it@example.test` | Marta Zielińska, IT — 5 pracowników |
| `manager.hr@example.test` | Piotr Wiśniewski, HR — 5 pracowników |
| `manager.ops@example.test` | Karolina Nowicka, OPS — 5 pracowników |
| `anna.kowalska@example.test` | Pracownik IT |
| `ewa.maj@example.test` | Pracownik HR |
| `kamil.sikora@example.test` | Pracownik OPS |

### Kontrole lokalne

```bash
python -m pytest -q
node --check app/web/app.js
docker compose ps
docker compose logs --tail=100 hr-app auth-db
```

GitHub Actions: [`ci.yml`](.github/workflows/ci.yml) wykonuje pytest, walidację JS, Semgrep, pip-audit, build, Trivy i smoke-test obrazu. Publikacja do GHCR odbywa się **wyłącznie po zaakceptowanym push na `main`**; sam PR nie publikuje obrazu. Historyczne pliki evidence nie są wynikami bieżącego PR.

**Ograniczenia akademickie:** brak AV/CDR dla PDF, rate limitingu logowania, pełnego audit loga i automatycznego rollbacku chmury. Chmurowe wdrożenie z HTTPS i `HR_COOKIE_SECURE=true` jest planowane, nie wykonane. Szczegóły: [raport SEC](docs/security/PHASE2_FINAL_REPORT.md) i [runbook OPS](docs/ops/PHASE3_OPS.md).

## Materiały archiwalne

- Faza 1: [raport](Phases/Phase1/PHASE_1_REPORT.md); tag `phase-1-vulnerable`.
- Faza 2: [raport końcowy](docs/security/PHASE2_FINAL_REPORT.md), [metodyka AI Red Team](docs/security/AI_RED_TEAM_METHODOLOGY.md), [podatności przed/po](docs/security/VULNERABILITIES_BEFORE_AFTER.md); tag `phase-2-secured`.
- [README_PATCH.md](README_PATCH.md) i `TEST_RESULTS*.txt` to archiwalne instrukcje/wyniki; nie dokumentują bieżącej konfiguracji OPS.

## Audyt DevSecOps Fazy 3

[Raport przeglądu zabezpieczeń, priorytetów i wyników CI](docs/ops/DEVSECOPS_AUDIT_2026-11-18.md). Wdrożenie do GCE wciąż wymaga osobnej kontroli hosta, zapory, TLS, kopii zapasowych i konfiguracji proxy.
