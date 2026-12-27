"""Музыка по локациям, плавная смена трека и независимые звуки."""

import logging

import arcade

from .art import ASSETS
from .settings import Settings, volume_value

logger = logging.getLogger(__name__)


class Sound:
    def __init__(self, settings=None):
        self.settings = settings if settings is not None else Settings.load()
        self.tracks = {}
        self.player = None
        self.sounds = {}
        self.failed = False
        self.current = None
        self.target = "peace"
        self.gain = 0.0
        for key, file in (("peace", "peace.wav"), ("arena", "arena.ogg")):
            try:
                self.tracks[key] = arcade.Sound(ASSETS / "audio" / file)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Track %s unavailable: %s", key, exc)
        for key in ("click", "hit", "victory"):
            try:
                self.sounds[key] = arcade.Sound(ASSETS / "audio" / f"{key}.wav")
            except Exception as exc:  # noqa: BLE001
                logger.warning("Effect %s unavailable: %s", key, exc)
        self.failed = not self.tracks and not self.sounds

    def failure(self, exc):
        self.failed = True
        logger.warning("Audio unavailable: %s", exc)

    def start(self):
        if not self.player and self.tracks and not self.failed:
            self._play_target()

    def select(self, theme):
        """Выбирается при смене сцены; старый плеер плавно останавливается."""
        self.target = theme if theme in self.tracks else "peace"
        if self.target not in self.tracks and self.tracks:
            self.target = next(iter(self.tracks))
        self.start()

    def _play_target(self):
        track = self.tracks.get(self.target)
        if track is None:
            return
        try:
            self.gain = 0.0
            self.player = track.play(volume=0.0, loop=True)
            self.current = self.target
        except Exception as exc:  # noqa: BLE001
            self.failure(exc)

    def update(self, dt):
        if self.failed or self.player is None:
            return
        try:
            if self.current != self.target:
                self.gain = max(0.0, self.gain - dt / 0.38)
                self.player.volume = self.volume * self.gain
                if self.gain <= 0:
                    self.tracks[self.current].stop(self.player)
                    self.player = None
                    self.current = None
                    self._play_target()
            elif self.gain < 1:
                self.gain = min(1.0, self.gain + dt / 0.55)
                self.player.volume = self.volume * self.gain
        except Exception as exc:  # noqa: BLE001
            self.failure(exc)

    def stop(self):
        if self.player is not None:
            try:
                self.tracks[self.current].stop(self.player)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Music stop failed: %s", exc)
        self.player = None
        self.current = None
        self.gain = 0.0

    @property
    def volume(self):
        return self.settings.music

    @property
    def effects(self):
        return self.settings.effects

    def save(self):
        self.settings.save()

    def set_volume(self, value):
        self.settings.music = volume_value(value, self.volume)
        if self.player:
            try:
                self.player.volume = self.volume * self.gain
            except Exception as exc:  # noqa: BLE001
                self.failure(exc)

    def set_effects(self, value):
        self.settings.effects = volume_value(value, self.effects)

    def play(self, key):
        if key in self.sounds and self.effects and not self.failed:
            try:
                self.sounds[key].play(volume=self.effects)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Sound effect unavailable: %s", exc)
