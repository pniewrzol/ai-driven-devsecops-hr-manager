> **SEC-R1 (wersja pośrednia, localhost only):** dodano sesje HttpOnly i CSRF. Przed uruchomieniem konta utwórz `python create-account.py admin@example.test --role ADMIN`. RBAC i zabezpieczenia plików w przygotowaniu. Zobacz `docs/security/07_SEC_R1_IMPLEMENTATION.md`.

# HR Leave Manager — Faza 1: DEV

> **UWAGA: CELOWO PODATNE LABORATORIUM.** Tylko `127.0.0.1`, wyłącznie fikcyjne dane. Nie uruchamiaj w LAN, na serwerze publicznym, w kontenerze z opublikowanym portem ani z realnymi dokumentami kadrowymi. To **nie** jest wersja produkcyjna.

Projekt do zadania „AI-Driven DevSecOps”, scenariusz 1: **Portal Kadrowy (HR Leave Manager)**. Wersja 0.1.0 realizuje etap DEV: działający backend, logika biznesowa, SQLite, upload dokumentów i demonstracja błędów przeznaczonych do późniejszej fazy SEC.

## 1. Wymagania

- Python 3.11 lub nowszy (testowano w środowisku Python z FastAPI i SQLAlchemy)
- Dostępny port `127.0.0.1:8000`
- Windows / Linux / macOS

## 2. Uruchomienie

### Linux / macOS

```bash
cd hr-leave-manager
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Windows (PowerShell)

```powershell
cd hr-leave-manager
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Przeglądarka: **http://127.0.0.1:8000/docs** — interaktywny Swagger UI.

Baza powstaje automatycznie w `instance/hr_leave.db`, a załączniki w `uploads/`. Oba katalogi są ignorowane przez Git (poza `.gitkeep`).

## 3. Przykładowy scenariusz demonstracyjny

W terminalu używając `curl`:

**Krok 1. Dodaj pracownika (dane fikcyjne):**

```bash
curl -s -X POST http://127.0.0.1:8000/employees \
  -H 'Content-Type: application/json' \
  -d '{"first_name":"Alicja","last_name":"Testowa","email":"alicja@example.test"}'
```

**Krok 2. Utwórz wniosek** (`employee_id` = identyfikator z kroku 1):

```bash
curl -s -X POST http://127.0.0.1:8000/leaves \
  -H 'Content-Type: application/json' \
  -d '{"employee_id":1,"leave_type":"VACATION","start_date":"2027-06-01","end_date":"2027-06-05","reason":"Urlop wypoczynkowy"}'
```

**Krok 3. Wyświetl wnioski:**

```bash
curl -s http://127.0.0.1:8000/leaves
```

**Krok 4. Zaakceptuj wniosek:**

```bash
curl -s -X PATCH http://127.0.0.1:8000/leaves/1/status \
  -H 'Content-Type: application/json' -d '{"status":"APPROVED"}'
```

**Krok 5. Wyślij załącznik** (używaj WYŁĄCZNIE fikcyjnego dokumentu PDF):

```bash
curl -s -X POST http://127.0.0.1:8000/leaves/1/attachments \
  -F 'file=@testowy-dokument.pdf;type=application/pdf'
```

**Krok 6. Pobierz dokument:**

```bash
curl --output pobrany.pdf http://127.0.0.1:8000/attachments/1
```

Alternatywnie wszystkie operacje wykonaj w `/docs` bez pisania komend.

## 4. API

| Metoda | Ścieżka | Opis |
|---|---|---|
| GET | `/health` | Sprawdzenie stanu aplikacji |
| POST | `/employees` | Utworzenie pracownika |
| GET | `/employees` | Lista pracowników |
| POST | `/leaves` | Utworzenie wniosku |
| GET | `/leaves` | Lista wniosków (opcjonalny `employee_id`) |
| GET | `/leaves/{leave_id}` | Szczegóły wniosku |
| PATCH | `/leaves/{leave_id}/status` | Zatwierdzenie/odrzucenie |
| POST | `/leaves/{leave_id}/attachments` | Dodanie załącznika |
| GET | `/attachments/{attachment_id}` | Pobranie załącznika |
| GET | `/attachments/raw?filename=...` | **NIEBEZPIECZNY** endpoint demonstracyjny do audytu Path Traversal |

Rodzaje nieobecności: `VACATION`, `SICK`, `OTHER`. Statusy: `PENDING`, `APPROVED`, `REJECTED` (po zatwierdzeniu/odrzuceniu nie można już zmienić decyzji w tym MVP).

## 5. Testy

```bash
python -m pytest -q
```

