# Phase 3 — CI/CD and logical network architecture

This academic deployment uses fictional HR data, GitHub Actions, GHCR, and one
Google Compute Engine (GCE) VM. The workflow is implemented in
[`ci.yml`](../../.github/workflows/ci.yml). Cloud resources are not provisioned by CI.

## 1. What happens when code changes?

```text
Pull request / push to main / manual validation
  ├── pytest
  └── Semgrep + pip-audit
          ↓ both jobs must pass
      Docker build (linux/amd64)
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
| `image` | Existing Dockerfile; Trivy scan; health, UID, write permissions and volume persistence checks | HIGH/CRITICAL image vulnerabilities, even without fixes, or any smoke-test failure block publishing |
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
new CI results. No GitHub run evidence is included until the workflow is pushed.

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
[remediation results](../security/TRIVY_REMEDIATION_RESULTS.md) for exact image
identity, dependency audit, tests and raw evidence. These are local results;
GitHub publication and deployment have not been performed.

## Database separation added for instructor feedback

The current deployment plan now includes **two separate database stores**: local
SQLite HR data in the app's persistent volume and a PostgreSQL service for
account identifiers, password hashes, roles and sessions. PostgreSQL is only
available on the Compose bridge network and does not publish port 5432.

- Compose manifest: [compose.yaml](../../compose.yaml).
- Technical design, migration, test and rollback: [SPLIT_DATABASES.md](SPLIT_DATABASES.md).
- CI image smoke now starts a disposable PostgreSQL and verifies that both
  databases survive an application container restart.
- The original `architecture.svg` was created for the earlier single-database
  design. Use the **current diagram below** as the canonical storage section
  until the broader GCE architecture drawing is updated.

```mermaid
flowchart LR
  browser[Browser] --> proxy[Reverse proxy HTTPS]
  proxy --> app[FastAPI - non-root container]
  app --> hr[(SQLite HR on named volume)]
  app --> auth[(PostgreSQL Auth on named volume)]
  app --> pdf[(PDF files on named volume)]
  subgraph Private Docker network
    app
    auth
  end
```

## 3. Logical network architecture

[Open the rendered architecture diagram](architecture.svg) to zoom or export it.

```mermaid
flowchart LR
    users[Authorized lab users] -->|HTTPS 443| fw[GCP VPC firewall]
    acme[Certificate authority / HTTP clients] -->|HTTP 80: ACME and redirect| fw
    operator[Authorized operator] -->|IAM and IAP tunnel| iap[GCP IAP]
    iap -->|TCP 22 from IAP range| fw
    subgraph gce [Custom VPC subnet: one GCE VM]
        fw --> proxy[Caddy HTTPS reverse proxy]
        fw --> ssh[SSH administration]
        proxy -->|HTTP: host loopback 8080| app[Rootless Docker: FastAPI]
        app -->|Filesystem access| disk[Persistent disk: SQLite and PDFs]
        client[Rootless Docker client] -->|Local daemon| app
    end
    ci[GitHub Actions runner] -->|HTTPS 443: push| registry[GHCR]
    client -->|HTTPS 443: pull by digest| registry
    operator -->|Offline backup then upload| backups[Restricted off-VM backup bucket]
    disk -.->|Consistent snapshot while app stopped| backups
