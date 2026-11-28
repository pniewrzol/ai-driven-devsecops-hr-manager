# Phase 3 — Separate Authentication PostgreSQL and HR SQLite

> **Dokument archiwalny.** Opisuje wcześniejszy podział na SQLite HR i PostgreSQL Auth, sprzed migracji do Keycloak. Podane polecenia są nieaktualne i nie powinny być wykonywane na bieżących bazach. Aktualny opis w języku polskim: [README](../../README.md) i [instrukcja obsługi](PHASE3_OPS.md).


## Decision based on instructor feedback

> move username and password to a separate database  
> application database should be in the dockerfile

**Interpretation:** Store employee/leave/attachment metadata in the application SQLite database **inside the app container's persistent volume**, not baked into a Docker image. Store accounts, PBKDF2 password hashes and login sessions in an independent PostgreSQL container. The Dockerfile defines the program, drivers and empty writable directories; Compose creates the independent database service.

The databases use separate credentials/connections. **Do not put a populated `.db` or PostgreSQL cluster into the image.** Data persistence is handled by three named Docker volumes.

```mermaid
flowchart TD
    B[Browser / HR portal] -->|localhost / HTTPS via reverse proxy| A[FastAPI non-root container]
    A -->|SQLAlchemy HR engine| H[(SQLite hr_leave.db\nhr-instance volume)]
    A -->|SQLAlchemy Auth engine| P[(PostgreSQL hr_auth\nauth-db-data volume)]
    A -->|Controlled PDF access| F[(uploads volume)]
    H --- HR[employees, leave_requests, attachments]
    P --- AU[accounts, login_sessions]
```

A single Docker network connects containers; PostgreSQL does **not** publish port 5432. Only the web app publishes HTTP on host loopback, intended for a local reverse proxy.

## Structure

| Database | Tables | Persistence |
|---|---|---|
| HR SQLite | `employees`, `leave_requests`, `attachments` | `hr-instance:/app/instance` |
| PostgreSQL Auth | `accounts`, `login_sessions` | `auth-db-data:/var/lib/postgresql/data` (Postgres 17) |
| Filesystem | PDF content, UUID names | `hr-uploads:/app/uploads` |

`employee.manager_account_id` in HR and `account.employee_id` in Auth are **integer identifiers across stores**, not SQL foreign keys. Checks occur in `app/access.py`, `app/routes/management.py`, etc. A deployment backup must include **both databases plus uploads at a consistent point in time**.

## 1. Start a fresh demonstration

Run in the repository root on the current `feature/phase-3-ops` branch. These steps apply to a **first-time** split-store install, not an already migrated system:

```bash
cp .env.example .env
docker compose build
docker compose up -d
docker compose ps
curl -f http://127.0.0.1:8080/health
```

The sample PostgreSQL password is deliberately fictional for academic use. Change it for non-disposable deployments. Because it is interpolated into a connection URL, keep the value alphanumeric or URL-encode special characters.

The new deployment starts with **empty tables**. Optionally create demo data:

```bash
docker compose exec hr-app python seed_demo.py --db /app/instance/hr_leave.db --uploads /app/uploads
```

The seeder creates six accounts (two managers, four employees), example requests and synthetic PDF files. Login uses the credentials documented in `README.md`. Existing records are not intentionally deleted.

Verify table boundaries:

```bash
docker compose exec hr-app python -c "from sqlalchemy import inspect; from app.database import engine,auth_engine; print('HR:',inspect(engine).get_table_names()); print('Auth:',inspect(auth_engine).get_table_names())"
docker compose exec auth-db psql -U hr_auth -d hr_auth -c '\\dt'
```

You should **not** see `accounts` or `login_sessions` in HR SQLite, nor `employees` in Auth PostgreSQL.

## 2. Migrate an existing Phase 2 SQLite database

**Do not copy a legacy SQLite directly and start the new app.** It contains `accounts` and `login_sessions` and must be converted first. The app will refuse to start with legacy tables to avoid silent partial migration.

