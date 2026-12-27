"""Окно игры и запуск Arcade."""

import sys

import arcade
import pyglet

from . import VERSION
from .display import center_on_screen, current_screen, pixel_ratio, screen_window_size
from .settings import Settings
from .view import Game


class GameWindow(arcade.Window):
    render_hidden = False

    def on_hide(self):
        self.render_hidden = True

    def on_show(self):
        self.render_hidden = False

    def get_pixel_ratio(self):
        # Arcade 3.3.3 использует этот метод для viewport/scissor.
        # Windows 125%/150% != соотношение framebuffer и размеров окна.
        return pixel_ratio(self.get_size(), self.get_framebuffer_size())

    def on_close(self):
        if isinstance(self.current_view, Game) and self.current_view.mode == "game":
            self.current_view.save(quiet=True)
        if isinstance(self.current_view, Game):
            self.current_view.finish_slider()
            self.current_view.sound.stop()
        super().on_close()

    def on_deactivate(self):
        if isinstance(self.current_view, Game):
            self.current_view.finish_slider()
            self.current_view.keys.clear()


def run():
    if sys.platform == "win32":
        # Размеры пресетов, восстановление окна после F11 и системные
        # координаты мыши остаются в физических пикселях Win32.
        pyglet.options.dpi_scaling = "real"
    settings = Settings.load()
    screen = current_screen()
    width, height = screen_window_size(screen, settings.window_size)
    window = GameWindow(
        width,
        height,
        f"AINCRAD — Путь мечника | {VERSION}",
        resizable=True,
        vsync=True,
        antialiasing=False,
        samples=0,
        screen=screen,
        visible=False,
    )
    window.set_minimum_size(min(640, width), min(360, height))
    center_on_screen(window, screen)
    window.show_view(Game(settings=settings))
    window.set_visible(True)
    arcade.run()
