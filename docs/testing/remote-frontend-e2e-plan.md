# Remote frontend E2E test plan

**Scope agreed on 13 December 2026** — 16 scenarios covering FE01–FE14, FE19 and FE21. The original IDs are preserved for traceability. The target is [HR Leave Manager](https://hr-manager.pn-it-services.eu/portal) with real Keycloak authentication and HTTPS.

**Status** — The [remote Actions workflow](../../.github/workflows/remote-frontend-e2e.yml) runs the [Playwright suite](../../tests/e2e/remote-ui) with the 16 frontend scenarios and the retained deployment and E08 regression checks. See the [runbook](remote-qa.md#frontend-playwright-suite) for execution and artifacts.

## What to build first

1. Correct the Actions credential path and check that the workflow passes GitHub Actions validation. Run a read-only connectivity and login check from the intended runner.
2. Prove that a recorded browser session can resume real Keycloak SSO without capturing credentials. Verify the video and report with a controlled failure before enabling writes.
3. Deliver one complete recorded journey. An employee requests vacation, the assigned manager approves it, and the employee verifies the decision and balance. This exercises FE04 and FE05 together during development. Each final test must also run independently.
4. Implement the remaining cases, measure runtime in Chromium, then repeat the critical journeys in Firefox. Review the first CI artifacts and reconcile the records created on the server.

## Scenario matrix

P0 covers critical workflows and permissions. P1 covers major features. P2 covers date and session boundaries. All 16 scenarios belong to the full run. References point to the [team QA checklist](team-qa-checklist.md).

| ID | Priority | Action and expected result | Reference |
| --- | --- | --- | --- |
| FE01 | P0 | Open the portal anonymously over trusted HTTPS. Verify that protected data stays hidden. Sign in through the expected Keycloak realm with each of the six QA accounts. Check the displayed identity, role and visible navigation. | F01, V02 |
| FE02 | P0 | Reload and verify SSO restores the same account. Log out, reload and use Back. Protected content stays hidden, SSO does not silently sign the user back in and anonymous access returns 401. | F01–02, S01, S07 |
| FE03 | P1 | Open the dashboard and request list as employee, manager and admin. Compare total, pending and approved counts with the same employee scope and matching filters across all pages. | V05 |
| FE04 | P0 | Submit a vacation through the form. Verify one pending request with the correct dates, type and reason after reload. Check the working days reserved and the decrease in available days. | F03 |
| FE05 | P0 | Create a fresh vacation through the employee UI. In a separate session, the assigned manager opens the matching request and approves it. Verify the history and employee view after refresh. Pending days move to approved days without a second deduction. | M01–02 |
| FE06 | P0 | Create a separate vacation and reject it through the manager UI. Verify rejection in history and the employee view, release of the reservation and absence of an active calendar entry. | M02, F03 |
| FE07 | P0 | Try missing, reversed and overlapping dates. Verify clear errors and no duplicate. Finalize the test request and check that decision controls disappear. A repeat decision on that record returns 409. | F06, M02 |
| FE08 | P1 | Submit remote work and other leave through the UI. Verify type, manager decision, calendar and team availability. Only approved absences affect availability on working days. Remote work with no working day is rejected. | F05, M04 |
| FE09 | P0 | Submit sick leave with a fictional PDF. Open it and verify its content. Add and remove a test attachment while pending. After the manager finalizes the request, verify the UI and server prevent further attachment changes. | F04, F08 |
| FE10 | P1 | Check invalid, renamed and controlled unsupported PDF fixtures and sizes at and just above 5 MiB. A valid file at the limit succeeds. An oversized file on the initial form prevents request creation. A later upload failure may leave a saved request, but the rejected attachment must be absent. | S05, A08 |
| FE11 | P1 | Download generated PDFs from test-owned vacation, sick leave and remote work requests. Verify readable PDFs with the expected employee, dates, status, Polish characters and applicable demo wording. | F07 |
| FE12 | P1 | Exercise status, type, date and name filters where available. Sort both ways, change page size, paginate and reset. Verify counts, ordering, empty results and no duplicate or missing rows across pages. Use an existing authorized dataset with enough rows. | F09 |
| FE13 | P1 | Navigate calendar months and years. Compare day details and balances with pending, approved, rejected, remote and sick requests. Check weekends, holidays and precedence of existing extra days off. Inspect details as well as color. | V08, M08 |
| FE14 | P0 | Use known QA records to verify employee privacy, manager team boundaries and absence of employee approval or administration rights. First verify the owner can access the request, document and attachment. Check restricted UI visibility and the expected 403 or 404 for each unauthorized operation. | M03, S02–04 |
| FE19 | P2 | Choose a period crossing a year boundary with working days in both years, a weekend and a known holiday. Calculate expected days per year independently. Compare pending, approved and available balances in each year. Verify insufficient balance rejects a separate request without creating a record. | F03, M08 |
| FE21 | P2 | Observe a real session across its refresh or expiry boundary. Trigger a protected UI action and verify either successful renewal for the same user or a safe return to login. Record which occurred. A reload alone cannot establish renewal. Keep server timeouts unchanged. | S08 |

The 16 frontend scenarios use admin access to verify role, navigation and dashboard behavior. The consolidated suite also preserves two legacy groups outside the FE matrix. Smoke checks deployed health, the portal and favicon, Keycloak discovery, and the expected denials on the public Keycloak admin and master realm routes. Full retains E08, which creates one fictional employee per selected browser and verifies immediate directory visibility. Account linking, manager reassignment, entitlement changes, organization-wide calendar changes and responsive layout testing remain outside scope.

## GitHub Actions execution

The manual Playwright workflow uses the `remote-hr-demo-e2e` concurrency group and one worker to serialize runs against the shared server. Local CI runs independently.

| Input | Choices | Default |
| --- | --- | --- |
| Suite | Smoke, Functional, Full | Smoke |
| Browser | Chromium, Firefox, Both | Chromium |
| Video | Failures only, All, Disabled | Failures only |
| Screenshots | Failures only, All | Failures only |
| Deployment | Optional deployed image digest or commit SHA | Not provided |
| Allow HR writes | Yes or No | No |

| Suite | Coverage | Initial time budget per browser |
| --- | --- | --- |
| Smoke | Deployment checks, FE01–FE03 and read-only checks from FE12 and FE13. Login creates IAM sessions. | 10 minutes |
| Functional | Smoke followed by all remaining checks through FE14, including FE10. | 30 minutes total |
| Full | Functional plus FE19, FE21 and E08. | 45 minutes total, adjusted for the deployed session lifetime |

Treat these budgets as estimates. Measure the first runs and allow separate time for setup, cleanup and artifact upload. If the real session boundary exceeds the available time, report FE21 as BLOCKED with the required observation window. For Both, complete smoke in both browsers before either starts writes. Run the selected suite in each browser using separate dates.

### Preconditions and failure handling

- Set the credential path from `RUNNER_TEMP` in a workflow step and export it via `GITHUB_ENV`. Validate workflow changes with an Actions-aware linter.
- Use the supplied external `qa-credentials.json` through `QA_CREDENTIALS_FILE` locally and the `QA_CREDENTIALS_JSON` secret in Actions. Check the exact server origin, role and account fields. Write the temporary file with mode 0600, mask passwords and remove the file even on failure. See the [remote QA runbook](remote-qa.md#github-actions-credentials).
- Check DNS, TLS and the portal from the runner. Verify all six logins and resolve actual HR employee IDs. Confirm that `qa.emp.1` and `qa.emp.2` report to `qa.manager.a`, and `qa.emp.3` reports to `qa.manager.b`. Verify `qa.admin` separately. A credential ID alone does not establish an HR assignment.
- Make the write phase depend on successful smoke, identity and team checks. A failure stops writes and still produces diagnostics. If data is insufficient for pagination or an existing holiday example, mark that specific check BLOCKED and explain the missing fixture. Never create bulk data to satisfy smoke.
- Functional and Full require explicit write selection, fictional demo data, a recorded backup check and acceptance of lasting requests and attachments. Full also leaves fictional E08 employee records. Keep HR writes disabled on pull requests. A missing write flag must stop a requested write phase with a clear result.

## Implementation and test data

Use TypeScript and `@playwright/test` with `playwright.remote.config.ts` and `tests/e2e/remote-ui/`. Pin dependencies in the lockfile. Use the deployed origin, real Keycloak and TLS verification. Run without a local application server or mocked responses.

Drive submissions, manager decisions, uploads and downloads through visible controls. Use role and label locators or stable IDs scoped to the exact row. Wait for specific UI changes and verify persistence after reload or from another role. Use API reads for fixture selection and independent checks, and direct requests only where needed to verify server enforcement. A successful response alone cannot pass a frontend assertion.

1. Choose unused future dates in Europe/Warsaw after checking active requests, days off and available leave. For FE19 check both years. Use the [calendar rules](../features/leave-calendar-and-limits.md) to calculate the expected balance changes.
2. Give each scenario and browser a unique run marker in reasons and filenames. Record the intended operation and baseline before submission. Append the returned request or attachment ID immediately after each successful write, before later assertions. Record decisions and partial failures as they occur.
3. Keep each journey independent. Use a fresh browser context per identity and create each scenario's own requests. For pending vacation fixtures that no longer need to stay pending, release reservations through the assigned manager's rejection flow after assertions. Record cleanup results separately.
4. Disable automatic write retries. If a response is lost, reconcile the marker, owner, dates and server state before repeating an action. Approved vacations consume balance and request history persists. Report remaining records and exhausted fixtures. Never reset shared data, raise limits or delete by prefix.

## Recordings and reports

### Execution recordings

- Prove the handoff first. Sign in without recording, transfer only the required session state in memory to a fresh recording context, then verify real SSO restores the expected account. Never enter credentials in a recorded context. If reauthentication is required, end capture. Report a failed handoff separately and keep the affected recording marked BLOCKED.
- Start capture before the first business action. Use separate employee and manager WebM files for a shared journey. Name them by run, scenario, browser and role. Close every context in teardown to finalize the files even if an assertion fails.
- In Failures only mode, keep all relevant role videos when the journey fails and discard passing videos. Use All for demonstrations and Disabled to prevent capture. Exclude password entry from every mode. Keep traces and network bodies off. Report login failures with sanitized text.
- Validate a controlled failure and a successful journey. Check playback, role separation, retention in each mode and absence of credentials or authentication state. Repeat artifact inspection in the first CI run. A runner interruption may prevent video finalization.

See [Playwright videos](https://playwright.dev/docs/videos) and [authentication state](https://playwright.dev/docs/auth).

### Evidence and acceptance

Upload an HTML report with linked recordings, JUnit XML, a run summary, a record ledger and selected post-login screenshots. Keep artifacts for seven days. Upload only reviewed output paths, excluding credentials, cookies, tokens, authentication state and raw temporary directories. Record intentionally omitted or unavailable videos in the manifest.

Report each scenario by browser, role, run ID, timestamp and browser version. Record the test commit and the optional deployment version in run metadata. A blank deployment version appears as `Not provided`. Use PASS, FAIL, BLOCKED or NOT RUN. Include expected and actual behavior, reproduction steps and relevant resource IDs for failures. A blocked or unexecuted check cannot count as passed.

Full coverage requires results for all 16 scenarios. Report any gaps explicitly. Release review requires passing P0 and P1 checks, no unresolved high or critical defects, and a list of retained records and cleanup failures. Preserve FE19 and FE21 results in the full report even when smoke or functional checks pass.
