"""Сборка Windows EXE из исходников, ресурсов и списка зависимостей."""

import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"


def game_archive(path):
    assets = sorted(p for p in (ROOT / "assets").rglob("*") if p.is_file())
    sources = sorted((ROOT / "aincrad_arcade").glob("*.py"))
    manifest = {}
    with ZipFile(path, "w") as archive:
        for file in [ROOT / "main.py", *sources, *assets]:
            name = file.relative_to(ROOT).as_posix()
            data = file.read_bytes()
            archive.writestr(ZipInfo(name), data, ZIP_DEFLATED, compresslevel=6)
            if name.startswith("assets/"):
                manifest[name] = hashlib.sha256(data).hexdigest()
        archive.writestr(ZipInfo("asset_manifest.json"), json.dumps(manifest, indent=2))


def windows_icon(path):
    png = (ROOT / "assets" / "items" / "sword.png").read_bytes()
    width, height = struct.unpack_from(">II", png, 16)
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", width % 256, height % 256, 0, 0, 1, 32, len(png), 22)
    path.write_bytes(header + entry + png)


def build(verify):
    if sys.platform != "win32":
        raise SystemExit("Windows EXE must be built on Windows.")
    compiler = (
        Path(os.environ["SystemRoot"]) / "Microsoft.NET" / "Framework64"
        / "v4.0.30319" / "csc.exe"
    )
    if not compiler.is_file():
        raise SystemExit("The 64-bit .NET Framework C# compiler was not found.")

    exe = ROOT / "dist" / "AINCRAD.exe"
    exe.parent.mkdir(exist_ok=True)
    lock = TOOLS / "windows-runtime.lock"
    with tempfile.TemporaryDirectory(prefix="aincrad-build-") as temp:
        stage = Path(temp)
        game = stage / "game.zip"
        release = stage / "release-id"
        icon = stage / "aincrad.ico"
        game_archive(game)
        windows_icon(icon)
        release.write_text(
            hashlib.sha256(game.read_bytes() + lock.read_bytes()).hexdigest()[:16],
            encoding="ascii",
        )
        subprocess.run([
            str(compiler), "/nologo", "/target:winexe", "/platform:x64", "/optimize+",
            "/codepage:65001", f"/out:{exe}", f"/win32icon:{icon}",
            "/r:System.Windows.Forms.dll", "/r:System.Drawing.dll",
            "/r:System.IO.Compression.dll", "/r:System.IO.Compression.FileSystem.dll",
            f"/resource:{game},game.zip", f"/resource:{release},release-id",
            f"/resource:{lock},windows-runtime.lock", str(TOOLS / "WindowsLauncher.cs"),
        ], check=True)
        if verify:
            subprocess.run(
                [str(exe), "--verify-bundle"], check=True, timeout=300,
                env={**os.environ, "LOCALAPPDATA": str(stage / "profile")},
            )
    print(f"Ready: {exe}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Test online first launch")
    build(parser.parse_args().verify)
