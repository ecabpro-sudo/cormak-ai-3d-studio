"""Exercise Blender's actual sync, install and update against a localhost repository."""
import argparse
from functools import partial
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import tomllib

ROOT = Path(__file__).resolve().parents[1]
ID = "cormak_ai_3d_studio"


def verify_repository(repo):
    item, = json.loads((repo / "index.json").read_text())["data"]
    archive = (repo / item["archive_url"]).read_bytes()
    assert item["archive_hash"] == "sha256:" + hashlib.sha256(archive).hexdigest()
    assert item["archive_size"] == len(archive)
    return item["version"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", required=True)
    parser.add_argument("--repo", type=Path, required=True)
    args = parser.parse_args()

    with TemporaryDirectory(prefix="cormak-repo-") as folder:
        root = Path(folder)
        repository = root / "repository"
        shutil.copytree(args.repo, repository)
        version = verify_repository(repository)
        major, minor, patch = map(int, version.split("-")[0].split("."))
        next_version = f"{major}.{minor}.{patch + 1}"
        profile = {**os.environ, "BLENDER_USER_RESOURCES": str(root / "profile")}

        def cli(*commands):
            subprocess.run([args.blender, "--online-mode", "--command", "extension", *commands],
                           env=profile, check=True, timeout=90)

        handler = partial(SimpleHTTPRequestHandler, directory=repository)
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/index.json"
                cli("repo-add", "cormak", "--url", url, "--clear-all")
                cli("install", "--sync", "--enable", f"cormak.{ID}")
                installed, = (root / "profile").rglob(f"{ID}/blender_manifest.toml")
                assert tomllib.loads(installed.read_text())["version"] == version

                updated = root / "update_source"
                shutil.copytree(ROOT / "extension", updated, ignore=shutil.ignore_patterns("__pycache__"))
                manifest = updated / "blender_manifest.toml"
                manifest.write_text(manifest.read_text().replace(f'version = "{version}"', f'version = "{next_version}"'))
                for old in repository.glob(f"{ID}-{version}.zip*"):
                    old.unlink()
                subprocess.run([sys.executable, str(ROOT / "scripts/package.py"),
                                "--blender", args.blender, "--source", str(updated),
                                "--output", str(repository)], env=profile, check=True, timeout=90)
                verify_repository(repository)
                cli("update", "--sync")
                assert tomllib.loads(installed.read_text())["version"] == next_version
                cli("remove", f"cormak.{ID}")
                assert not installed.exists()
            finally:
                server.shutdown()
                thread.join()
    print("CORMAK: remote checksum, installation, update and removal passed")


if __name__ == "__main__":
    main()
