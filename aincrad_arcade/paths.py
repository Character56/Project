"""Пути к ресурсам и пользовательским файлам в Python и EXE-сборке."""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ASSETS = PROJECT_ROOT / "assets"
USER_DIR = Path(os.environ.get("AINCRAD_USER_DIR", PROJECT_ROOT))
