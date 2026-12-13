# Remote QA

## Frontend Playwright suite

[QA - Remote Acceptance Tests](../../.github/workflows/remote-frontend-e2e.yml) implements the [16-scenario frontend plan](remote-frontend-e2e-plan.md). Once the workflow is on the default branch, open **Actions → QA - Remote Acceptance Tests → Run workflow** and supply the deployed build identifier. Use the `QA_CREDENTIALS_JSON` secret described below.

- **Smoke** checks deployed health, the portal and favicon, Keycloak discovery and restricted endpoints, roles, team assignments, sessions, dashboard, filtering and the calendar without HR writes.
- **Functional** adds request submission and decisions, PDF journeys, calendar states and role enforcement. **Full** adds the cross-year balance, real session expiry and the E08 regression that creates a fictional employee and verifies the directory updates immediately. Select **confirm_writes** for either write mode. Requests and some attachments persist. Full also leaves a fictional employee record for each selected browser.
- **Both** runs smoke in Chromium and Firefox before starting writes. The workflow uses one worker and serializes runs on main.
- **Video** defaults to failures only. Choose **all** for a demonstration or **off** to disable recording. Login takes place outside the recorded context. The HTML report labels missing recordings when Keycloak SSO cannot restore the session in a recording context.

Download the `remote-frontend-e2e-…` artifact within seven days. It contains the HTML report and its video and screenshot attachments, JUnit XML, the execution summary, build metadata and the write ledger when the run makes changes. Reports identify blocked fixtures separately from observed outcomes. Open the extracted HTML report with Playwright:

```bash
npx playwright show-report /path/to/extracted/playwright-report/remote-ui
```

For a local smoke run with Node.js 24 and the supplied QA JSON:

```bash
npm ci
npx playwright install chromium
QA_CREDENTIALS_FILE=/path/to/qa-credentials.json \
QA_TOTP_SECRETS_FILE=/path/to/qa-authenticators.json npm run test:remote-ui
```

Local write runs also require `pdftotext` from Poppler. After confirming the backup and accepting lasting demo records, set `QA_SUITE=functional` or `QA_SUITE=full` and `QA_CONFIRM_WRITES=REMOTE_DEMO_ONLY`. If a write fails, reconcile the marker and IDs in `qa-results/remote-ui/created-resources.jsonl` before rerunning.

## GitHub Actions credentials

Add the external credential and authenticator files as `QA_CREDENTIALS_JSON` and `QA_TOTP_SECRETS_JSON` in **Settings → Environments → remote-qa** (environment secrets; restrict deployment branches to main and configure required reviewers where available). Enroll a dedicated authenticator for each of the six QA identities. The authenticator JSON contains the deployed `origin` and a `secrets` object mapping each QA alias to its Base32 enrollment secret. Keep this file in the test secret store with access limited to QA operators. Use test identities for automated sign-in.

```bash
gh secret set QA_CREDENTIALS_JSON --env remote-qa < /path/to/qa-credentials.json
gh secret set QA_TOTP_SECRETS_JSON --env remote-qa < /path/to/qa-authenticators.json
```

The job runs only on main. Before enabling it, configure the environment restriction in GitHub settings and remove repository-level copies of both QA secrets after verifying the environment secrets. The YAML branch condition alone is not protection against someone who can modify workflow code on another branch. The workflow validates the credential origin, uses a temporary file with mode 0600, and removes it after the run. Keep credentials and session state outside Git and report artifacts. Enter the running application's image digest or commit SHA if you know it. When you leave the field blank, the tests run and the report metadata records the deployed version as `Not provided`.

## Konta

Sześć kont: qa.admin, qa.manager.a, qa.manager.b, qa.emp.1, qa.emp.2, qa.emp.3. Pracownicy 1 i 2 należą do managera A, pracownik 3 do managera B. Adresy w domenie example.test. Konta nie są dodawane do podstawowego seedera 19 kont. Domyślne limity urlopu są używane bez modyfikacji istniejących danych.

Na VM Debian w istniejącym katalogu hr-manager-remote-demo, po aktualizacji z zatwierdzonym SHA:

```bash
python3 scripts/provision_qa.py --check
python3 scripts/provision_qa.py --apply --confirm-demo
python3 scripts/provision_qa.py --check
python3 scripts/provision_qa.py --enable --confirm-demo
```

Skrypt weryfikuje lokalne CA, korzysta z prywatnego listenera Keycloak i zapisuje manifest deploy/secrets/qa-credentials.json (0600). Nowe tożsamości są tworzone jako wyłączone. Ponowienie nie resetuje haseł, nie zmienia danych innych kont; istniejące rekordy są sprawdzane według UUID i manifestu. Jeśli operacja zostanie przerwana między utworzeniem tożsamości a zapisaniem UUID, zatrzymaj się i sprawdź stan ręcznie; skrypt nie przejmuje obcych kont. Nie publikuj pliku z hasłami. Przenieś go bezpiecznie na komputer testera, poza repozytorium.

## Wyłączenie kont QA

Po zakończeniu na VM:

```bash
python3 scripts/provision_qa.py --disable --confirm-demo
```

Wyłącza tylko tożsamości zgodne z manifestem i unieważnia ich sesje; nie kasuje kont ani danych. Hasła nie są wypisywane. Nie włączamy trace, wideo i zrzutów formularzy logowania. Przed udostępnieniem raportu lub nagrania przejrzyj je pod kątem danych wrażliwych. Wyniki z rzeczywistej VM dokumentuj dopiero po wykonaniu testów; nie są częścią publikacji GHCR.
