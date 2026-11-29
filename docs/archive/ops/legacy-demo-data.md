# ARCHIWUM — generator danych demonstracyjnych starej Fazy 3 (SQLite + PostgreSQL)

> **Dokument archiwalny.** Opisuje wcześniejszy generator dla SQLite HR + PostgreSQL Auth. **Nie uruchamiać opisanych tu skryptów resetu** na obecnym środowisku Keycloak/PostgreSQL. Aktualny generator: [dane demo](../../operations/keycloak-postgres-demo.md).


Ten zestaw jest przeznaczony wyłącznie do laboratorium na studia. **Nie jest automatycznie uruchamiany przy starcie kontenerów.** Zastąpienie danych to osobna, świadoma operacja wymagająca flag potwierdzających i backupu.

## Zakres nowego zestawu

| Zasób | Ilość | Miejsce |
|---|---:|---|
| Administrator | 1 konto | PostgreSQL Auth |
| Managerowie | 3 konta + 3 pracowników | PostgreSQL + SQLite |
| Pracownicy | 15 kont + 15 pracowników, po 5 na zespół | PostgreSQL + SQLite |
| Wnioski | 81: 33 oczekujące, 33 zatwierdzone, 15 odrzuconych | SQLite |
| Zwolnienia PDF | 30 syntetycznych załączników | SQLite (metadane) + volume uploads |
| Sesje | 0 po podmianie (logowanie od nowa) | PostgreSQL |

Zestaw zawiera terminy historyczne i przyszłe, trzy rodzaje wniosków `VACATION`, `SICK`, `OTHER`, role `ADMIN`, `MANAGER`, `EMPLOYEE`, przypisania do trzech zespołów i przykładowe decyzje. Przy stałym algorytmie dane są powtarzalne, a daty odnoszą się do dnia wygenerowania.

**Wspólne hasło wszystkich fikcyjnych kont:** `Demo-HR-2026!ChangeMe`.  
**Administrator:** `admin@example.test`.  
**Managerowie:** `manager.it@example.test`, `manager.hr@example.test`, `manager.ops@example.test`.  
Wszystkie pozostałe e-maile mają domenę `example.test`. Po wykonaniu operacji obecne hasła i wszystkie konta zostaną zastąpione nowym zestawem.

## Podmiana lokalnych danych — bezpieczna kolejność

Poniższe polecenia uruchom **w katalogu projektu na Twoim laptopie**. Upewnij się, że nowa wersja kodu została pobrana z `feature/phase-3-ops`.

1. **Zatrzymaj zapisy i zrób backup PostgreSQL poza wolumenami:**

```bash
docker compose stop hr-app
mkdir -p ../hr-demo-backups
backup="../hr-demo-backups/auth-before-demo-$(date +%Y%m%d-%H%M%S).dump"
docker compose exec -T auth-db pg_dump -U hr_auth -d hr_auth -Fc > "$backup"
test -s "$backup" && ls -lh "$backup"
```

Jeśli dump jest pusty lub komenda zgłosi błąd — **nie kontynuuj**. Użyj `docker compose ps`, aby potwierdzić, że baza `auth-db` nadal ma status healthy.

2. **Uruchom generator tylko raz:**

```bash
docker compose run --rm --no-deps hr-app \
  python -m scripts.reset_demo_dataset \
  --confirm REPLACE_DEMO_DATA \
  --postgres-backup-confirmed
```

Skrypt tworzy nową SQLite obok starej i nowe PDF-y, sprawdza integralność i zapisuje kopię oryginalnej bazy oraz archiwum dotychczasowych PDF w:

`/app/instance/demo-backups/<timestamp>-<id>/`

Następnie w transakcji zastępuje konta w PostgreSQL, podmienia bazę HR i dodaje 30 nowych załączników. Pozostałe stare PDF-y (niepowiązane z nowymi wnioskami) zostają usunięte z aktywnego katalogu po zapisaniu archiwum.

