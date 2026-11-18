# Phase 3 — CI/CD and logical network architecture

This academic deployment uses fictional HR data, GitHub Actions, GHCR, and one
Google Compute Engine (GCE) VM. The workflow is implemented in
[`ci.yml`](../../.github/workflows/ci.yml). Cloud resources are not provisioned by CI. As of 18 November 2026 the split-database architecture has been tested locally, but the GCE deployment described below remains a **plan**, not evidence of a completed cloud deployment.

## 1. What happens when code changes?

```text
Pull request / push to main / manual validation
  ├── pytest
  └── Semgrep + pip-audit
          ↓ both jobs must pass
      Docker Compose syntax validation + Docker build (linux/amd64)
          ↓
      Trivy image scan → container smoke test
          ↓ only a push to main
      Publish the validated image to GHCR
          ↓ manual operator action
      Pull by digest on GCE → replace container → check health
```

GitHub Actions is the automation service. A workflow is its YAML recipe; jobs run
on temporary Linux runners, and steps are commands within a job. `needs` is the
gate: the image job cannot start until both prerequisite jobs succeed. CI means
checking changes automatically; this workflow provides continuous delivery by
publishing an image, while deployment remains manual.

| Job | Behavior | Failure policy |
|---|---|---|
| `tests` | Python 3.12, existing pytest suite, temporary data paths | Any failed test blocks image build |
| `security` | Semgrep security-audit + OWASP rules on `app/`; pip-audit on resolved production dependencies | Any Semgrep finding, scan error, or audited vulnerability blocks image build |
| `image` | Compose configuration validation; Docker build; Trivy scan; readiness/liveness, UID, write permissions and volume persistence checks | HIGH/CRITICAL image vulnerabilities, even without fixes, or any smoke-test failure block publishing |
| `publish` | Loads the validated image artifact and pushes to GHCR without rebuilding | Runs only after successful image validation on a `main` push |

Semgrep uses `--error --strict`; pip-audit and Trivy use failing exit codes.
There is no `continue-on-error` or automatic vulnerability suppression. If a
scanner, rule download, vulnerability database, or registry is unavailable, fix or
retry the run rather than bypassing the gate. LOW/MEDIUM image findings are outside
the current blocking threshold; source/dependency gates are stricter.

The security job resolves production requirements in a separate virtualenv, then
freezes them. The image job substitutes that exact list for `requirements.txt` in
its disposable checkout. Repository requirements and the Dockerfile are unchanged.
Scanner packages never enter the production image. Rule sets and vulnerability
databases remain live, so results can change even when code does not.

Reports are uploaded after failures and retained for 30 days. Resolved requirements
and compressed image transfer artifacts expire after one day. Artifact storage is
limited on GitHub Free: remove old runs/artifacts if needed. PRs, including fork
PRs, receive no publishing credentials. The publishing job alone has
`packages: write` and uses `GITHUB_TOKEN`; no PAT or cloud credentials are needed
in GitHub. External actions are pinned to commit SHAs; scanner versions are pinned
in the workflow. Review upstream releases before updating those pins.

## 2. Enable the workflow and collect evidence

1. Review the Phase 3 branch, push it, and open a PR targeting `main`. No publishing
   occurs from the branch. The Actions tab shows the tests, scanners and image job.
2. Ensure repository Actions are enabled and organizational policy allows the
   pinned actions. For private repositories, check the available Actions allowance.
3. If repository rules are available, require **Application tests**, **Source and
   dependency security gate**, and **Build, scan and smoke-test image** before merging.
4. After merging, a `main` push publishes
   `ghcr.io/<lowercase-owner>/<lowercase-repository>:<full-commit-sha>`.
   The publish job summary records the immutable registry digest. Use the digest
   for deployment; a tag can be reassigned.
5. GHCR packages are normally private initially. Keep the lab image private; allow
   the repository Actions access to the package if reusing an existing package.
6. `workflow_dispatch` is available for validation on a selected branch. Manual
   runs never publish, even when selecting `main`.

Use disposable branches/PRs for negative demonstrations, then close them and remove
the intentionally vulnerable changes. Do not merge test vulnerabilities into `main`.

| Demonstration | Expected evidence |
|---|---|
| Clean PR | Tests and both security gates pass; image builds and smoke test passes; publish is skipped |
| Add `app/ci_gate_demo.py` with a function calling `eval(user_input)` | Confirm a Semgrep rule actually reports it; security fails and image job is skipped |
| Temporarily add `jinja2==2.11.3` to production requirements | pip-audit reports known vulnerabilities and image job is skipped |
| Temporarily use a nonexistent Semgrep rule/config | Scanner fails; image build stays blocked |
| Disposable branch: deliberately exit 1 in the image scan step | Image job fails; no publish job runs (control-flow test, not vulnerability-detection evidence) |
| Smoke test | Logs confirm successful health, UID 10001, read-only source and data surviving container replacement |
| Merge clean PR | Successful publish; copy image tag and registry digest from job summary |

