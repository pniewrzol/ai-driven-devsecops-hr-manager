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

## Docker i Google Compute Engine

Obraz wykorzystuje dwa etapy na wspólnej bazie Wolfi przypiętej do digestu,
z Pythonem 3.12 i SQLite co najmniej 3.54.1. Builder instaluje
zależności produkcyjne do virtualenv, a runtime otrzymuje virtualenv i kod `app/`.
Aplikacja działa jako użytkownik `10001:10001`, z jednym procesem Uvicorn na porcie
8080. Kod pozostaje własnością roota; zapis jest potrzebny tylko w katalogach danych.
Obraz nie zawiera lokalnej bazy, PDF-ów, kont demonstracyjnych ani narzędzi testowych.

### Budowanie i uruchomienie

```bash
docker build -t hr-leave-manager:local .
docker volume create hr-instance
docker volume create hr-uploads
docker run -d --name hr-leave-manager --restart unless-stopped \
  -p 127.0.0.1:8080:8080 \
  --mount type=volume,src=hr-instance,dst=/app/instance \
  --mount type=volume,src=hr-uploads,dst=/app/uploads \
  --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  --cap-drop ALL --security-opt no-new-privileges=true \
  hr-leave-manager:local
curl --fail http://127.0.0.1:8080/health
docker inspect --format '{{.State.Health.Status}}' hr-leave-manager
```

Portal: `http://127.0.0.1:8080/portal`. Nowa baza jest inicjalizowana automatycznie,
ale nie są tworzone żadne konta. Istniejące dane można przenieść według instrukcji
poniżej. Docker nadaje nowym, pustym wolumenom uprawnienia katalogów z obrazu.
Zmienne `HR_DATABASE_URL` i `HR_UPLOAD_DIR` pozwalają zmienić lokalizacje danych;
nowe lokalizacje muszą mieć odpowiednie montowania i uprawnienia.

### Przeniesienie istniejących danych

Zatrzymaj wszystkie procesy zapisujące do źródłowej bazy i wykonaj kopię zapasową
`instance/` oraz `uploads/`. Przed pierwszym uruchomieniem aplikacji skopiuj dane
do **nowych, pustych** wolumenów. Nie wykonuj tej operacji na używanych wolumenach.
Poniższe polecenie uruchom z katalogu projektu po utworzeniu wolumenów:

```bash
docker run --rm --user 0:0 \
  --mount type=bind,src="$PWD/instance",dst=/source-instance,readonly \
  --mount type=bind,src="$PWD/uploads",dst=/source-uploads,readonly \
  --mount type=volume,src=hr-instance,dst=/app/instance \
  --mount type=volume,src=hr-uploads,dst=/app/uploads \
  --entrypoint /bin/sh hr-leave-manager:local -c \
  'cp -a /source-instance/. /app/instance/ && cp -a /source-uploads/. /app/uploads/ && chown -R 10001:10001 /app/instance /app/uploads'
```

Pomocniczy kontener używa roota tylko do kopiowania i ustawienia właściciela danych.
Przy rootless Docker jest to root wewnątrz przestrzeni użytkownika, nie root hosta.
Nie ustawiaj właściciela katalogów hosta na UID 10001 w ciemno: rootless Docker
mapuje identyfikatory na inne UID hosta. Preferuj powyższe wolumeny nazwane.
Usunięcie kontenera nie usuwa tych wolumenów; `docker volume rm` usuwa dane.

### Rootless Docker na VM