**Uwaga:** nie istnieje transakcja ACID wspólna dla PostgreSQL, SQLite i plików PDF. Jeżeli narzędzie przerwie pracę po zatwierdzeniu PostgreSQL, sprawdź komunikat i przywróć zestaw backupów — nie uruchamiaj ponownie w ciemno.

3. **Uruchom aplikację:**

```bash
docker compose up -d hr-app
docker compose ps
```

4. **Sprawdź ilości tabel:**

```bash
docker compose exec -T hr-app python - <<'PY'
from sqlalchemy import func, select
from app.database import AuthSessionLocal, SessionLocal
from app.models import Account, Attachment, Employee, LeaveRequest

with SessionLocal() as db:
    for model in (Employee, LeaveRequest, Attachment):
        print(model.__tablename__, db.scalar(select(func.count()).select_from(model)))
with AuthSessionLocal() as db:
    print("accounts", db.scalar(select(func.count()).select_from(Account)))
PY
```

Oczekiwane liczby: `employees 18`, `leave_requests 81`, `attachments 30`, `accounts 19`.

## Jak przetestować nową bazę

- Zaloguj się jako `admin@example.test`, otwórz Administrację i sprawdź pełną ewidencję.
- Zaloguj się na managera IT i sprawdź pięciu podwładnych; manager HR/OPS powinien mieć innych pracowników.
- Zaloguj się jako Anna, utwórz wniosek, sprawdź zakaz zatwierdzania i ograniczony dostęp.
- Sprawdź syntetyczne PDF-y w historycznych zwolnieniach i przy nadchodzących zgłoszeniach `SICK`.
- Uruchom ponownie `hr-app` bez kasowania wolumenów, sprawdź trwałość kont i wniosków.

## Backup i przywracanie

- **PostgreSQL:** dump `../hr-demo-backups/auth-before-demo-*.dump`, wykonany `pg_dump -Fc` przed operacją.
- **SQLite i PDF:** archiwum w `hr-instance/demo-backups/`, wykonane przed operacją.
- Przy awaryjnym rollbacku zatrzymaj `hr-app`, przywróć bazę HR i PDF-y z archiwum, a PostgreSQL przywróć z odpowiadającego mu dumpa przy pomocy `pg_restore`. Przywracaj **wszystkie trzy zasoby z tej samej migawki**, a nie pojedyncze tabele ze starych/nowszych wersji.
- Nie używaj `docker compose down -v`. Nie twórz i nie commituj do GitHub prawdziwych baz ani plików PDF.

**Uwaga:** poprzednia kopia lokalna `instance/hr_leave.db` na hoście nie jest automatycznie aktualizowana. Aplikacja Compose odczytuje dane z własnych nazwanych wolumenów.

## Stan po testach manualnych i aktualizacjach interfejsu

Liczby z tabeli (18 pracowników, 19 kont, 81 wniosków, 30 PDF) dotyczą stanu **tuż po wygenerowaniu** bazy. Prace testowe w portalu mogą dodawać konta, wnioski i wiele PDF do jednego zwolnienia; nie zakładaj niezmienności liczników. Nie nadpisuj aktualnej bazy tylko po to, by przywrócić początkowe liczby.

W aktualnej wersji Fazy 3 pojedynczy wniosek `SICK` może przechowywać wiele załączników. Właściciel i administrator mogą je usuwać wyłącznie do momentu rozpatrzenia wniosku (`PENDING`). Manager ma tylko dostęp do odczytu PDF i zatwierdzania/odrzucania wniosku. Każdy plik ma osobny limit 5 MiB.

Przy zmianach kodu (w tym wyglądu formularzy i komunikatów błędów) stosuj jedynie `docker compose build hr-app && docker compose up -d hr-app`, bez resetowania bazy i bez ponownej migracji kont. Aktualne kryteria testowe: [implementation-review-2026-11-18.md](implementation-review-2026-11-18.md).
