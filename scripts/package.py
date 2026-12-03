#!/usr/bin/env python3
"""Build, validate and index a Cormak extension release using official Blender."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tomllib
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default="blender")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--source", default=ROOT / "extension", type=Path)
    args = parser.parse_args()
    source, output = args.source.resolve(), args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    manifest = tomllib.loads((source / "blender_manifest.toml").read_text(encoding="utf-8"))
    archive = output / (manifest["id"] + "-" + manifest["version"] + ".zip")

    def blender(*values):
        subprocess.run([args.blender, "--command", "extension", *map(str, values)], check=True)

    blender("build", "--source-dir", source, "--output-filepath", archive)
    blender("validate", archive)
    with ZipFile(archive) as package:
        expected = {"blender_manifest.toml", "__init__.py", "asset_format.py", "cloud.py",
                    "credentials.py", "importers.py", "localization.py", "runtime.py", "LICENSE"}
        if set(package.namelist()) != expected:
            raise ValueError("Unexpected contents in the extension ZIP")
    blender("server-generate", "--repo-dir", output, "--html")
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    (output / f"{archive.name}.sha256").write_text(f"{checksum}  {archive.name}\n", encoding="utf-8")


if __name__ == "__main__":
    main()
