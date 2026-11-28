# Archived local verification evidence — 14 November 2026

> **Materiały historyczne.** Pliki w tym katalogu pokazują wyniki lokalnych testów z 14.11.2026, a nie bieżący stan kodu ani wdrożenie chmurowe. Obecne uruchomienia CI należy sprawdzać w GitHub Actions.


These files come from local validation, not GitHub Actions or a cloud deployment.

| File | Meaning |
|---|---|
| `semgrep.json` | Semgrep 1.185.0, agreed rule sets on `app/`; exit 0, no findings |
| `pip-audit.json` | pip-audit 2.10.1 against the frozen image dependencies; exit 0 |
| `requirements-resolved.txt` | `pip freeze` from the locally built Linux/amd64, Python 3.12 image |
| `trivy-summary.json` | Trivy 0.76.2 image metadata and all blocking findings, with long descriptions omitted; exit 1 |
| `negative-semgrep-finding.json` | Temporary `eval(user_input)` fixture outside the repository; exit 1 |
| `negative-pip-audit-finding.json` | Temporary `jinja2==2.11.3` requirement outside the repository; exit 1 |

The local image tag was `hr-leave-manager:phase3-check`. Application tests in
Linux/Python 3.12 returned `15 passed`; the container smoke test returned success
after checking an actual SQLite row and sentinel files across container
replacement. A missing Semgrep configuration returned exit 7. Actionlint 1.7.12,
shell syntax validation and Mermaid diagram rendering passed.

Temporary fixture paths in reports refer to the validation machine. They are not
application files. Vulnerability data and remotely maintained rules change over
time; rerun CI rather than treating these reports as permanent security clearance.

**Historical status only:** the original Bookworm-based image was blocked by Trivy. This report does not describe the later Wolfi image or current GitHub Actions checks. Current PR pipelines execute Semgrep, pip-audit, Trivy and smoke tests and retain current run-specific artifacts. Reference the particular PR commit and Actions run rather than concluding that today's image is blocked by this old scan. GCE deployment is still a separate manual task. See [Phase 3 runbook](../PHASE3_OPS.md).