Dyrektywa `USER` zapewnia użytkownika non-root w kontenerze. Rootless Docker wymaga
osobnej konfiguracji hosta zgodnie z [instrukcją Docker](https://docs.docker.com/engine/security/rootless/).
Na VM z Linuxem zainstaluj wymagane narzędzia `newuidmap`/`newgidmap` oraz pakiet
Docker rootless i skonfiguruj co najmniej 65 536 podrzędnych UID/GID dla użytkownika.
Następnie, jako zwykły użytkownik VM:

```bash
dockerd-rootless-setuptool.sh install
docker context use rootless
systemctl --user enable --now docker
sudo loginctl enable-linger "$(whoami)"
docker info
```

Sprawdź obecność `rootless` w `Security Options`. Polecenia `docker` wykonuj bez
`sudo`; upewnij się, że wskazują rootless daemon. Konfiguracja ta dotyczy przyszłej
VM; Docker Desktop na komputerze deweloperskim nie jest dowodem rootless na VM.

### Wdrożenie na Compute Engine

Użyj jednego kontenera aplikacji i dysku trwałego VM dla danych Docker, w tym obu
wolumenów. Ustal kopie zapasowe bazy i PDF-ów oraz politykę zachowania dysku przy
usuwaniu VM; wolumen Docker sam w sobie nie jest kopią zapasową.
Obraz buduj dla architektury VM (np. `docker build --platform linux/amd64 ...`
dla VM x86, także gdy budujesz na komputerze ARM).

Port jest publikowany tylko na loopback. Przy wdrożeniu wystaw aplikację przez
reverse proxy z HTTPS, a w `docker run` dodaj `-e HR_COOKIE_SECURE=true`.
Do lokalnych testów HTTP pozostaw domyślną wartość `false`.
Kontener ma wbudowany health check `/health`; Docker oznacza jego stan,
ale sama polityka restartu nie restartuje kontenera tylko dlatego, że jest unhealthy.
Provisioning VM, konfiguracja HTTPS i publikacja obrazu są osobnym etapem.
Dotychczasowe ograniczenia bezpieczeństwa aplikacji nadal obowiązują.

## Faza 3 — CI/CD i architektura sieciowa

Workflow [GitHub Actions](.github/workflows/ci.yml) uruchamia testy, Semgrep oraz
pip-audit **przed zbudowaniem obrazu Docker**. Następnie Trivy sprawdza obraz,
a test kontenera weryfikuje `/health`, użytkownika non-root i trwałość danych.
Udany push do `main` publikuje sprawdzony obraz w GHCR z tagiem pełnego SHA commita;
pull requesty i uruchomienia ręczne nie publikują obrazów.

[Instrukcja Fazy 3](docs/ops/PHASE3_OPS.md) wyjaśnia etapy potoku, dowody do oddania,
diagram sieci, reguły firewall oraz ręczne wdrożenie, backup i rollback na jednej
VM Google Compute Engine. Utworzenie infrastruktury i wdrożenie nie są wykonywane
automatycznie przez workflow. Wyniki CI będą dostępne po wypchnięciu zmian do GitHub.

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

Dla nowej, pustej bazy (wyłącznie lokalnie):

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

Ostatni **zapisany** przebieg: `15 passed` (`TEST_RESULTS_SEC_R2_R3.txt`). Wyniki Semgrep/Bandit/pip-audit sprzed napraw i po naprawach znajdują się w `docs/security/evidence/{baseline,after}/` (wszystkie zgłaszają 0 znalezisk). Skany automatyczne nie dowodzą braku wszystkich podatności.

- Faza 1: `Phases/Phase1/`.
- Audyt bazowy: `Phases/phase2-audit-deliverable/docs/security/` (archiwalny materiał „przed”).
- Raport SEC: `docs/security/PHASE2_FINAL_REPORT.md`.
- Instrukcja poprawki interfejsu PDF: `README_PATCH.md` (archiwum techniczne).

## Git i kolejne prace

- `main`: kod Fazy 1 i Fazy 2 po scaleniu PR #1.
- `feature/phase-2-sec`: historia prac zabezpieczających.
- `feature/phase-3-ops`: gałąź przygotowana dla Fazy 3.
- Tagi `phase-1-vulnerable` i `phase-2-secured` pozostają punktami odniesienia dla porównania przed/po.

Prace OPS należy prowadzić na osobnej gałęzi i dopiero po testach scalić z `main`.

## Uzupełniające materiały do zaliczenia SEC

- [Metodyka pracy AI w roli Wirtualnego Red Teamera](docs/security/AI_RED_TEAM_METHODOLOGY.md) — proces analizy, modelowanie zagrożeń, przykładowe prompty i sposób weryfikacji.
- [Macierz podatności: stan przed/po](docs/security/VULNERABILITIES_BEFORE_AFTER.md) — mapowanie OWASP/CWE, lokalizacje w kodzie, testy i ryzyka rezydualne.

Prompty w dokumencie metodycznym są oznaczone jako rekonstrukcje do demonstracji, nie jako dosłowne historyczne cytaty.
