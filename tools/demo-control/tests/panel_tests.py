import os
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app
import broker
from fastapi.testclient import TestClient

class WebTests(unittest.TestCase):
    def setUp(self):
        app.SESSIONS.clear()
        app.FAILURES.clear()
        self.client = TestClient(app.app, base_url="http://127.0.0.1:8090")
        self.origin = {"Origin": "http://127.0.0.1:8090"}

    def login(self):
        with patch.object(app, "password_ok", return_value=True):
            result = self.client.post("/login", data={"password": "test"}, headers=self.origin, follow_redirects=False)
        self.assertEqual(result.status_code, 303)
        self.assertIn("HttpOnly", result.headers["set-cookie"])
        self.assertIn("SameSite=strict", result.headers["set-cookie"])
        return next(iter(app.SESSIONS.values()))["csrf"]

    def test_anonymous(self):
        self.assertEqual(self.client.get("/", follow_redirects=False).status_code, 303)
        self.assertEqual(self.client.post("/action", data={"op": "password"}, headers=self.origin).status_code, 401)

    def test_host_origin_and_method(self):
        self.assertEqual(self.client.get("/", headers={"host":"evil.example"}).status_code, 400)
        self.assertEqual(self.client.post("/login", data={"password":"x"}).status_code, 403)
        self.assertEqual(self.client.post("/login", data={"password":"x"}, headers={"origin":"http://evil.example"}).status_code, 403)
        self.assertEqual(self.client.put("/action").status_code, 405)

    def test_login_form_retains_same_origin(self):
        # Native HTML form submissions under no-referrer carry Origin: null.
        response = self.client.get("/login")
        self.assertEqual(response.headers["referrer-policy"], "same-origin")
        for origin in ("null", "http://localhost:8090", "http://evil.example"):
            self.assertEqual(self.client.post("/login", data={"password": "x"},
                              headers={"origin": origin}).status_code, 403)
        self.login()

    def test_theme_and_favicon(self):
        response = self.client.get("/login")
        self.assertIn('href="/favicon.svg"', response.text)
        self.assertIn('src="/theme.js"', response.text)
        self.assertIn("script-src 'self'", response.headers["content-security-policy"])
        self.assertIn("img-src 'self'", response.headers["content-security-policy"])
        self.assertEqual(self.client.get("/theme.js").status_code, 200)
        self.assertEqual(self.client.get("/favicon.svg").headers["content-type"], "image/svg+xml")

    def test_csrf_and_confirmation(self):
        csrf = self.login()
        with patch.object(app, "broker") as call:
            for data, code in [
                ({"op":"password","csrf":"wrong","confirm":"DEMO","user":"admin"},403),
                ({"op":"password","csrf":csrf,"user":"admin"},400),
                ({"op":"shell","csrf":csrf,"confirm":"DEMO"},400)]:
                self.assertEqual(self.client.post("/action", data=data, headers=self.origin).status_code,code)
            call.assert_not_called()

    def test_escaped_account_data_and_headers(self):
        self.login()
        with patch.object(app,"broker",return_value={"ok":True,"data":[{"user":"<script>alert(1)</script>","group":"QA","enabled":True,"totp":True}]}):
            res=self.client.get("/?page=accounts")
        self.assertEqual(res.status_code,200)
        self.assertIn("&lt;script&gt;",res.text)
        self.assertNotIn("<script>",res.text)
        self.assertEqual(res.headers["cache-control"],"no-store")
        self.assertIn("frame-ancestors 'none'",res.headers["content-security-policy"])

    def test_dashboard_template(self):
        self.login()
        with patch.object(app,"broker",return_value={"ok":True,"data":{"https":True,"services":[{"service":"app","state":"healthy","image":"digest"}],"approved_revision":"abc"}}):
            res=self.client.get("/")
        self.assertEqual(res.status_code,200)
        self.assertIn("1/5",res.text)
        self.assertIn("abc",res.text)

    def test_data_and_logout(self):
        csrf=self.login()
        self.assertIn("Scenariusze demonstracyjne",self.client.get("/?page=data").text)
        with patch.object(app,"broker",return_value={"ok":True,"data":{"password":"secret"}}) as call:
            res=self.client.post("/action",headers=self.origin,data={"op":"password","csrf":csrf,"page":"accounts","user":"admin","confirm":"DEMO"})
        self.assertEqual(res.status_code,200)
        self.assertIn("secret",res.text)
        self.assertEqual(res.headers["cache-control"],"no-store")
        call.assert_called_once_with({"op":"password","user":"admin","confirm":"DEMO"})
        self.client.post("/action",headers=self.origin,data={"op":"signout","csrf":csrf},follow_redirects=False)
        self.assertFalse(app.SESSIONS)

    def test_rate_limit(self):
        with patch.object(app,"password_ok",return_value=False):
            for _ in range(5):
                self.client.post("/login",data={"password":"wrong"},headers=self.origin)
            self.assertEqual(self.client.post("/login",data={"password":"wrong"},headers=self.origin).status_code,429)

    def test_duplicate_fields_and_oversize(self):
        self.login()
        for body in ("csrf=x&op=status&op=checks","a="+"x"*4096):
            res=self.client.post("/action",content=body,headers={**self.origin,"Content-Type":"application/x-www-form-urlencoded"})
            self.assertEqual(res.status_code,400)

