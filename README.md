# HR Leave Manager — AI-Driven DevSecOps (projekt akademicki)

Portal kadrowy demonstracyjny: **Python / FastAPI + SQLite + HTML/JavaScript**. Obsługuje pracowników, wnioski urlopowe i zwolnienia lekarskie (załączniki PDF wyłącznie do `SICK`), historię zgłoszeń, przypisania zespołów oraz zatwierdzanie przez managera.

## Status projektu (14 listopada 2026)

| Etap | Stan |
|---|---|
| Faza 1 — DEV | Ukończona; wersja referencyjna: tag `phase-1-vulnerable` |
| Faza 2 — SEC | Ukończona jako etap akademicki; PR #1 scalony do `main`, tag `phase-2-secured` |
| Faza 3 — OPS | Implementacja na `feature/phase-3-ops`: Docker, CI/CD i architektura; publikacja blokowana przez wyniki Trivy, wdrożenie oczekuje |

**Uwaga:** to środowisko laboratoryjne, nie system produkcyjny. Hasła i konta demonstracyjne są celowo opisane w repozytorium; nie wykorzystuj ich w rzeczywistych systemach ani nie wystawiaj tej konfiguracji do Internetu.

## Uruchomienie lokalne (EndeavourOS/Linux)

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
./start-project.sh
```

Portal: `http://127.0.0.1:8001/portal` · Swagger: `http://127.0.0.1:8001/docs`.

Dane aplikacji przechowywane są w `instance/hr_leave.db`, załączniki w `uploads/`. **Nie nadpisuj ani nie usuwaj tych katalogów przy aktualizacji.** Przed zmianami wykonaj kopię bezpieczeństwa obu katalogów. Plików SQLite i PDF nie przechowujemy w Git.

## Faza 3 — kontenery z dwiema bazami

Nowy układ danych wynika z feedbacku prowadzącego: **SQLite przechowuje dane HR**
(`employees`, `leave_requests`, `attachments`), natomiast **PostgreSQL w osobnym
kontenerze przechowuje `accounts` i `login_sessions`**. Dockerfile zawiera kod
i sterowniki, ale nie kopię bazy ani hasła użytkowników. Dane przeżywają restart dzięki
trwałym wolumenom Docker Compose.

### Pierwsze uruchomienie (puste magazyny)

```bash
cp .env.example .env
docker compose build
docker compose up -d
docker compose ps
curl -f http://127.0.0.1:8080/health

# Opcjonalne fikcyjne konta i zgłoszenia laboratoryjne:
docker compose exec hr-app python seed_demo.py --db /app/instance/hr_leave.db --uploads /app/uploads
```

Portal: `http://127.0.0.1:8080/portal`. PostgreSQL nie ma wystawionego portu hosta.
Kontener aplikacji działa jako użytkownik `10001:10001`, z systemem plików
`read_only`, a zapis jest możliwy wyłącznie do wolumenów.

**Istniejąca baza Fazy 2 wymaga jednorazowej migracji** przed startem nowej aplikacji.
Zatrzymaj stary serwer i wykonaj backup. Instrukcja zawiera dokładną kolejność:
uruchomienie PostgreSQL, przeniesienie bazy i PDF do pustych wolumenów, uruchomienie
migratora i weryfikację przypisań managerów. Migrator zachowuje ID i hashe haseł,
usuwa stare tabele auth z nowej bazy HR i unieważnia dotychczasowe sesje.

**[Pełna instrukcja migracji i rollbacku](docs/ops/SPLIT_DATABASES.md)**

Nie wykonuj `docker compose down -v`, jeśli chcesz zachować dane. Do wdrożenia
chmurowego wymagane są kopie **obu baz** i załączników, HTTPS z
`HR_COOKIE_SECURE=true` oraz prywatna sieć dla PostgreSQL.

## Faza 3 — CI/CD i architektura sieciowa

Workflow [GitHub Actions](.github/workflows/ci.yml) uruchamia testy, Semgrep oraz
pip-audit **przed zbudowaniem obrazu Docker**. Następnie Trivy sprawdza obraz,
a test kontenera weryfikuje `/health`, użytkownika non-root, izolację SQLite/PostgreSQL i trwałość obu baz.
Udany push do `main` publikuje sprawdzony obraz w GHCR z tagiem pełnego SHA commita;
pull requesty i uruchomienia ręczne nie publikują obrazów.

[Instrukcja Fazy 3](docs/ops/PHASE3_OPS.md) wyjaśnia etapy potoku, dowody do oddania,
diagram sieci, reguły firewall oraz ręczne wdrożenie, backup i rollback na jednej
VM Google Compute Engine. Utworzenie infrastruktury i wdrożenie nie są wykonywane
automatycznie przez workflow. Wyniki CI będą dostępne po wypchnięciu zmian do GitHub.

## Nowy zestaw danych laboratoryjnych (Faza 3)