1. Stop the old app (Uvicorn and Docker). Back up `instance/hr_leave.db` and `uploads/` outside this repository.
2. Configure `.env`; start **only PostgreSQL**:

   ```bash
   cp .env.example .env
   docker compose build hr-app
   docker compose up -d auth-db
   ```

3. Copy the existing HR SQLite and PDF directory to **new empty** Compose volumes (not to a build layer):

   ```bash
   docker compose run --rm --no-deps --user 10001:10001 \
     -v "$PWD/instance:/source-instance:ro" \
     -v "$PWD/uploads:/source-uploads:ro" \
     --entrypoint /bin/sh hr-app -c \
     'set -e
      cp /source-instance/hr_leave.db /app/instance/hr_leave.db
      cp -R /source-uploads/. /app/uploads/
      ls -lh /app/instance/hr_leave.db'
   ```

   Run only when the volumes are **empty**. The non-root application user already owns the volume mount points. The old `cp -a` with `chown` could fail with `Permission denied`; the commands above were verified during the November local migration.

4. Run the offline migrator **before starting hr-app**:

   ```bash
   docker compose run --rm --no-deps hr-app \
     python -m scripts.migrate_auth_db --db /app/instance/hr_leave.db
   ```

   The script takes a SQLite backup in the HR volume, copies HR tables to a new schema, imports credentials into PostgreSQL preserving `Account.id`, then atomically replaces the old HR SQLite. Existing sessions are intentionally invalidated. **No plaintext passwords are required**, and assignments to managers retain their IDs.

5. Start the app and verify login with the existing demo credentials:

   ```bash
   docker compose up -d
   docker compose ps
   docker compose logs --tail=80 hr-app
   ```

**Rollback:** stop services, restore the pre-migration HR SQLite backup **and the matching PostgreSQL Auth backup/snapshot** (or remove a disposable Auth volume), and use the old application image/commit. Do not combine snapshots taken at unrelated times. The script never purges your original backup.

## 3. Test without changing local production-like data

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
bash scripts/ci-smoke.sh hr-leave-manager:split-auth
```

The smoke script creates disposable volumes, a disposable PostgreSQL container and Docker network. It confirms that Auth tables exist only in PostgreSQL, HR tables only in SQLite, app UID is 10001 and data in both databases persist after container replacement. GitHub Actions also runs the same smoke script before publishing an image.

For local Python tests, `AUTH_DATABASE_URL` can point to a **different** SQLite file. In Compose and CI container smoke, it points to PostgreSQL.

## 4. Limitations and operational checklist

- Cross-database references have **no automatic relational foreign key enforcement**. Keep consistency checks and test deleted/reassigned accounts.
- A credential import and HR file replacement are not a single distributed ACID transaction. Run migration offline with backups; the importer is repeatable when target records match. Never migrate while the old app is writing data.
- Existing sessions are deliberately invalidated. Password hashes and IDs are preserved.
- PostgreSQL is reachable only on the Compose bridge, not by a host port; never expose it directly.
- Volumes survive `docker compose down`, but **not** `docker compose down -v`.
- A named volume is not a backup; back up both DBs and PDF files.
- Sample `.env` is laboratory-only. In a real deployment use an external secret manager or Docker secrets and HTTPS.
- Faza 3 cloud deployment, reverse proxy, WAF and network diagram must reflect this two-store architecture.

## Post-migration note (18 November 2026)

The student has completed the local split-store migration, loaded the synthetic 18-employee/19-account/81-request/30-PDF dataset, and performed manual role and document tests. New test records can change those counts.

**Subsequent code updates must not re-run** the one-time import, migrator or destructive dataset generator. Update only the app image (`docker compose build hr-app && docker compose up -d hr-app`) and retain all three named volumes. See [REVIEW_2026-11-18.md](REVIEW_2026-11-18.md) for regression and audit details.
