"""Verify a populated HR realm cutover in the disposable browser smoke stack."""

import json
import os
from pathlib import Path
import subprocess
from urllib.parse import urlencode


def main():
    if not os.environ.get("COMPOSE_PROJECT_NAME", "").startswith("browser-smoke-"):
        raise RuntimeError("The migration check requires the disposable browser smoke project")
    exec_keycloak = ["docker", "compose", "exec", "-T", "keycloak"]
    kcadm = [*exec_keycloak, "/opt/keycloak/bin/kcadm.sh"]

    def admin(*args):
        result = subprocess.run([*kcadm, *args], check=True, capture_output=True, text=True)
        return json.loads(result.stdout) if result.stdout.strip() else None

    def token(**fields):
        result = subprocess.run(
            [*exec_keycloak, "curl", "--silent", "--show-error", "--max-time", "10",
             "--write-out", "\n%{http_code}", "--header", "Content-Type: application/x-www-form-urlencoded",
             "--data-binary", "@-", "http://localhost:8080/identity/realms/hr/protocol/openid-connect/token"],
            input=urlencode({"client_id": "hr-portal", **fields}),
            text=True, capture_output=True, check=True,
        )
        body, status = result.stdout.rsplit("\n", 1)
        return int(status), json.loads(body)

    portal, = admin("get", "clients", "-r", "hr", "-q", "clientId=hr-portal")
    user, = admin("get", "users", "-r", "hr", "-q", "username=browser-fictional", "-q", "exact=true")
    subject = user["id"]
    client_path = f"clients/{portal['id']}"
    user_path = f"users/{subject}"
    password = Path(os.environ["BROWSER_USER_PASSWORD_FILE"]).read_text().strip()

    # Create real legacy sessions for the portal in the disposable realm.
    # Direct password grants are enabled only while issuing these fixtures.
    admin("update", client_path, "-r", "hr", "-s", "directAccessGrantsEnabled=true")
    try:
        def sign_in(scope):
            status, result = token(
                grant_type="password", scope=scope, username="browser-fictional", password=password,
            )
            assert status == 200, "The disposable realm did not issue a legacy session"
            return result["refresh_token"]

        online = sign_in("openid")
        offline = sign_in("openid offline_access")
    finally:
        admin("update", client_path, "-r", "hr", "-s", "directAccessGrantsEnabled=false")

    def sessions(suffix):
        return admin("get", f"{client_path}/{suffix}", "-r", "hr")

    assert sessions("user-sessions"), "No pre-cutover online session"
    assert sessions("offline-sessions"), "No pre-cutover offline session"
    migrate = ["python3", "deploy/keycloak/configure-mfa.py", "--activate-existing", *kcadm]
    blocked = subprocess.run(migrate, capture_output=True, text=True, timeout=600)
    assert blocked.returncode == 1 and subject in blocked.stderr, "Migration did not block the unprepared account"
    assert admin("get", "realms/hr")["browserFlow"] == "browser", "Guard changed the active flow"
    def refresh_before_cutover(refresh):
        status, result = token(grant_type="refresh_token", refresh_token=refresh)
        assert status == 200, "Rejected migration changed a pre-cutover session"
        return result.get("refresh_token", refresh)

    online = refresh_before_cutover(online)
    offline = refresh_before_cutover(offline)

    admin("update", user_path, "-r", "hr", "-s", "enabled=false")
    assert sessions("user-sessions"), "No online session remains for the migration to revoke"
    assert sessions("offline-sessions"), "No offline session remains for the migration to revoke"
    subprocess.run(migrate, check=True, timeout=600)
    assert admin("get", user_path, "-r", "hr")["enabled"] is False, "Cutover enabled the disabled user"
    assert not sessions("user-sessions"), "A pre-cutover online session survived"
    assert not sessions("offline-sessions"), "A pre-cutover offline session survived"

    # Re-enable this fictional account to prove old tokens cannot work even
    # when user-disabled checks no longer apply, then continue to browser enrollment.
    admin("update", user_path, "-r", "hr", "-s", "enabled=true")
    for refresh in (online, offline):
        status, result = token(grant_type="refresh_token", refresh_token=refresh)
        assert status == 400 and result.get("error") == "invalid_grant", "A legacy refresh token was accepted"
    print("Migration blocked an unprepared account and revoked online and offline sessions.")


if __name__ == "__main__":
    main()
