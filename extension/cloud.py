"""Subprocess entry point. This module never imports bpy."""
import base64
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import ssl
import sys
import time
import tomllib
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPSHandler, HTTPRedirectHandler, Request, build_opener
from uuid import UUID

from asset_format import MAX_ASSET, MEDIA, check_asset, image_type
from credentials import Keychain

API = "https://mcp.cormak.app/mcp/blender"
SCOPES = "account:read blender:use"
MAX_REF_BYTES = 2_250_000
OAUTH_TIMEOUT_SECONDS = 180
with Path(__file__).with_name("blender_manifest.toml").open("rb") as manifest:
    USER_AGENT = "CormakBlender/" + tomllib.load(manifest)["version"]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


def secure_opener():
    context = ssl.create_default_context()
    # Blender's bundled OpenSSL can have an empty trust store on macOS.
    system_bundle = Path("/etc/ssl/cert.pem")
    if sys.platform == "darwin" and system_bundle.is_file():
        context.load_verify_locations(cafile=str(system_bundle))
    return build_opener(NoRedirect(), HTTPSHandler(context=context))


OPENER = secure_opener()


class CloudError(Exception):
    pass


def request(url, payload=None, token=None, *, form=False, limit=1_000_000):
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    body = None
    if payload is not None:
        headers["Content-Type"] = (
            "application/x-www-form-urlencoded" if form else "application/json"
        )
        body = (urlencode(payload) if form else json.dumps(payload)).encode()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with OPENER.open(Request(url, data=body, headers=headers), timeout=12) as response:
            data = response.read(limit + 1)
            if len(data) > limit:
                raise CloudError("response_too_large")
            return data
    except HTTPError as error:
        if error.code in (401, 403):
            default = "access_revoked" if error.code == 401 else "forbidden"
        else:
            default = "service_unavailable"
        try:
            code = json.loads(error.read(4096)).get("error")
            if isinstance(code, str) and re.fullmatch(r"[a-z_]{1,64}", code):
                default = code
        except (ValueError, AttributeError):
            pass
        raise CloudError(default) from None
    except URLError as error:
        if isinstance(error.reason, ssl.SSLCertVerificationError):
            raise CloudError("certificate_validation_failed") from None
        raise CloudError("network_unavailable") from None
    except OSError:
        raise CloudError("network_unavailable") from None


def write_json(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value), encoding="utf-8")
    temporary.replace(path)


def safe_download_url(raw):
    url = urlsplit(raw)
    host = url.hostname or ""
    valid_host = host == "api.cormak.app" or re.fullmatch(r"[a-z0-9]{20}\.supabase\.co", host)
    if (
        url.scheme != "https" or not valid_host or url.netloc != host or url.fragment
        or not re.fullmatch(
            r"/storage/v1/object/sign/developer-studio/[a-f0-9-]{36}/[a-f0-9-]{36}",
            url.path,
        )
        or set(parse_qs(url.query)) != {"token"}
    ):
        raise CloudError("invalid_asset_url")
    return raw


def read_reference(path):
    path = Path(path)
    if not path.is_file():
        raise CloudError("invalid_reference")
    with path.open("rb") as stream:
        data = stream.read(MAX_REF_BYTES + 1)
    mime = image_type(data)
    if mime is None or len(data) > MAX_REF_BYTES:
        raise CloudError("invalid_reference")
    return {"mime_type": mime, "data": base64.b64encode(data).decode("ascii")}


