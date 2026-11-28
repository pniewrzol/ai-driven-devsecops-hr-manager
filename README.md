# HR Leave Manager

A small HR portal for a university demo using **fictional data only**. It runs locally with Docker Desktop. No Google account, Google Cloud project, Kubernetes, or paid cloud service is required.

> **Existing data:** The steps below are for a new local installation. If you already have HR data, do not delete volumes or run the identity migration until you have stopped writes and backed up the HR database, PDFs, and matching application configuration. The migration clears old identity links; users must be linked again after review. See [Existing HR data](#existing-hr-data-and-rollback).
>
> **Verification (2026-11-24).** This deployment is for local demos. Local Trivy scans found zero HIGH or CRITICAL vulnerabilities in the four deployment images on Linux amd64 and arm64. CI repeats the scan on each build. See the [image scan results](docs/security/image-scan-remediation.md) and the [operations guide](docs/ops/PHASE3_OPS.md).
>
> **Keycloak upgrade:** The current Compose configuration uses Keycloak 26.8.2. Before starting it with an existing Keycloak database, back up that database and the matching previous image and configuration, and test restoration. An upgrade can migrate the database; reverting the image alone may not work. See the [image scan remediation notes](docs/security/image-scan-remediation.md).

## How it works

| Service | Job | Persistent data |
| --- | --- | --- |
| `caddy` | HTTPS front door; forwards requests to the app or Keycloak. | Local certificate data and configuration. |
| `app` | FastAPI HR portal and API; checks tokens and local HR permissions. | PDF files in the `uploads` volume. |
| `db` | HR PostgreSQL database. | Accounts, employees, roles, leave records and identity links in `db_data`. No user passwords. |
| `keycloak` | Login service; displays the sign-in page and checks passwords. | Uses the separate Keycloak database. |
| `identity-db` | Keycloak PostgreSQL database. | Keycloak users, salted password hashes and configuration in `keycloak_db_data`. |

```mermaid
flowchart LR
    Browser -->|HTTPS| Caddy
    Caddy -->|portal and API| App[FastAPI app]
    Caddy -->|/identity/| Keycloak
    App -->|HR records| HR[(HR PostgreSQL)]
    App -->|PDFs| PDFs[(uploads volume)]
    App -->|check access token| Caddy
    Keycloak -->|login data| IdentityDB[(Keycloak PostgreSQL)]
```

A user enters their password on Keycloak's page. The browser receives a short-lived access token and sends it with protected HR and PDF requests. The app checks the token with Keycloak, then finds the linked active HR account and checks its local role. **A Keycloak login alone does not grant HR access.**

Only Caddy publishes ports on the host. For the local configuration, those ports listen on loopback. The other services communicate over Docker networks. The application image built by [Dockerfile](Dockerfile) runs as a non-root user.

## Before you start

You need:

- Docker Desktop installed and running, with Docker Compose available.
- A terminal, OpenSSL, and access to this project folder.
- Local ports **80 and 443** available for Caddy.
- Permission to trust a local certificate on your computer.

Open a terminal in the project folder and check Docker:

```bash
cd /path/to/ai-driven-devsecops-hr-manager
docker compose version
docker info
```

These instructions use the default domain `hr.localhost`, default secret paths and HTTPS port 443. If you change them, review the Compose configuration, exact Keycloak URLs, and all commands accordingly. The supplied local startup scripts create secrets at the default paths.

## Start a fresh local installation

### 1. Prepare configuration

If you **do not already have** a `.env` file, copy the example:

```bash
cp .env.example .env
```

If `.env` already exists, keep it and compare it with [.env.example](.env.example). In particular, make sure it has the Keycloak settings, `HR_DOMAIN=hr.localhost`, and the loopback bindings `HR_HTTP_BIND=127.0.0.1` and `HR_HTTPS_BIND=127.0.0.1`. An old Google-era `.env` is not the configuration for this setup.

`.env` holds public settings and **paths** to secret files. Do not put passwords in it.

### 2. Create secrets and start the services

```bash
sh scripts/local-compose-up.sh
```

The script creates random local secrets if they are missing, starts Caddy, copies its local CA certificate, builds the app image, starts both databases and Keycloak, configures the Keycloak API client, and recreates the app container so it mounts the current certificate. It checks that the app can open the certificate. Existing secret files and persistent data are kept. The first run can take several minutes.

The realm is imported when Keycloak initializes a new database. Changing the realm template later does not automatically replace configuration in an existing Keycloak database. The setup script also uses the bootstrap administrator to configure the API client; retain access to an operator administrator and plan that credential's removal or rotation before using the system beyond a local demo.

### 3. Trust the local HTTPS certificate

The script copies Caddy's local root certificate to `deploy/local-ca/root.crt`. Trust this certificate in your operating system or browser. For example, on macOS, open the file in **Keychain Access**, add it to an appropriate keychain, and set it to trust the certificate; follow your organization's policy. Firefox may use its own certificate store.

Only trust the certificate generated by your own local installation. Protect Caddy's private CA data in its Docker volume. Do not disable TLS verification.

`hr.localhost` should resolve to `127.0.0.1` on the host. If it does not, add this entry to your system hosts file using your normal administrator procedure:

```text
127.0.0.1 hr.localhost
```

Inside Docker, a network alias sends the same hostname to Caddy. Thus the browser and app use the same issuer URL: `https://hr.localhost/identity/realms/hr`.

### 4. Create the HR database tables

The app does not run database migrations automatically. For a **new, empty local HR database**, run this once after starting the services:

```bash
docker compose run --rm --no-deps \
  -v "$(pwd)/deploy/secrets/hr-db-owner-password:/run/secrets/migration_password:ro" \
  -e HR_DATABASE_USER=hr_owner \
  -e HR_DATABASE_PASSWORD_FILE=/run/secrets/migration_password \
  app alembic upgrade head
```

This uses the database owner password from a file in a temporary container. The command assumes the default secret path. If you configured another path, use the correct absolute path instead.

### 5. Create a Keycloak user

1. Open `https://hr.localhost/identity/admin/` from the local computer. The Caddy configuration restricts the administration paths to private operator access. Do not expose this route publicly.
2. Sign in to the `master` realm with the bootstrap administrator username from `.env` (`kc-admin` by default). Its generated password is in `deploy/secrets/keycloak-bootstrap-admin-password`. Open the protected file locally to retrieve it; do not paste it into tickets, chat, or source files.
3. Select the `hr` realm. Create an **enabled fictional user**. Set a temporary password in the user's credentials and require a password change. Use the password policy shown by Keycloak.
4. Copy the user's Keycloak **ID** (also called its subject) from the user details. You will use it in the next step.

Keycloak stores the login password; the HR app never asks for it. The demo has no SMTP configuration, so an administrator must reset a forgotten password in Keycloak. MFA is optional and must be configured separately.

### 6. Link the first HR administrator

A Keycloak user cannot open HR data until it is linked to an HR account. For a **new empty HR database with no administrator**, replace the example email and `KEYCLOAK_USER_ID` below with the reviewed fictional administrator's details:

```bash
docker compose exec app python create-account.py bootstrap-admin \
  --email admin@example.test \
  --issuer https://hr.localhost/identity/realms/hr \
  --subject KEYCLOAK_USER_ID
```

The command checks that the Keycloak user exists and is enabled. It creates the first local HR administrator; it does not set or read the user's password.

If an HR administrator already exists, **do not create another as a shortcut**. Review the existing numeric HR account ID and use the operator link command instead:

```bash
docker compose exec app python create-account.py link \
  --account-id ACCOUNT_ID \
  --issuer https://hr.localhost/identity/realms/hr \
  --subject KEYCLOAK_USER_ID
```

Replace both placeholders. Never link accounts automatically by matching an email address or an old Google UID. An HR administrator can subsequently manage accounts through the application API; HR roles always come from the HR database.

### 7. Open and check the portal

Open **https://hr.localhost/portal**, select sign in, and use the fictional Keycloak user. You should return to the portal as the linked HR administrator. API documentation is at `https://hr.localhost/docs`.

Check the containers and, if needed, their recent logs:

```bash
docker compose ps
docker compose logs --tail=50
```

If login works but access is denied, check the reviewed identity link and whether the HR account is active. If the provider is unavailable, protected access fails closed. Local account disabling takes effect on the next request.

## Passwords and secret files

`scripts/create-local-secrets.sh` creates these files under `deploy/secrets/` using random values. It sets the directory to mode `700` and the files to `600` on the host.

| File | Purpose |
| --- | --- |
| `hr-db-owner-password` | HR database owner; used for migrations. |
| `hr-db-app-password` | HR application's database connection. |
| `keycloak-db-password` | Keycloak's database connection. |
| `keycloak-bootstrap-admin-password` | Temporary initial Keycloak administrator password. |
| `keycloak-api-client-secret` | Confidential API client used by the app to check tokens and look up users. |

Keep these files out of Git, images, messages and logs. Local Compose secrets are files mounted into containers; they are not a shield against host or Docker administrators. The Keycloak startup wrapper passes some values to Keycloak through its process environment. The public browser client never receives the confidential API secret.

Database initialization passwords apply only when a database volume is first initialized. Replacing a secret file alone does **not** change an existing database password. Rotate credentials in the relevant service and update the protected file together; test access before removing the old credential. Keep the Keycloak bootstrap administrator temporary and plan a separate operator administrator before removing it; the current local setup script expects the bootstrap credentials when configuring the client.

## Stop and restart

Stop the containers without deleting data:

```bash
docker compose stop
```

Start the existing containers again:

```bash
docker compose start
```

Docker volumes keep database records, PDFs and certificate data across container restarts. **Volumes are not backups.** Do not run `docker compose down -v` unless you intentionally want to delete this project's volumes and have verified that its data is disposable or safely backed up.

## Existing HR data and rollback

For a cutover, schedule a maintenance window and stop all writers. Take and verify protected backups of the HR database and its matching PDFs, and record the matching old application image and configuration. Also back up the Keycloak database once it contains useful identities. Test restoration into isolated volumes.

The issuer-and-subject migration clears old identity links after explicit confirmation. Google IDs and Keycloak subjects are different namespaces: a matching string or email does not prove identity. Create Keycloak users separately, issue new temporary passwords, and have an operator review each HR account ID and Keycloak subject before linking. No Google passwords can be transferred by this application.

Rollback to the old identity system requires restoring the protected pre-cutover HR database and PDFs with the matching old release and configuration, and requires the old identity provider to remain usable. A database or PDF volume by itself is not a complete backup.

## Testing and deployment limits

For local checks, the JavaScript portal tests run with `node --test tests/test_portal.cjs`. The Python tests need the dependencies in `requirements-dev.txt` and an appropriate Python environment. `scripts/ci-smoke.sh` uses disposable Compose projects to check persistence and isolated restoration; do not point test tooling at real data.

Scan the pinned application, Caddy, Keycloak and PostgreSQL images and resolve findings before any deployment. Full browser login, logout and token revocation behavior must be tested against the selected Keycloak version. Review CI results and test the complete local deployment before relying on it.

A future single-VM deployment needs controlled DNS, publicly trusted HTTPS, protected credentials, restricted operator access, backups, patching and image scans. The local CA and loopback configuration are for Docker Desktop. Five containers on one host do not protect data from a compromised host or its administrators.
