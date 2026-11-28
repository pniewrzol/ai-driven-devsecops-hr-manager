# Dane demonstracyjne Keycloak + PostgreSQL HR

Generator przygotowuje **19 kont**, **18 pracowników (3 managerów + 15 osób)**,
**81 wniosków** (33 oczekujące, 33 zatwierdzone, 15 odrzuconych) oraz
**30 syntetycznych PDF-ów**. Tworzy użytkowników w realmie `hr` i wiąże
ich UUID z rekordami `accounts` w PostgreSQL HR. Użytkownik administracyjny
`kc-admin` w realmie `master` pozostaje bez zmian.

## Bezpieczeństwo i wymagania

- **Tylko nowy testowy projekt Docker**: `hr-calendar-test`,
  `HR_DOMAIN=hr.localhost`, lokalne porty 80/443 i Caddy CA.
- **Baza HR, katalog uploads i realm hr muszą być puste**. Skrypt
  odmówi działania w innej sytuacji. Nie usuwa użytkowników, haseł ani wolumenów.
- Kontener aplikacji musi działać, a migracje Alembic być już wykonane.
- **NIE** uruchamiaj starszego `scripts/reset_demo_dataset.py` z wersji
  SQLite + PostgreSQL Auth.
- 19 różnych, silnych haseł powstaje losowo i zostaje zapisanych wyłącznie
  na lokalnym komputerze w `deploy/secrets/demo-credentials.csv`
  (uprawnienia `600`, katalog `700`, plik ignorowany przez Git).
  Nie przesyłaj pliku do repozytorium i nie używaj tych haseł poza laboratorium.
- W razie przerwania importu po dodaniu części użytkowników Keycloak
  **nie uruchamiaj narzędzia ponownie**: najpierw sprawdź stan obu baz.
  Skrypt nie usuwa automatycznie częściowo utworzonych kont.
- Wersja demonstracyjna, wyłącznie fikcyjne dane.

## Uruchomienie na Linux/EndeavourOS

Z katalogu `hr-manager-test`:

```bash
export COMPOSE_PROJECT_NAME=hr-calendar-test
git fetch origin
git pull --ff-only
docker compose build app
docker compose up -d --no-deps app
```

Skontroluj działanie usług i migracji (bez resetowania danych):

```bash
docker compose ps
docker compose exec app python -m alembic current
```

Jeśli nowa baza jest pusta i migracje nie były wykonane, zapoznaj się z
instrukcją `README.md`, w tym uprawnieniami do plików sekretów,
a następnie uruchom zwykłą `alembic upgrade head` **wyłącznie dla tej
nowej testowej bazy**.

Pierwsza kontrola (niczego nie zapisuje):

```bash
python scripts/provision-demo.py --check
```

Oczekiwane komunikaty: baza i katalog załączników są puste, realm `hr`
jest pusty, a preflight zakończył się pomyślnie. Dopiero wtedy uruchom:

```bash
python scripts/provision-demo.py --apply
```

Po sukcesie otwórz plik z danymi logowania lokalnie:

```bash
chmod 600 deploy/secrets/demo-credentials.csv
head -n 5 deploy/secrets/demo-credentials.csv
```

**Uwaga:** nie publikuj ani nie przesyłaj zawartości tego pliku.
Logowanie: **https://hr.localhost/portal**. Administrator HR:
`admin` (login jest częścią e-maila `admin@example.test`).
Manager IT: `manager.it`, pracownik Anna: `anna.kowalska`.
Każde konto ma oddzielne hasło zapisane w CSV.

Jeśli wcześniej utworzono administratora w bazie HR (nawet jeśli
nie udało się powiązać go z Keycloak), kontrola pustej bazy zablokuje
operację. Tego nie należy obchodzić przez kasowanie bazy.

## Weryfikacja

```bash
docker compose exec -T app python - <<'PY'
from sqlalchemy import func, select
from app.database import SessionLocal
from app.models import Account, Employee, LeaveRequest, Attachment
with SessionLocal() as db:
    for model in (Account, Employee, LeaveRequest, Attachment):
        print(model.__tablename__,
              db.scalar(select(func.count()).select_from(model)))
PY
```

Oczekiwane liczby: `accounts 19`, `employees 18`,
`leave_requests 81`, `attachments 30`.

Przetestuj trzy role, widoczność zespołów, dokumenty PDF, kalendarz
oraz filtrowanie, sortowanie i paginację. Nie używaj `down -v`.
