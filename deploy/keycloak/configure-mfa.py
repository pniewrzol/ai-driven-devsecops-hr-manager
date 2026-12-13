"""Reconcile the HR browser authentication policy using an authenticated kcadm."""

import argparse
from itertools import count
import json
from pathlib import Path
import subprocess


REALM = "hr"
BROWSER = "hr-browser-mfa-v1"
PASSWORD = "hr-password-v1"
OTP = "hr-otp-v1"
FORMS = "hr-forms-v1"
LOA = "conditional-level-of-authentication"
MINIMUM_ACR = "minimum.acr.value"
# The cookie execution reuses the recorded level only while it is valid.
FLOWS = {
    BROWSER: [("ALTERNATIVE", "auth-cookie", None), ("ALTERNATIVE", FORMS, None)],
    FORMS: [("CONDITIONAL", PASSWORD, None), ("CONDITIONAL", OTP, None)],
    PASSWORD: [("REQUIRED", LOA, "1"), ("REQUIRED", "auth-username-password-form", None)],
    OTP: [("REQUIRED", LOA, "2"), ("REQUIRED", "auth-otp-form", None)],
}


def configure(command, activate_existing):
    def admin(operation, path, *options, body=None, realm=True):
        args = [*command, operation, path, *options]
        if realm:
            args += ["-r", REALM]
        if body is not None:
            args += ["-f", "-"]
        result = subprocess.run(
            args, input=json.dumps(body) if body is not None else "",
            capture_output=True, text=True, timeout=60,
        )
        if result.returncode:
            raise RuntimeError(f"Keycloak command failed: {operation} {path}")
        return json.loads(result.stdout) if result.stdout.strip() else None

    def pages(path):
        size = 100
        for offset in count(0, size):
            batch = admin("get", path, "-q", f"first={offset}", "-q", f"max={size}")
            yield from batch
            if len(batch) < size:
                return

    realm_path = f"realms/{REALM}"
    realm = admin("get", realm_path, realm=False)
    if realm["browserFlow"] not in ("browser", BROWSER):
        raise RuntimeError("Unexpected HR realm browser binding")
    if json.loads((realm.get("attributes") or {}).get("acr.loa.map", "{}")):
        raise RuntimeError("The HR MFA flow requires numeric ACR values without a custom mapping")
    if realm["browserFlow"] != BROWSER and not activate_existing and admin("get", "users/count"):
        raise RuntimeError("Follow the existing-realm migration procedure before activating HR MFA")
    if activate_existing:
        unprepared = []
        for user in pages("users"):
            if user["enabled"] and not user.get("serviceAccountClientId"):
                credentials = admin("get", f"users/{user['id']}/credentials")
                if not any(item["type"] == "otp" for item in credentials):
                    unprepared.append(user["id"])
        if unprepared:
            raise RuntimeError(
                f"Disable or enroll {len(unprepared)} enabled users without OTP before MFA cutover. "
                f"User IDs requiring preparation: {', '.join(unprepared)}"
            )
    clients = {client["clientId"]: client for client in pages("clients")}
    if not {"hr-portal", "account", "account-console", "admin-cli"} <= clients.keys():
        raise RuntimeError("The HR portal, account console or CLI client is missing")
    for name, client in clients.items():
        if (client.get("authenticationFlowBindingOverrides", {}).get("browser")
                or (name != "admin-cli" and client.get("directAccessGrantsEnabled"))
                or client.get("implicitFlowEnabled")
                or client.get("attributes", {}).get(MINIMUM_ACR) not in (None, "2")
                or json.loads((client.get("attributes") or {}).get("acr.loa.map", "{}"))):
            raise RuntimeError(f"Unexpected authentication settings for {name}")
    portal_id = clients["hr-portal"]["id"]
    scopes = admin("get", f"clients/{portal_id}/default-client-scopes")
    acr_scope = next((scope for scope in scopes if scope.get("name") == "acr"), None)
    if not acr_scope:
        raise RuntimeError("The HR portal requires Keycloak's default acr client scope")
    mappers = admin("get", f"client-scopes/{acr_scope['id']}").get("protocolMappers", [])
    if (len(mappers) != 1 or mappers[0].get("protocolMapper") != "oidc-acr-mapper"
            or mappers[0].get("config", {}).get("access.token.claim") != "true"):
        raise RuntimeError("The HR portal requires the achieved ACR in access tokens")
    optional_scopes = admin("get", f"clients/{portal_id}/optional-client-scopes")

    action = next((entry for entry in admin("get", "authentication/required-actions")
                   if entry["providerId"] == "CONFIGURE_TOTP"), None)
    if not action:
        raise RuntimeError("Configure OTP required action is missing")

    active = realm["browserFlow"] == BROWSER
    expected = {"alias": BROWSER, "providerId": "basic-flow", "topLevel": True, "builtIn": False}
    browser = next((flow for flow in admin("get", "authentication/flows") if flow["alias"] == BROWSER), None)
    if browser is None and not active:
        admin("create", "authentication/flows", body=expected)
    elif browser is None or any(browser.get(key) != value for key, value in expected.items()):
        raise RuntimeError(f"Unexpected definition for {BROWSER}")

    def flow_steps(path):
        return [step for step in admin("get", path) if step["level"] == 0]

    def step_provider(step):
        return step["displayName"] if step.get("authenticationFlow") else step["providerId"]

    for name, steps in FLOWS.items():
        path = f"authentication/flows/{name}/executions"
        executions = flow_steps(path)
        providers = [provider for _, provider, _ in steps]
        if [step_provider(step) for step in executions] != providers[:len(executions)]:
            raise RuntimeError(f"Unexpected executions for {name}")
        if active and len(executions) != len(steps):
            raise RuntimeError(f"Active flow {name} has missing executions")
        for provider in providers[len(executions):]:
            if provider in FLOWS:
                admin("create", f"{path}/flow", body={"alias": provider, "type": "basic-flow"})
            else:
                admin("create", f"{path}/execution", body={"provider": provider})
        for execution, (requirement, provider, loa) in zip(flow_steps(path), steps, strict=True):
            if step_provider(execution) != provider or requirement not in execution["requirementChoices"]:
                raise RuntimeError(f"Unexpected execution type for {name}: {provider}")
            if execution["requirement"] != requirement:
                if active or execution["requirement"] != "DISABLED":
                    raise RuntimeError(f"Unexpected execution requirement for {name}: {provider}")
                admin("update", path, "--no-merge", body={**execution, "requirement": requirement})
            if loa is None:
                continue
            config = {"alias": f"{name}-level", "config": {
                "loa-condition-level": loa, "loa-max-age": str(realm["ssoSessionMaxLifespan"]),
            }}
            config_id = execution.get("authenticationConfig")
            if config_id:
                current = admin("get", f"authentication/config/{config_id}")
                if any(current.get(key) != value for key, value in config.items()):
                    raise RuntimeError(f"Unexpected assurance level configuration for {name}")
            else:
                if active:
                    raise RuntimeError(f"Active flow {name} has no assurance level configuration")
                admin("create", f"authentication/executions/{execution['id']}/config", body=config)

    if activate_existing:
        # Offline sessions can outlive logout-all. Snapshot each client's sessions
        # before deleting so pagination cannot skip rows as the list shrinks.
        for client in clients.values():
            path = f"clients/{client['id']}/offline-sessions"
            offline_sessions = list(pages(path))
            for session in offline_sessions:
                admin("delete", f"sessions/{session['id']}", "-q", "isOffline=true")
            if admin("get", path, "-q", "max=1"):
                raise RuntimeError(f"Offline sessions remain for client {client['clientId']}")
        admin("create", "logout-all")
        if any(int(entry["active"]) for entry in admin("get", "client-session-stats")):
            raise RuntimeError("Online sessions remain in the HR realm after logout")
    if not action["enabled"]:
        admin("update", f"authentication/required-actions/{action['alias']}", "--no-merge",
              body={**action, "enabled": True})
    # Keycloak validates the client's minimum ACR against the bound realm flow.
    template = json.loads(Path(__file__).with_name("hr-realm.template.json").read_text())
    settings = {
        **{key: value for key, value in template.items() if key.startswith("otpPolicy")},
        "browserFlow": BROWSER,
        "eventsEnabled": True,
        "eventsExpiration": 30 * 24 * 60 * 60,
        "adminEventsEnabled": True,
        "adminEventsDetailsEnabled": False,
    }
    if any(realm.get(key) != value for key, value in settings.items()):
        admin("update", realm_path, "--no-merge", body=settings, realm=False)
    cli = clients["admin-cli"]
    if cli.get("directAccessGrantsEnabled"):
        admin("update", f"clients/{cli['id']}", "-s", "directAccessGrantsEnabled=false")
    for scope in optional_scopes:
        if scope["name"] in ("offline_access", "roles"):
            admin("delete", f"clients/{portal_id}/optional-client-scopes/{scope['id']}")
    for scope in scopes:
        if scope["name"] == "roles":
            admin("delete", f"clients/{portal_id}/default-client-scopes/{scope['id']}")
    for client in clients.values():
        attributes = client.get("attributes") or {}
        if client.get("standardFlowEnabled") and not client.get("bearerOnly") and attributes.get(MINIMUM_ACR) != "2":
            attributes[MINIMUM_ACR] = "2"
            admin("update", f"clients/{client['id']}", "-s", f"attributes={json.dumps(attributes)}")
    print("Configured mandatory MFA for the HR realm.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--activate-existing", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="Authenticated kcadm command prefix")
    args = parser.parse_args()
    try:
        configure(args.command, args.activate_existing)
    except (RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"HR MFA configuration failed: {error}\n")
