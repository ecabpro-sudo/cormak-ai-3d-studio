"""Artifact build followed by official ZIP install, runtime smoke and update."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
EXE = os.environ.get("CORMAK_BLENDER_EXE", "blender")


def main():
    out = ROOT / "dist" / "repository"
    with TemporaryDirectory(prefix="cormak-ci-") as folder:
        env = {**os.environ, "BLENDER_USER_RESOURCES": folder}
        subprocess.run([sys.executable, str(ROOT / "scripts" / "package.py"),
                        "--blender", EXE, "--output", str(out)], env=env, check=True, timeout=120)
        archive, = out.glob("*.zip")
        subprocess.run([EXE, "--command", "extension", "repo-add", "local", "--name", "Cormak Disk"],
                       env=env, check=True, timeout=90)
        subprocess.run([EXE, "--command", "extension", "install-file", "--repo", "local", "--enable", str(archive)],
                       env=env, check=True, timeout=90)
        subprocess.run([EXE, "-b", "--offline-mode", "--python-exit-code", "1", "--python",
                        str(ROOT / "tests" / "blender_smoke.py"), "--", "local"], env=env, check=True, timeout=120)
        subprocess.run([EXE, "-b", "--online-mode", "--python-exit-code", "1", "--python",
                        str(ROOT / "tests" / "blender_process_smoke.py"), "--", "local"], env=env, check=True, timeout=120)
        subprocess.run([sys.executable, str(ROOT / "tests" / "remote_install.py"),
                        "--blender", EXE, "--repo", str(out)], env=env, check=True, timeout=300)


if __name__ == "__main__":
    main()
