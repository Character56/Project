"""Проверка и сохранение пользовательских настроек."""

import json
import logging
import math
from dataclasses import dataclass

from .paths import USER_DIR

SETTINGS_PATH = USER_DIR / "arcade_settings.json"
logger = logging.getLogger(__name__)
WINDOW_SIZES = ("auto", "960x540", "1280x720", "1600x900")


def volume_value(value, default):
    try:
        number = float(value)
        if math.isfinite(number):
            return round(max(0.0, min(1.0, number)), 2)
    except (ValueError, TypeError, OverflowError):
        pass
    return default


@dataclass
class Settings:
    music: float = 0.16
    effects: float = 0.30
    reduced_effects: bool = False
    window_size: str = "auto"

    @classmethod
    def load(cls, path=None):
        path = path or SETTINGS_PATH
        result = cls()
        try:
            values = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(values, dict):
                result.music = volume_value(values.get("music"), result.music)
                result.effects = volume_value(values.get("effects"), result.effects)
                if isinstance(values.get("reduced_effects"), bool):
                    result.reduced_effects = values["reduced_effects"]
                if values.get("window_size") in WINDOW_SIZES:
                    result.window_size = values["window_size"]
        except (OSError, ValueError, UnicodeError):
            pass
        return result

    def save(self, path=None):
        path = path or SETTINGS_PATH
        temp = path.with_suffix(".tmp")
        try:
            temp.write_text(json.dumps(vars(self), indent=2), encoding="utf-8")
            temp.replace(path)
        except OSError as exc:
            logger.warning("Settings could not be saved: %s", exc)