```

The diagram describes logical trust boundaries and connections, not separate
machines for each box. Caddy and SSH run on the VM host. FastAPI runs in one
container with one Uvicorn worker. SQLite and PDFs use named volumes on the VM's
persistent disk. SQLite is an embedded file database: it has no listening port.

| Source → destination | Port/protocol | Purpose / restriction |
|---|---|---|
| Authorized student/instructor source CIDRs → VM | TCP 443 | HTTPS portal and API; restrict to agreed lab IP ranges |
| Internet → VM | TCP 80 | ACME HTTP challenge and HTTPS redirect only; no direct application proxy on HTTP |
| IAP `35.235.240.0/20` → VM | TCP 22 | IAM-controlled administrative tunnel; no public SSH rule |
| Caddy → host-published application port | `127.0.0.1:8080`, HTTP | Docker maps this loopback-only port to container port 8080 |
| Container → SQLite/uploads | Filesystem | Two writable named volumes; no public database or file-share service |
| Runner → GitHub/PyPI/Semgrep/Trivy databases/GHCR | HTTPS 443 | Source, dependencies, rules, vulnerability data, reports and images |
| VM → GHCR, updates, ACME, backup bucket | HTTPS 443 | Pull images, maintain host, issue certificates and upload backups |
| VM → configured DNS/time services | DNS / NTP | Name resolution and accurate time |

Use a custom VPC with firewall rules targeted only to this VM (for example via a
network tag), and deny other ingress. Check effective rules, including any broad
existing SSH or IPv6 rules. Do not add ingress for port 8080. Outbound access uses
the VM's external IP in this minimal design; Cloud NAT and a load balancer are not
required. Backups belong in a restricted bucket outside the VM, with a retention
policy and a tested restoration procedure. Retain the data disk when deleting or
recreating the VM. A Docker volume by itself is not a backup.

## 4. Manual GCE deployment runbook

### Prerequisites

Choose a GCP project, zone, small supported Linux **x86-64** VM, custom VPC/subnet,
reserved external IPv4 address, domain/subdomain and allowed lab source CIDRs.
Point the domain's A record at that address; do not add an AAAA record unless IPv6
is configured and filtered. Actual project/domain values are deployment inputs.

Enable IAP TCP forwarding and OS Login; grant the operator the necessary IAP tunnel
and OS Login permissions. Enable guest firewall rules consistent with the table.
Connect from an authenticated operator machine using:

```bash
gcloud compute ssh VM_NAME --project PROJECT_ID --zone ZONE --tunnel-through-iap
```

Install Docker rootless and Caddy from their official instructions. Use the
README's rootless setup and enable user lingering. Run Docker commands as the same
ordinary deployment user, without `sudo`; `docker info` must report `rootless`.
Ensure that user's Docker data root is on the retained persistent disk. Configure
named volume storage before the first deployment, not by moving an active database.
Enable Caddy and verify its service restarts after VM reboot.

For a private package, use a separate GitHub **classic PAT** with only
`read:packages` and an account allowed to read that package (authorize SSO if
required). Enter it interactively; do not place it in Git or a command argument:

```bash
read -r -p 'GitHub username: ' GHCR_USER
read -r -s -p 'Read-only GHCR token: ' GHCR_READ_TOKEN
printf '\n'
printf '%s' "$GHCR_READ_TOKEN" | docker login ghcr.io -u "$GHCR_USER" --password-stdin
unset GHCR_READ_TOKEN
```

Protect the deployment user's Docker credential file (or use a credential helper).
Rotate the token when access changes. The workflow's ephemeral `GITHUB_TOKEN` is
not a VM credential.

### HTTPS reverse proxy

Set `/etc/caddy/Caddyfile` to the following, replacing the example domain:

```caddyfile
hr.example.edu {
    reverse_proxy 127.0.0.1:8080
}
```

Validate and reload Caddy using its service commands. Caddy handles certificates
and redirects HTTP to HTTPS. Port 80 must be reachable for ACME HTTP validation;
restricted 443 can prevent TLS-ALPN validation, so retain HTTP validation support.
Only allow 443 from lab CIDRs, and leave 8080 closed externally. Do not use real
employee records or the published demo credentials in an Internet-accessible lab.

### First application start

Copy the digest reference from the successful publish job. Replace the example
below; never leave the placeholder digest in a command:

```bash
HR_IMAGE='ghcr.io/OWNER/REPOSITORY@sha256:REPLACE_WITH_PUBLISHED_DIGEST'
docker pull "$HR_IMAGE"
docker volume create hr-instance
docker volume create hr-uploads
docker run -d --name hr-leave-manager --restart unless-stopped \
  -p 127.0.0.1:8080:8080 \
  --mount type=volume,src=hr-instance,dst=/app/instance \
  --mount type=volume,src=hr-uploads,dst=/app/uploads \
  --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  --cap-drop ALL --security-opt no-new-privileges=true \
  -e HR_COOKIE_SECURE=true "$HR_IMAGE"
curl --fail http://127.0.0.1:8080/health
docker inspect --format '{{.State.Health.Status}}' hr-leave-manager
```

Wait for health to become `healthy`. Check `https://YOUR_DOMAIN/health` and
`/portal` from an allowed client, and verify an unauthorized source cannot reach
443 or 8080. New volumes have UID/GID 10001 from the image. Do not blindly chown
host storage to 10001 with rootless Docker; its user-namespace mapping differs.
For existing records, follow the README's stopped-source migration into new empty
volumes. No accounts are seeded by the image; account provisioning is a separate
operator step. Verify Secure/HttpOnly session cookies after login.

### Backup before replacement

Pull the new approved digest first. Record the current digest and stop the app to
prevent writes while backing up **both** data volumes:

```bash
OLD_IMAGE=$(docker inspect --format '{{.Config.Image}}' hr-leave-manager)
docker stop hr-leave-manager
BACKUP_FILE="$HOME/hr-backup-$(date -u +%Y%m%dT%H%M%SZ).tar.gz"
umask 077
docker run --rm --network none --read-only --user 0:0 \
  --mount type=volume,src=hr-instance,dst=/data/instance,readonly \
  --mount type=volume,src=hr-uploads,dst=/data/uploads,readonly \
  --entrypoint tar "$OLD_IMAGE" -C /data -czf - instance uploads > "$BACKUP_FILE"
tar -tzf "$BACKUP_FILE"
```

If backup or archive verification fails, restart the old container and investigate;
do not continue replacement. Copy the verified backup to the restricted off-VM
bucket using an authorized operator identity (`gcloud storage cp`), and record its
location, timestamp and old image digest. Do not grant public bucket access. The
temporary helper uses namespace root to read both mounted volumes; it has no
network access or writable data mounts.

### Replace, verify, and roll back

1. After a successful backup, rename the stopped container to
   `hr-leave-manager-previous`. Ensure that name is free; keep only the previous
   verified release after recording its digest and backup.
2. Set `HR_IMAGE` to the new approved digest and repeat the `docker run` command
   above using the same named volumes. Do not run both releases against SQLite.
3. Verify health, HTTPS, login, existing leave records, and an authorized PDF
   download. Check `docker logs --tail 100 hr-leave-manager` and Caddy errors.
4. For a startup regression with compatible data, stop/remove only the failed new
   container, rename the previous container back, and start it. Keep both volumes.
5. If the new application changed data/schema incompatibly, preserve its data for
   investigation and restore the matching backup into **new empty volumes** using
   a temporary namespace-root helper. Recreate the old image with those restored
   volumes and the same runtime restrictions. Never extract over active volumes.
6. Test restoration before relying on backups. After reboot, verify rootless
   Docker, the application, volume mounts and Caddy return successfully.

Monitor HTTPS `/health`, Docker health status, host disk capacity and backup age.
Docker's restart policy handles process exits, but an `unhealthy` status alone does
not restart the container. Investigate unhealthy status and alert the operator;
do not claim automatic recovery or high availability from this single-VM design.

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