Testy funkcjonalne obejmują pracowników, walidację dat, statusy, przesyłanie i pobieranie plików oraz obsługę błędów. Trzy testy demonstracyjne celowo potwierdzają **istnienie** błędów zabezpieczeń (nie ich brak): przyjęcie fałszywego PDF, pobranie załącznika bez autoryzacji oraz Path Traversal odczytujący wyłącznie fikcyjny znacznik umieszczony przez test w katalogu tymczasowym.

**Uwaga:** `13 passed` oznacza zgodność ze specyfikacją laboratoryjną, **nie** bezpieczeństwo aplikacji.

## 6. Struktura

```text
hr-leave-manager/
├── app/
│   ├── __init__.py
│   ├── config.py           # Ścieżki i ustawienia środowiska
│   ├── database.py         # Połączenie SQLite / sesje SQLAlchemy
│   ├── main.py             # FastAPI + lifespan
│   ├── models.py           # Employee, LeaveRequest, Attachment
│   ├── schemas.py          # Modele żądań/odpowiedzi Pydantic
│   └── routes/
│       ├── employees.py
│       ├── leaves.py
│       └── attachments.py
├── tests/
│   ├── conftest.py
│   └── test_api.py
├── instance/.gitkeep
├── uploads/.gitkeep
├── requirements.txt
├── requirements-dev.txt
├── PHASE_1_REPORT.md
└── README.md
```

## 7. Obszary zarezerwowane na Fazę 2 (SEC)

1. Brak logowania, uwierzytelniania i autoryzacji (w tym IDOR w pobieraniu załączników i zmianach statusów).
2. Weryfikacja plików wyłącznie na podstawie rozszerzenia `.pdf`, bez limitu rozmiaru.
3. Endpoint `/attachments/raw` łączy zaufany katalog z niekontrolowaną ścieżką przekazaną przez klienta (Path Traversal).
4. Odpowiedzi API bez kontroli uprawnień ujawniają fikcyjne dane pracowników, wnioski i uzasadnienia (odpowiednik PII).
5. Brak mechanizmów bezpieczeństwa typowych dla produkcji (np. rate limiting, audit trail, kontrola antymalware).

**Faza 2:** audyt SAST (np. Semgrep), mapowanie na OWASP, weryfikacja wyłącznie na środowisku testowym, naprawy, testy regresji.

**Faza 3:** dopiero po SEC: bezpieczny Dockerfile, potok CI/CD, opis architektury chmurowej.

## 8. Ograniczenia i bezpieczeństwo

- Nie używaj prawdziwych danych osobowych ani informacji medycznych. Wszystkie dane mają być syntetyczne.
- Uruchamiaj tylko na `127.0.0.1`; nie korzystaj z `--host 0.0.0.0`.
- Nie implementowano aplikacji frontend — Swagger UI wystarcza dla scenariusza zaliczeniowego.
- SQLite to narzędzie lokalne na potrzeby MVP, nie wybrana produkcyjna baza danych.
- Nie umieszczaj obrazów, kontenerów ani tego repozytorium na produkcyjnym serwerze z prawdziwymi sekretami.

## Portal pracownika — rozszerzenie Fazy 1

Po uruchomieniu Uvicorn otwórz **http://127.0.0.1:8001/portal**. Interfejs pokazuje wnioski wybranego pracownika, umożliwia tworzenie fikcyjnych pracowników i wniosków oraz dodawanie plików testowych PDF. Swagger jest nadal dostępny pod `/docs`.

**To nie jest prawdziwy portal kadrowy:** wybór pracownika z listy nie stanowi logowania; brak autoryzacji, brak kontroli dostępu i słaba walidacja uploadu są celowo pozostawione do Fazy 2. Uruchamiaj wyłącznie lokalnie (`127.0.0.1`), nigdy z danymi prawdziwych pracowników.

### Trwałość danych

Domyślna baza jest zapisywana w pliku `instance/hr_leave.db` (katalog projektu); zamknięcie procesu HTTP jej nie usuwa. Plik może być inny, jeśli ustawiono zmienną `HR_DATABASE_URL`. Testy pytest używają odrębnej bazy w pamięci i nie powinny zostawiać rekordów w bazie produkcyjnej/laboratoryjnej. Baza i folder `uploads/` nie są dodawane do Git.

Sprawdzenie bieżącej ścieżki i liczby rekordów:

```bash
python - <<'PY'
from app.config import DATABASE_URL
from app.database import SessionLocal
from app.models import Employee, LeaveRequest
from sqlalchemy import select, func
print('Baza:', DATABASE_URL)
with SessionLocal() as db:
    print('Pracownicy:', db.scalar(select(func.count()).select_from(Employee)))
    print('Wnioski:', db.scalar(select(func.count()).select_from(LeaveRequest)))
PY
```

W razie problemu: sprawdź `echo "$HR_DATABASE_URL"`, czy aplikacja działa z tej samej kopii projektu oraz czy plik `instance/hr_leave.db` istnieje.
