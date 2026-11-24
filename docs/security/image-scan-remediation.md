# Deployment image security gate

The image scan failed on commit `504b10b` because CI pulled the vulnerable
PostgreSQL, Keycloak and Caddy images directly. The application image passed.
Both PostgreSQL services use the same image, so the two database reports
contain identical findings. [GitHub Actions run](https://github.com/pniewrzol/ai-driven-devsecops-hr-manager/actions/runs/45484289787)

| Deployment image | HIGH + CRITICAL in supplied amd64 report | Updated amd64 | Updated arm64 |
| --- | ---: | ---: | ---: |
| Application | 0 | 0 | 0 |
| PostgreSQL 16 (each database) | 27 | 0 | 0 |
| Keycloak | 36 | 0 | 0 |
| Caddy | 2 | 0 | 0 |

Local verification used Trivy 0.76.2 and its 2026-11-24 19:04 UTC vulnerability
database. The gate includes unfixed findings. Each CI run rebuilds the images,
scans them and saves the JSON reports, including the two database service reports.

## What changed

- Both databases use the same PostgreSQL 16 Alpine recipe. It installs the
  Alpine security updates and rebuilds the upstream `gosu` with Go 1.26.10.
- Keycloak uses the official 26.8.2 application distribution on Wolfi
  OpenJDK 21. Its runtime includes the eMudhra certificate blocklist, verified
  against the vendor workaround. The Guava replacement is checksum-verified
  and retains the filename referenced by Quarkus. Provisioning assigns the
  built-in `kc-admin-api` scope to `hr-api` so its service account can call
  the Admin REST API with its existing read-only user role.
  [Keycloak upgrade guide](https://www.keycloak.org/docs/26.8.2/upgrading/)
  · [Java certificate blocklist](https://docs.azul.com/core/emudhra-workaround)
- Caddy 2.11.9 retains its standard modules, including the internal CA. The
  build pins a Smallstep certificates commit that uses the patched JOSE v4
  dependency, plus `golang.org/x/net` v0.63.0. Review the Smallstep pin
  when updating Caddy.

## Functional verification

The disposable Compose test passed on amd64 and arm64. It recreated both
PostgreSQL services and restored the HR records, identity links and a matching
PDF into a fresh project. Chromium login, refresh, logout and PDF access also
passed after restoring a test user's Keycloak 26.7.2 database and upgrading it
to 26.8.2. A separate Caddy test renewed a short-lived leaf certificate under
the existing trusted root.

## Repeat the image gate locally

From the repository root, with Docker Compose and Trivy installed, run

```sh
(
  set -eu
  docker compose --env-file .env.example build --pull --no-cache app db keycloak caddy
  images=$(docker compose --env-file .env.example config --images)
  status=0
  for image in $(printf '%s\n' "$images" | sort -u); do
    trivy image --image-src docker --scanners vuln --severity HIGH,CRITICAL \
      --exit-code 1 "$image" || status=1
  done
  exit "$status"
)
```

The commands use the host architecture. CI uses Linux amd64, installs the
audited Python versions and scans the images built in that job. A later package
or advisory database update can change the result.

Before upgrading an existing installation, stop writes and back up both
databases, the matching uploads, and configuration. Keycloak can migrate its
database on startup. The local startup script builds all four images and
configures the API client on both new and existing realms.
[Backup and restore procedure](../ops/PHASE3_OPS.md)