class BrokerTests(unittest.TestCase):
    def test_allowlist(self):
        for data in [
            {"op":"shell","command":"id"},
            {"op":"status","path":"/etc/shadow"},
            {"op":"status","confirm":"DEMO"},
            {"op":"disable","user":"real.person","confirm":"DEMO"},
            {"op":"password","user":"qa.admin","confirm":"DEMO"},
            {"op":"qa-clean","run":"1 OR 1=1","confirm":"DEMO"},
            {"op":"qa-clean","run":"50474226418"},
            {"op":"scenario-apply","scenario":"unknown","date":"2026-12-19","confirm":"DEMO"},
            {"op":"scenario-apply","scenario":"mixed","date":"../x","confirm":"DEMO"},
        ]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                broker.validate(data)
        self.assertEqual(broker.validate({"op":"qa-clean","run":"50474226418","confirm":"DEMO"}),"qa-clean")

    def test_scenario_uses_trusted_host_date(self):
        rows = {u: {"id": u} for u in broker.KNOWN}
        payload = {"op": "scenario-preview", "date": "2026-12-21", "scenario": "day"}
        with self.assertRaises(ValueError):
            broker.validate({**payload, "today": "2026-01-01"})
        with patch.object(broker, "token", return_value="token"), patch.object(broker, "identities", return_value=rows), patch.object(broker, "hr", return_value=[]) as call:
            broker.dispatch(payload)
            self.assertEqual(call.call_args.args[0]["today"], broker.datetime.now(broker.ZoneInfo("Europe/Warsaw")).date().isoformat())

    def test_image_pin(self):
        row={"Config":{"Labels":{"com.docker.compose.project":broker.PROJECT,"com.docker.compose.service":"app"},
                       "Image":broker.APPROVED_IMAGES["app"]}}
        with patch.object(broker,"docker",return_value=json.dumps([row])):
            self.assertEqual(broker.container("app"),row)
        row["Config"]["Image"]="ghcr.io/pniewrzol/ai-driven-devsecops-hr-manager:latest"
        with patch.object(broker,"docker",return_value=json.dumps([row])):
            with self.assertRaises(RuntimeError):broker.container("app")

    def test_qa_cleanup_requires_disabled(self):
        rows={u:{"enabled":True,"id":"x"} for u in broker.KNOWN}
        with patch.object(broker,"token",return_value="token"), patch.object(broker,"identities",return_value=rows), patch.object(broker,"hr") as call:
            with self.assertRaises(RuntimeError):
                broker.dispatch({"op":"qa-clean","run":"50474226418","confirm":"DEMO"})
            call.assert_not_called()

    def test_password_returned_on_logout_failure(self):
        with patch.object(broker,"request",side_effect=[None,RuntimeError("fail")]) as call:
            result=broker.account_change("token",{"id":"id"},"password")
        self.assertTrue(result["password"])
        self.assertIn("warning",result)
        self.assertTrue(call.call_args_list[0].args[2]["temporary"])

    def test_no_docker_cli_from_user_text(self):
        with self.assertRaises(ValueError):
            broker.container("app; id")

if __name__ == "__main__":
    unittest.main()
