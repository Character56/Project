"""Проверка содержимого EXE без инициализации графического окна."""

import hashlib
import json
from importlib import import_module
from importlib.metadata import version

from .paths import PROJECT_ROOT


def verify_runtime():
    from PIL import Image

    import pymunk

    Image.new("RGBA", (1, 1))
    pymunk.Space()
    import_module("pytiled_parser")
    for package in ("arcade", "pyglet", "pytiled-parser"):
        print(f"{package}: {version(package)}")


def verify_bundle():
    manifest = json.loads(
        (PROJECT_ROOT / "asset_manifest.json").read_text(encoding="utf-8")
    )
    for relative, expected in manifest.items():
        path = PROJECT_ROOT / relative
        if (
            not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != expected
        ):
            raise RuntimeError(f"Missing or damaged bundle resource: {relative}")