class Callback(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        query = urlsplit(self.path)
        params = parse_qs(query.query)
        state = params.get("state", [""])
        code = params.get("code", [""])
        denied = params.get("error") == ["access_denied"]
        valid = (
            self.headers.get("Host") == self.server.expected_host
            and query.path == "/callback"
            and len(state) == 1 and state[0].isascii()
            and hmac.compare_digest(state[0], self.server.state)
            and (denied or (len(code) == 1 and re.fullmatch(r"cmcp_c_[\w-]{43}", code[0], re.ASCII)))
        )
        self.send_response(200 if valid else 400)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if valid:
            self.server.result = "" if denied else code[0]
            self.wfile.write(b"Return to Blender to finish connecting your account.")
        else:
            self.wfile.write(b"Invalid callback.")


class Session:
    def __init__(self):
        self.access = self.refresh = self.client = None
        self.expires = 0
        self.remember = False
        self.keychain = Keychain()

    def auth(self, route, values, *, form=False):
        response = request(f"{API}/{route}", values, form=form)
        return json.loads(response) if response else {}

    def store(self, tokens):
        self.access = tokens["access_token"]
        self.refresh = tokens["refresh_token"]
        self.expires = time.monotonic() + max(0, int(tokens["expires_in"]) - 45)

        if self.remember:
            self.keychain.save({"client": self.client, "refresh": self.refresh})

    def sign_in(self, directory):
        verifier = secrets.token_urlsafe(32)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        with HTTPServer(("127.0.0.1", 0), Callback) as server:
            server.timeout = 1
            server.state = secrets.token_urlsafe(32)
            server.expected_host = f"127.0.0.1:{server.server_port}"
            server.result = None
            redirect = f"http://{server.expected_host}/callback"
            self.client = self.auth("register", {
                "client_name": "Cormak AI 3D Studio for Blender",
                "redirect_uris": [redirect],
                "token_endpoint_auth_method": "none",
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
            })["client_id"]
            query = urlencode({
                "client_id": self.client, "redirect_uri": redirect, "scope": SCOPES,
                "state": server.state, "resource": API, "response_type": "code",
                "code_challenge_method": "S256", "code_challenge": challenge,
            })
            write_json(directory / "browser.json", f"{API}/authorize?{query}")
            deadline = time.monotonic() + OAUTH_TIMEOUT_SECONDS
            while server.result is None and time.monotonic() < deadline:
                server.handle_request()
            if not server.result:
                raise CloudError("access_denied" if server.result == "" else "sign_in_timeout")
            self.store(self.auth("token", {
                "grant_type": "authorization_code", "client_id": self.client,
                "redirect_uri": redirect, "code": server.result, "code_verifier": verifier,
                "resource": API,
            }, form=True))
        return self.call("account")

    def call(self, route, values=None):
        if not self.refresh:
            raise CloudError("sign_in_required")
        if time.monotonic() >= self.expires:
            try:
                self.store(self.auth("token", {
                    "grant_type": "refresh_token", "client_id": self.client,
                    "resource": API, "refresh_token": self.refresh,
                }, form=True))
            except CloudError as error:
                if str(error) == "invalid_grant":
                    self.access = self.refresh = None
                    if self.remember:
                        self.keychain.forget()
                    raise CloudError("access_revoked") from None
                raise
        return json.loads(request(f"{API}/v1/{route}", values, self.access))

    def action(self, operation, params, directory):
        if operation == "sign_in":
            self.remember = bool(params.get("remember"))
            return self.sign_in(directory)
        if operation == "resume":
            stored = self.keychain.load()
            if not isinstance(stored, dict) or not re.fullmatch(r"cmcp_r_[A-Za-z0-9_-]{43}", str(stored.get("refresh"))):
                raise CloudError("sign_in_required")
            self.client, self.refresh = str(UUID(stored["client"])), stored["refresh"]
            self.remember = True
            return self.call("account")
        if operation == "sign_out":
            if self.refresh:
                self.auth("revoke", {"token": self.refresh, "client_id": self.client}, form=True)
            self.keychain.forget()
            self.access = self.refresh = None
            return {}
        if operation == "sync":
            return {
                **self.call("account"),
                **self.call("capabilities"),
                **self.call(f"jobs?offset={int(params.get('offset', 0))}"),
            }
        if operation == "start":
            paths = params.pop("references")
            images = [read_reference(path) for path in paths]
            if images:
                params["image"] = images[0]
                if len(images) > 1:
                    params["additional_images"] = images[1:]
            return self.call("jobs", params)
        if operation == "download":
            asset_id = str(UUID(params["id"]))
            asset = self.call("asset", {"id": asset_id})
            mime = asset["mime_type"]
            if mime not in MEDIA:
                raise CloudError("invalid_asset")
            data = request(safe_download_url(asset["url"]), limit=MAX_ASSET)
            check_asset(data, mime)
            cache = Path(params["cache"])
            cache.mkdir(parents=True, exist_ok=True)
            destination = cache / (asset_id + MEDIA[mime])
            # Use the private work directory for staging, then copy atomically
            # within the cache filesystem without overwriting through a symlink.
            import tempfile
            with tempfile.NamedTemporaryFile(dir=cache, delete=False) as stream:
                staged = Path(stream.name)
                try:
                    stream.write(data)
                    stream.close()
                    staged.replace(destination)
                finally:
                    staged.unlink(missing_ok=True)
            return {"path": str(destination), "mime": mime}
        if operation in {"quote", "cancel", "status"}:
            return self.call(operation, params)
        raise CloudError("invalid_request")


def main(directory):
    incoming = directory / "request.json"
    outgoing = directory / "response.json"
    session = Session()
    while os.getppid() != 1:
        if not incoming.exists():
            time.sleep(0.075)
            continue
        try:
            message = json.loads(incoming.read_text(encoding="utf-8"))
            incoming.unlink()
            value = session.action(message["operation"], message["params"], directory)
            write_json(outgoing, {"value": value})
        except CloudError as error:
            write_json(outgoing, {"error": str(error)})
        except (ValueError, KeyError, OSError, TypeError, RecursionError):
            write_json(outgoing, {"error": "invalid_data"})


if __name__ == "__main__":
    main(Path(sys.argv[1]))
