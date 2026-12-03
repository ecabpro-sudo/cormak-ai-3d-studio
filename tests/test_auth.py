"""Fixture OAuth exchange with a real loopback and mocked Cormak HTTPS."""
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import ProxyHandler, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "extension"))
import cloud


class AuthenticationTests(unittest.TestCase):
    def test_callback_pkce_rotation_and_revocation(self):
        browser = build_opener(ProxyHandler({}))
        seen = []
        client = "01234567-0123-4123-8123-012345678901"
        code = "cmcp_c_" + "c" * 43
        first_refresh = "cmcp_r_" + "r" * 43
        next_refresh = "cmcp_r_" + "s" * 43
        values = {}

        def fixture(url, payload=None, token=None, **_kwargs):
            route = url.removeprefix(cloud.API + "/")
            seen.append(route)
            if route == "register":
                values["callback"] = payload["redirect_uris"][0]
                return json.dumps({"client_id": client}).encode()
            if route == "token":
                self.assertEqual(client, payload["client_id"])
                if payload["grant_type"] == "authorization_code":
                    self.assertEqual(code, payload["code"])
                    digest = hashlib.sha256(payload["code_verifier"].encode()).digest()
                    challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
                    self.assertEqual(values["challenge"], challenge)
                    self.assertEqual(values["callback"], payload["redirect_uri"])
                    refresh = first_refresh
                else:
                    self.assertEqual(first_refresh, payload["refresh_token"])
                    refresh = next_refresh
                return json.dumps({
                    "access_token": "cmcp_a_" + "a" * 43,
                    "refresh_token": refresh, "expires_in": 3600,
                }).encode()
            if route == "v1/account":
                self.assertTrue(token.startswith("cmcp_a_"))
                return b'{"plan":"pro"}'
            if route == "revoke":
                self.assertEqual(next_refresh, payload["token"])
                return b""
            raise AssertionError(route)

        with TemporaryDirectory() as work, patch.object(cloud, "request", fixture), patch.object(cloud, "OAUTH_TIMEOUT_SECONDS", 8):
            directory = Path(work)
            session = cloud.Session()
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(session.sign_in, directory)
                authorization = directory / "browser.json"
                deadline = time.monotonic() + 4
                while not authorization.exists():
                    if future.done() or time.monotonic() > deadline:
                        self.fail("No browser authorization was emitted")
                    time.sleep(0.02)
                opened = urlsplit(json.loads(authorization.read_text()))
                params = parse_qs(opened.query)
                self.assertEqual(["S256"], params["code_challenge_method"])
                self.assertEqual([cloud.SCOPES], params["scope"])
                values["challenge"] = params["code_challenge"][0]
                callback = params["redirect_uri"][0]
                bad = callback + "?" + urlencode({"state": "wrong", "code": code})
                with self.assertRaises(HTTPError) as forbidden:
                    browser.open(bad, timeout=2)
                self.assertEqual(400, forbidden.exception.code)
                forbidden.exception.close()
                good = callback + "?" + urlencode({"state": params["state"][0], "code": code})
                with browser.open(good, timeout=2) as response:
                    self.assertEqual(200, response.status)
                    self.assertEqual("no-store", response.headers["Cache-Control"])
                self.assertEqual({"plan": "pro"}, future.result(timeout=4))
            session.expires = 0
            self.assertEqual({"plan": "pro"}, session.call("account"))
            with patch.object(session.keychain, "forget"):
                session.action("sign_out", {}, directory)
            self.assertIsNone(session.refresh)
        self.assertEqual(["register", "token", "v1/account", "token", "v1/account", "revoke"], seen)