Można wygenerować od podstaw **18 pracowników, 19 kont, 81 wniosków i 30 fikcyjnych PDF-ów** z podziałem na SQLite HR i PostgreSQL Auth. Operacja **zastępuje** dotychczasowe dane wyłącznie po ręcznym potwierdzeniu i wykonaniu backupu PostgreSQL; nie wykonuje się automatycznie przy aktualizacji kontenera.

**[Instrukcja bezpiecznej podmiany baz i załączników](docs/ops/FRESH_DEMO_DATA.md)**. Stary seeder `seed_demo.py` dopisuje rekordy i **nie służy do resetowania bazy**.

## Demonstracyjne konta

Wspólne hasło **fikcyjnych kont laboratoryjnych**: `Demo-HR-2026!ChangeMe`.

| Konto | Rola | Zakres |
|---|---|---|
| `manager.it@example.test` | MANAGER | Anna Kowalska, Adam Nowak |
| `manager.hr@example.test` | MANAGER | Ewa Maj, Tomasz Lis |
| `anna.kowalska@example.test` | EMPLOYEE | Własne wnioski |
| `adam.nowak@example.test` | EMPLOYEE | Własne wnioski |
| `ewa.maj@example.test` | EMPLOYEE | Własne wnioski |
| `tomasz.lis@example.test` | EMPLOYEE | Własne wnioski |

W projekcie pozostawiono również przykładowe konto administratora; jego dane są udokumentowane w `users.txt` (tylko laboratorium). Jeżeli konta są już w bazie, **nie musisz ponownie uruchamiać seedera**.

Dla nowej, pustej bazy (wyłącznie lokalnie, osobna baza Auth SQLite):

```bash
python seed_demo.py --db instance/hr_leave.db --uploads uploads
```

Seeder dopisuje fikcyjne dane i wykonuje kopię istniejącego pliku SQLite; nie zastępuje zasobów aplikacji.

## Funkcje i ograniczenia

- Role: EMPLOYEE (własne dane), MANAGER (pracownicy przypisani do zespołu), ADMIN (zarządzanie).
- Logowanie sesyjne HttpOnly, SameSite=Strict, token CSRF i serwerowa kontrola dostępu (RBAC).
- PDF wyłącznie dla `SICK`: limit 5 MiB, podstawowa weryfikacja zawartości, identyfikatory plików generowane po stronie serwera, kontrola dostępu.
- Walidacja dat i odrzucanie nakładających się wniosków.

Nie jest to kompletna ochrona produkcyjna: walidacja PDF nie zastępuje AV/CDR, nie ma globalnego rate limit ani pełnego dziennika audytowego, a HTTPS i cookies `Secure` trzeba skonfigurować przy wdrożeniu. Zobacz `docs/security/PHASE2_FINAL_REPORT.md`.

## Testy i materiały dowodowe

```bash
python -m pytest -q
./run-security-scans.sh
```

Ostatni **historyczny** przebieg Fazy 2: `15 passed` (`TEST_RESULTS_SEC_R2_R3.txt`). Wyniki Semgrep/Bandit/pip-audit sprzed napraw i po naprawach znajdują się w `docs/security/evidence/{baseline,after}/` (wszystkie zgłaszają 0 znalezisk). Skany automatyczne nie dowodzą braku wszystkich podatności.

- Faza 1: `Phases/Phase1/`.
- Audyt bazowy: `Phases/phase2-audit-deliverable/docs/security/` (archiwalny materiał „przed”).
- Raport SEC: `docs/security/PHASE2_FINAL_REPORT.md`.
- Instrukcja poprawki interfejsu PDF: `README_PATCH.md` (archiwum techniczne).

## Git i kolejne prace

- `main`: kod Fazy 1 i Fazy 2 po scaleniu PR #1.
- `feature/phase-2-sec`: historia prac zabezpieczających.
- `feature/phase-3-ops`: główna gałąź Fazy 3; zmiany podziału baz powstają na `feature/phase3-split-auth-postgres`.
- Tagi `phase-1-vulnerable` i `phase-2-secured` pozostają punktami odniesienia dla porównania przed/po.

Prace OPS należy prowadzić na osobnej gałęzi i dopiero po testach scalić z `main`.

## Uzupełniające materiały do zaliczenia SEC

- [Metodyka pracy AI w roli Wirtualnego Red Teamera](docs/security/AI_RED_TEAM_METHODOLOGY.md) — proces analizy, modelowanie zagrożeń, przykładowe prompty i sposób weryfikacji.
- [Macierz podatności: stan przed/po](docs/security/VULNERABILITIES_BEFORE_AFTER.md) — mapowanie OWASP/CWE, lokalizacje w kodzie, testy i ryzyka rezydualne.

Prompty w dokumencie metodycznym są oznaczone jako rekonstrukcje do demonstracji, nie jako dosłowne historyczne cytaty.