To demonstrate actual Trivy vulnerability detection, scan a deliberately vulnerable
test image separately on a disposable runner with the same Trivy flags. Do not
publish it as this application. Preserve its report and failing exit code.

Save run URLs, commit SHAs, report artifacts and screenshots in the instructor's
submission. A skipped image job after a failed source scan demonstrates the
instructor's required ordering. Do not describe the historical Phase 2 reports as
new CI results. GitHub Actions runs are now active for pull requests on the Phase 3 branch. Preserve exact run URLs and CI artifacts for the submitted revision; the old locally generated reports are not those CI results.

### Original Bookworm verification — 14 November 2026

- `actionlint` 1.7.12: workflow validation passed; YAML parsed and all external
  actions have full commit pins. `bash -n` and `git diff --check` passed.
- Existing application suite: **15 passed** in Linux/Python 3.12. One upstream
  Starlette/httpx deprecation warning was emitted; no tests failed.
- Docker `linux/amd64` build and the disposable container smoke test passed.
- Semgrep 1.185.0: **0 findings**, 17 application files scanned.
- pip-audit 2.10.1: **0 known vulnerabilities** in the built image's frozen Python
  dependencies (this excludes Debian OS packages).
- Negative fixtures outside the repository: Semgrep rejected `eval(user_input)`
  with exit 1; a missing rule configuration failed with exit 7; pip-audit rejected
  `jinja2==2.11.3` with exit 1.
- **Trivy 0.76.2 blocked the original Bookworm image** with exit 1: **100 HIGH and 2 CRITICAL
  package findings**, representing 32 distinct CVEs. The Debian 12.15 base scan
  listed no fixed versions for these findings. These are scanner results, not a
  claim that every finding is exploitable in this deployment. Examples include
  `CVE-2025-7458` in `libsqlite3-0` and `CVE-2023-45853` in `zlib1g`.

The original Bookworm image and the intermediate Trixie candidate failed the strict
image gate. The Dockerfile now uses a digest-pinned Wolfi base with Python 3.12 and
SQLite >=3.54.1. The final local Trivy 0.76.2 scan passed with **zero findings**,
including a separate all-severity scan. No ignore rules or severity changes were
added. The existing smoke test passed. See
[archived scan evidence](evidence/README.md) for exact image
identity, dependency audit, tests and raw evidence. These are local results;
This paragraph describes the **14 November local verification**, not the later GitHub Actions executions. Cloud deployment has not been performed.

## 3. Two-store architecture and logical network (current)

Instructor feedback was implemented by **separating HR business data from authentication**. SQLite HR runs as a file in the application's persistent `hr-instance` volume, PostgreSQL Auth runs as an independent `auth-db` service on the private Docker network, and PDFs are saved in `hr-uploads`. The Dockerfile supplies code and dependencies, **not a populated database**.

- Canonical configuration: [compose.yaml](../../compose.yaml).
- One-time migration and isolation: [SPLIT_DATABASES.md](SPLIT_DATABASES.md).
- Deterministic laboratory dataset: [FRESH_DEMO_DATA.md](FRESH_DEMO_DATA.md).
- Code review, tests and UI improvements: [REVIEW_2026-11-18.md](REVIEW_2026-11-18.md).

[Open the updated architecture SVG](architecture.svg) for the visual overview. The Mermaid diagram below is also maintained in text form.

```mermaid
flowchart LR
    users[Authorized lab browsers] -->|HTTPS 443| firewall[GCP VPC firewall]
    operator[Operator] -->|IAP SSH 22| firewall
    firewall --> proxy[Caddy reverse proxy on VM]
    proxy -->|localhost:8080| app[FastAPI non-root / Compose]
    subgraph private [Private Docker Compose bridge]
      app -->|SQLAlchemy HR| hr[(SQLite HR volume)]
      app -->|SQLAlchemy Auth port 5432 internal| postgres[(PostgreSQL Auth volume)]
      app -->|Restricted file access| pdf[(PDF uploads volume)]
    end
    ci[GitHub Actions] -->|Publish approved main build| ghcr[GHCR]
    ghcr -->|Digest pinned pull| app
    operator -->|Encrypted off-VM backups| backup[(Restricted backup storage)]
    hr -.-> backup
    postgres -.-> backup
    pdf -.-> backup
```

