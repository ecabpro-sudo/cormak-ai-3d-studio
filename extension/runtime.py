"""Run network requests out of process and deliver results on Blender's thread."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import webbrowser

import bpy


def python_binary():
    base = Path(sys.base_prefix)
    suffix = f"python{sys.version_info.major}.{sys.version_info.minor}"
    choices = [base / "bin" / suffix, base / "bin" / "python.exe", base / "python.exe"]
    for path in choices:
        if path.is_file():
            return path
    raise RuntimeError("python_unavailable")


class Runtime:
    def __init__(self):
        self.process = self.directory = self.operation = self.retry = None
        self.account = self.quote = self.asset = None
        self.jobs = []
        self.presets = []
        self.offset = 0
        self.error = ""
        self.refresh_at = 0
        self.expiration = 0

    def submit(self, operation, **params):
        if not bpy.app.online_access:
            self.error = "online_access_disabled"
            return False
        if self.operation:
            return False
        try:
            if self.process is None:
                self.directory = tempfile.TemporaryDirectory(prefix="cormak-blender-")
                entrypoint = Path(__file__).with_name("cloud.py")
                self.process = subprocess.Popen(
                    [str(python_binary()), "-E", "-s", str(entrypoint), self.directory.name],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            path = Path(self.directory.name) / "request.json"
            pending = path.with_suffix(".tmp")
            pending.write_text(json.dumps({"operation": operation, "params": params}), encoding="utf-8")
            pending.replace(path)
            self.operation = operation
            self.expiration = time.monotonic() + (215 if operation == "sign_in" else 75)
            self.error = ""
            return True
        except (OSError, RuntimeError):
            self.close()
            self.error = "worker_unavailable"
            return False

    def close(self):
        if self.process is not None:
            self.process.kill()
            self.process.wait()
        if self.directory is not None:
            self.directory.cleanup()
        self.__init__()

    def poll(self):
        if self.process and not bpy.app.online_access:
            self.close()
            self.error = "online_access_disabled"
            redraw()
            return
        if self.process and self.process.poll() is not None:
            self.close()
            self.error = "worker_unavailable"
            redraw()
            return
        if self.operation:
            directory = Path(self.directory.name)
            browser = directory / "browser.json"
            if browser.exists():
                url = json.loads(browser.read_text(encoding="utf-8"))
                browser.unlink()
                if url.startswith("https://mcp.cormak.app/mcp/blender/authorize?"):
                    webbrowser.open(url)
            response = directory / "response.json"
            if response.exists():
                result = json.loads(response.read_text(encoding="utf-8"))
                response.unlink()
                operation, self.operation = self.operation, None
                self.receive(operation, result)
                redraw()
            elif time.monotonic() > self.expiration:
                retry = self.retry
                self.close()
                self.retry = retry
                self.error = "network_timeout"
                redraw()
            return
        if self.account and time.monotonic() >= self.refresh_at:
            self.refresh_at = time.monotonic() + 15
            self.submit("sync", offset=self.offset)

    def receive(self, operation, result):
        self.error = result.get("error", "")
        if self.error:
            if self.error in {"invalid_token", "access_revoked", "sign_in_required"}:
                retry = self.retry
                self.close()
                self.retry = retry
                self.error = "access_revoked"
            if operation == "start" and self.error not in {
                "network_unavailable", "service_unavailable", "studio_unavailable", "access_revoked"
            }:
                self.retry = None
            return
        value = result["value"]
        if operation in {"sign_in", "resume", "sync"}:
            if self.account and value.get("user_id") != self.account.get("user_id"):
                self.retry = None
            self.account = value
            if operation == "sync":
                self.presets = value.get("presets", [])
                self.jobs = value.get("jobs", [])
            self.refresh_at = time.monotonic() + (15 if operation == "sync" else 0)
        elif operation == "quote":
            self.quote = value
        elif operation == "download":
            self.asset = value
        elif operation in {"start", "cancel"}:
            self.quote = None
            self.retry = None
            self.offset = 0
            self.refresh_at = 0
        elif operation == "sign_out":
            self.close()


def redraw():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


runtime = Runtime()


def timer():
    try:
        runtime.poll()
    except (OSError, ValueError, AttributeError, RuntimeError):
        runtime.close()
        runtime.error = "worker_unavailable"
        redraw()
    return 0.25
