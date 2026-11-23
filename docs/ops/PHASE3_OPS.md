# Operations guide — Keycloak local demonstration

Use the [README](../../README.md) for current Docker Desktop startup, TLS trust, user creation and reviewed HR identity linking. This guide covers operating and recovering that setup. It is for fictional university data, not a production-readiness guarantee.

## Architecture and access

Compose runs Caddy, FastAPI, HR PostgreSQL, Keycloak and a separate Keycloak PostgreSQL. Only Caddy publishes host ports; the local example binds them to loopback. The two databases use separate internal networks and volumes; PDFs remain in the `uploads` volume. Only local HR roles grant access. Keycloak stores passwords as salted hashes and the HR database stores issuer/subject links, not passwords.

Keycloak uses `/identity/` behind Caddy. The browser and app use the same exact HTTPS issuer and the app trusts Caddy's local root certificate. Caddy restricts the Keycloak admin routes to private addresses; for a VM, restrict operator access at the network boundary as well and verify the effective source addresses. Treat Docker and host administrators as trusted: containers on the same host are not a security boundary against them.

## Cutover from an older identity provider

1. Schedule a maintenance window and stop all writers. Record the old application image and configuration. Back up and verify the HR database and matching PDFs before changing anything. Protect old backups, including any legacy credentials.
2. Review the Alembic revisions and execute migrations as database owner. If legacy identity links exist, the identity migration requires `-x confirm_identity_link_reset=true` and clears them. The earlier credential-removal revision can also require its own explicit confirmation; inspect the revision before proceeding. Do not run multiple migrations concurrently.
3. Create enabled Keycloak users separately, issue temporary passwords and require changes. Passwords do not transfer from the old provider.
4. Review each mapping of HR account ID to Keycloak issuer and subject. Link existing accounts with the operator tool in the README. Never infer identity from matching email addresses or subject strings. An existing administrator can be relinked by account ID; first-admin bootstrap is only for a database without an administrator.
5. Verify IDs, employees, roles, manager relationships, leave records, PDF access, denied unlinked users, and local disabling. Keep the matching old backup, application and configuration for the rollback window. Restoring the old version also requires the old provider to remain usable.

For a legacy SQLite import, work from a verified offline snapshot and matching PDF copy. Migrate a **new empty** PostgreSQL database first, then use `scripts/migrate_sqlite_to_postgres.py` with its documented `--source`, `--uploads-dir` and `--confirm-offline` arguments. The import does not transfer passwords or identity links. Validate the imported records and files before cutover.

## Backups and recovery

Volumes persist through container replacement but are not backups. With writers stopped, back up **both databases and the matching PDFs** at the same point in time; record image digests, database major versions and configuration. For example, after setting a restrictive `umask` and choosing a protected backup directory:

```bash
umask 077
docker compose exec -T db pg_dump -U hr_owner -d hr -Fc > hr.dump
docker compose exec -T identity-db pg_dump -U keycloak -d keycloak -Fc > keycloak.dump
docker compose run --rm --no-deps app tar -cf - -C /app/uploads . > uploads.tar
```

Encrypt the backups and store them off-host with controlled access and a retention policy. Regularly restore both databases and trusted PDF archives into **new isolated volumes** using compatible database versions and the matching application configuration. Check user links, permissions and PDF contents. Never restore over live data. The disposable Compose smoke test exercises an isolated restore but does not replace an operator's recovery drill.

## Credentials, upgrades and monitoring

The local secret creation script sets host directory mode 700 and file mode 600. Verify actual container read access for your Docker environment; Compose file-backed secrets and process environments are visible to sufficiently privileged host administrators. Do not commit secrets or put them in images. Keep and protect Caddy's private CA data; distribute only the public root certificate for local trust.

Database initialization settings apply only to new volumes. Changing a password file alone does not update a PostgreSQL role. Plan rotations, change the credential in its service using a protected administrative method, update the corresponding file, restart affected clients and verify access. Coordinate Keycloak API client secret rotation with its protected runtime file. Establish a separate operator administrator before retiring bootstrap credentials; the local setup script currently expects bootstrap access when configuring the client.

Review Keycloak and database upgrade guidance, back up first, pin and scan every runtime image, and rehearse upgrades and restores. Keep the CI security gates enabled and resolve current findings before deployment. Monitor backup age, disk space, service health, certificate expiry and errors. A health check alone does not prove that login or HR access works.

For a later VM, use controlled DNS and a publicly trusted certificate with a separate VM configuration, restrict access to authorized users and operators, and verify TLS, permissions and backups. The local CA and loopback settings are not a VM deployment recipe. SMTP is needed for emailed password resets; without it an administrator resets passwords in Keycloak. MFA requires explicit configuration. One host is not highly available and cannot protect its data from a compromised host.