The diagram has **one GCE VM with two containers** and three named data volumes, not independent cloud database servers. Caddy and authorized SSH/IAP access live on the VM host. SQLite has no network listener. PostgreSQL listens on `5432` **within the Docker bridge only**; it is not published to the host or Internet.

| Source → destination | Port/protocol | Restriction |
|---|---|---|
| Authorized demo clients → VM | TCP 443 | HTTPS, allow only intended lab CIDRs |
| Certificate challenge → VM | TCP 80 | ACME HTTP validation / redirect; assess allowed access |
| IAP `35.235.240.0/20` → VM SSH | TCP 22 | IAM-controlled administration, no broad public SSH |
| Caddy → app on VM | HTTP loopback `127.0.0.1:8080` | Compose maps host port to container port 8080 |
| App → PostgreSQL Auth | TCP 5432 on private Docker bridge | No host `ports:` entry on `auth-db` |
| App → SQLite and uploads | Named volume mounts | No direct network exposure |
| CI / VM → GitHub, GHCR, updates, registries | Outbound HTTPS 443 | Images, scanners, updates |
| VM → external protected backup target | Encrypted transfer | All 3 stores + recovery procedure |

Use a dedicated VPC and firewall rules targeted to the VM, deny unneeded ingress, and verify IPv6 and effective defaults. Rootless Docker on GCE is **proposed**, while the developer laptop uses regular Docker Engine with a non-root application container. These are separate security controls and should not be confused.

## 4. Manual GCE deployment runbook (planned; not yet executed)

### Prerequisites

Create/select a GCP project, zone, supported Linux x86-64 VM, custom VPC/subnet, external IP, DNS record and restricted lab source CIDRs. Configure GCP IAM, OS Login and IAP tunneling:

```bash
gcloud compute ssh VM_NAME --project PROJECT_ID --zone ZONE --tunnel-through-iap
```

Install rootless Docker + Compose plugin under a non-privileged user and verify that `docker info` reports rootless; configure persistent volume storage **before** installing data. Install Caddy on the host. Follow official package instructions for the particular VM OS; those procedures are not provisioned by this repository.

Private GHCR images require an authorized token with package-read permissions; use `docker login ghcr.io` via stdin/credential helper, never commit a token into a Compose file.

### HTTPS reverse proxy

Example Caddy site (replace the domain with the actual lab host):

```caddyfile
hr.example.edu {
    reverse_proxy 127.0.0.1:8080
}
```

Configure host and VPC firewalls for 80/443, restrict access to authorized users, and use `HR_COOKIE_SECURE=true` when the portal is served over HTTPS. Do **not** expose the PostgreSQL port. If an HTTP `Origin` differs from the backend `Host`, test CSRF and proxy headers before claiming the deployment works end to end; do not bypass CSRF validation to accommodate the proxy.

### Deploy **both** services, not only the app

Publish an approved SHA-based image from `main` through the gated CI pipeline, and record its GHCR manifest digest. Copy `compose.yaml`, `.env.example` and any needed compatible runtime config to the VM. **Do not** copy demo credential files or real backups into Git. Configure a private `.env` file for PostgreSQL and the cookie setting.

An override file can pin the app to a previously scanned, published image without rebuilding it on the VM:

```yaml
# compose.gce.yaml (created on the VM, not committed secrets)
services:
  hr-app:
    image: ${HR_IMAGE:?Use an approved ghcr.io image digest}
    environment:
      HR_COOKIE_SECURE: "true"
```

```bash
# Use an existing, published digest from the successful main branch pipeline.
export HR_IMAGE='ghcr.io/OWNER/REPOSITORY@sha256:REPLACE_WITH_PUBLISHED_DIGEST'
docker compose -f compose.yaml -f compose.gce.yaml config -q
docker compose -f compose.yaml -f compose.gce.yaml pull hr-app auth-db
docker compose -f compose.yaml -f compose.gce.yaml up -d --no-build
docker compose -f compose.yaml -f compose.gce.yaml ps
curl --fail http://127.0.0.1:8080/health
```

The same Compose project starts `hr-app` **and** `auth-db`. Initial volumes are empty and **no users are seeded automatically**. In a disposable laboratory installation, run the explicit fake-data workflow in [FRESH_DEMO_DATA.md](FRESH_DEMO_DATA.md) after a backup, or import old data via [SPLIT_DATABASES.md](SPLIT_DATABASES.md). Never run both legacy and new processes against one SQLite file.

Verify HTTPS portal login, the `Secure` and `HttpOnly` cookie flags, CSRF, role isolation and PDF downloads. Check a deliberately unauthenticated request returns `401` and that external clients cannot reach `5432` or `8080`.

### Backup **all** stores before every update

Stop writes to the application before taking backups:

```bash
docker compose -f compose.yaml -f compose.gce.yaml stop hr-app
mkdir -p "$HOME/hr-backups"
umask 077
docker compose -f compose.yaml -f compose.gce.yaml exec -T auth-db \
  pg_dump -U hr_auth -d hr_auth -Fc > "$HOME/hr-backups/auth.dump"
test -s "$HOME/hr-backups/auth.dump"
```

Also export and verify the SQLite **`hr-instance`** named volume and **`hr-uploads`** PDF volume while the app is stopped (e.g. a rootless-Docker-compatible helper container that mounts both volumes read-only). Save both data exports alongside `auth.dump`, verify the archive contents and SQLite integrity, and transfer all artifacts to an access-controlled off-VM backup location. The exact host-volume names depend on the Compose project name.

**PostgreSQL's named volume is not an interchangeable SQL dump.** The backup procedure above uses `pg_dump -Fc`; a rollback must pair it with SQLite and PDFs from the same snapshot time. Test restoration separately before relying on any backup. If backups fail, do not update.

### Update and recovery

1. Pull the **new, validated digest**; record the current image digest for rollback.
2. With `hr-app` stopped and all backup artifacts validated, update `HR_IMAGE` in the VM environment or runbook and use `docker compose -f compose.yaml -f compose.gce.yaml up -d --no-build`.
3. Verify `docker compose ps`, `/health`, HTTPS login, employee/manager/admin visibility, PDF downloads and persisted records. Check both app and database logs.
4. If code is incompatible, pin the prior image and restart. **Do not automatically revert database files** unless required; when restoring data, stop all writers and restore the **matching SQLite, PostgreSQL and PDF artifacts together**.
5. Confirm the services recover after VM reboot. An `unhealthy` Docker status does not itself guarantee automatic repair; monitor health, logs and disk capacity.

This is a **manual design/runbook**, not proof that a GCE instance or cloud firewall currently exists. Future deliverables should include actual VPC firewall screenshots, a GHCR digest, HTTPS checks and verified backup/restore evidence.

## 5. AI assistance and review record

The user requested an explanation and an implementation plan based on the
instructor's screenshot, approved the plan, then requested implementation. The
following summarizes the agreed instructions (not a verbatim standalone prompt):

> Generate GitHub Actions for this FastAPI repository: run pytest, Semgrep and
> dependency security checks before Docker build; scan and smoke-test the built
> image; publish only approved main-branch images to GHCR. Design a single-GCE-VM
> network with HTTPS, rootless Docker, persistent SQLite/uploads, restricted
> administration, backups and manual deployment/rollback documentation.

Implementation review checks: source gates precede build; errors fail closed;
audited dependency versions reach the build; publication transfers the tested
image without rebuilding; PRs have no registry write access; live data is never
used by smoke tests; branch changes preserve the existing container files.
Instructor/student review and actual CI/cloud results must be added to the
submission after running them; this record does not assert they already occurred.

References:
- [GitHub: publishing Docker images](https://docs.github.com/en/actions/tutorials/publish-packages/publish-docker-images)
- [Semgrep CLI reference](https://semgrep.dev/docs/cli-reference)
- [pip-audit](https://github.com/pypa/pip-audit)
- [Trivy image scanning](https://trivy.dev/docs/latest/guide/target/container_image/)
- [Docker rootless mode](https://docs.docker.com/engine/security/rootless/)
- [GCP IAP TCP forwarding](https://cloud.google.com/iap/docs/using-tcp-forwarding)
- [Caddy automatic HTTPS](https://caddyserver.com/docs/automatic-https)

## Kontrola gotowości kontenerów (Faza 3)

Endpoint `/health` służy wyłącznie do badania żywotności procesu FastAPI. `/ready` wysyła proste, tylko do odczytu zapytania do tabel `employees` w SQLite i `accounts` w PostgreSQL i zwraca `200` tylko wtedy, gdy oba magazyny są dostępne; w przeciwnym razie `503` bez informacji o konfiguracji połączenia. Dockerfile używa `/ready` w HEALTHCHECK. Dodatkowy test CI na jednorazowym kontenerze zatrzymuje Auth PostgreSQL i wymaga `503` z `/ready` przy zachowanym `200` na `/health`. Nie należy stosować tego testu awarii do działającej instalacji użytkownika.

Aplikacja działa jako UID 10001 z read-only rootfs, `no-new-privileges`, bez capabilities i limitem 256 PID. PostgreSQL ma osobną sieć Compose bez publikacji `5432`. Zweryfikowane wymagania kodu i otwarte ryzyka są w [raporcie DevSecOps](DEVSECOPS_AUDIT_2026-11-18.md).
