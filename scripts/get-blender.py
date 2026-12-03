"""Fetch the pinned Blender distribution and compare its publisher checksum."""
import hashlib
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen


def main(version, platform):
    channel = ".".join(version.split(".")[:2])
    base = f"https://download.blender.org/release/Blender{channel}"
    archive_name = f"blender-{version}-{platform}"
    with urlopen(f"{base}/blender-{version}.sha256", timeout=40) as response:
        checksums = dict((name.lstrip("*"), digest) for digest, name in
                         (line.split(None, 1) for line in response.read(100_000).decode().splitlines() if line.strip()))
    with TemporaryDirectory() as folder:
        archive = Path(folder) / archive_name
        with urlopen(f"{base}/{archive_name}", timeout=180) as response, archive.open("wb") as file:
            shutil.copyfileobj(response, file)
        with archive.open("rb") as file:
            assert hashlib.file_digest(file, "sha256").hexdigest() == checksums[archive_name]
        dest = Path("dist/tools").resolve()
        dest.mkdir(parents=True, exist_ok=True)
        if platform.endswith(".tar.xz"):
            shutil.unpack_archive(str(archive), dest, filter="data")
        else:
            shutil.unpack_archive(str(archive), dest)
    exe = "blender.exe" if platform.startswith("windows") else "blender"
    (blender,) = dest.glob(f"*/{exe}")
    with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as output:
        output.write(f"CORMAK_BLENDER_EXE={blender}\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
