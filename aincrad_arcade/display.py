"""Постоянный виртуальный экран и независимое масштабирование на монитор."""

import sys
from dataclasses import dataclass
from functools import lru_cache

import pyglet
from arcade import Camera2D, LBWH, LRBT
from arcade.gl import geometry
from pyglet.math import Mat4

from .settings import WINDOW_SIZES
from .theme import H, W


@dataclass(frozen=True)
class Viewport:
    x: int
    y: int
    w: int
    h: int

    @classmethod
    @lru_cache(maxsize=16)
    def fit(cls, width, height):
        scale = min(width / W, height / H)
        w, h = max(1, round(W * scale)), max(1, round(H * scale))
        return cls((width - w) // 2, (height - h) // 2, w, h)

    def logical(self, x, y):
        return ((x - self.x) * W / self.w, (y - self.y) * H / self.h)


def pixel_ratio(window_size, framebuffer_size):
    """Фактическое отношение пикселей, а не процент масштабирования ОС."""
    width, _ = window_size
    fw, _ = framebuffer_size
    return fw / width if width > 0 and fw > 0 else 1.0


def fit_window_size(screen_width, screen_height, choice="auto", dpi=96):
    """16:9, с запасом под панель задач и оконные рамки."""
    if choice not in WINDOW_SIZES:
        choice = "auto"
    desired = (W, H) if choice == "auto" else tuple(map(int, choice.split("x")))
    scale = max(1.0, dpi / 96)
    available_w = max(16, screen_width - round(48 * scale))
    available_h = max(9, screen_height - round(104 * scale))
    unit = max(1, min(desired[0] // 16, available_w // 16, available_h // 9))
    return unit * 16, unit * 9


def current_screen(window=None):
    if window is None:
        return pyglet.display.get_display().get_default_screen()
    # Windows определяет монитор по реальному расположению окна.
    detect = getattr(window, "get_window_screen", None)
    if detect:
        try:
            return detect()
        except (IndexError, OSError):
            pass
    return window.screen


def screen_window_size(screen, choice="auto"):
    try:
        dpi = screen.get_dpi() or 96
    except (NotImplementedError, AttributeError, OSError):
        dpi = 96
    width, height = fit_window_size(screen.width, screen.height, choice, dpi)
    # Win32 принимает логический размер и сам умножает его на DPI.
    if sys.platform == "win32" and pyglet.options.dpi_scaling in ("stretch", "scaled"):
        return max(1, int(width * 96 / dpi)), max(1, int(height * 96 / dpi))
    return width, height


def center_on_screen(window, screen):
    width, height = (
        window.get_framebuffer_size() if sys.platform == "win32" else window.get_size()
    )
    window.set_location(
        screen.x + max(0, (screen.width - width) // 2),
        screen.y + max(0, (screen.height - height) // 2),
    )


class Display:
    """Пиксельный мир в постоянном буфере; интерфейс рисуется поверх на мониторе."""

    def __init__(self, window):
        self.window = window
        self.ctx = window.ctx
        self.ui_camera = Camera2D(position=(0, 0), projection=LRBT(0, W, 0, H))
        self.ui_size = None
        self.text_scale = 1.0
        self.text_projection = None
        self.texture = self.ctx.texture(
            (W, H), components=4, filter=(self.ctx.NEAREST, self.ctx.NEAREST)
        )
        self.target = self.ctx.framebuffer(color_attachments=[self.texture])
        self.quad = geometry.quad_2d_fs()
        self.program = self.ctx.program(
            vertex_shader="""
            #version 330
            in vec2 in_vert;
            in vec2 in_uv;
            out vec2 uv;
            void main(){ gl_Position=vec4(in_vert,0,1); uv=in_uv; }
        """,
            fragment_shader="""
            #version 330
            uniform sampler2D frame_tex;
            in vec2 uv;
            out vec4 color;
            void main(){ color=vec4(texture(frame_tex,uv).rgb,1); }
        """,
        )
        self.program["frame_tex"] = 0

    def viewport(self):
        if getattr(self.window, "render_hidden", False):
            return None
        width, height = self.window.get_size()
        if min(width, height, *self.window.get_framebuffer_size()) <= 0:
            return None
        return Viewport.fit(width, height)

    def begin(self, color):
        self.target.use()
        self.ctx.scissor = None
        self.ctx.viewport = (0, 0, W, H)
        self.target.clear(color=color)

    def present(self, vp):
        # Arcade уже преобразует координаты screen framebuffer в пиксели.
        # Передаём координаты окна, чтобы масштабирование не применилось дважды.
        width, height = self.window.get_size()
        self.ctx.screen.use()
        self.ctx.scissor = None
        # Quad непрозрачен. Очистка нужна только там, где есть поля.
        if (vp.w, vp.h) != (width, height):
            self.ctx.screen.clear(color=(5, 10, 14))
        self.ctx.viewport = (vp.x, vp.y, vp.w, vp.h)
        self.texture.use(0)
        with self.ctx.enabled_only():
            self.quad.render(self.program)

    def begin_ui(self, vp):
        ratio = pixel_ratio(self.window.get_size(), self.window.get_framebuffer_size())
        size = (vp, ratio)
        if size != self.ui_size:
            self.ui_size = size
            viewport = LBWH(vp.x, vp.y, vp.w, vp.h)
            self.ui_camera.viewport = viewport
            self.ui_camera.scissor = viewport
            tw, th = vp.w * ratio, vp.h * ratio
            self.text_scale = tw / W
            self.text_projection = (
                None if (tw, th) == (W, H)
                else Mat4.orthogonal_projection(0, tw, 0, th, -1, 1)
            )
        self.ui_camera.use()

    def draw_text(self, text):
        # Камера и scissor общие с UI. Только проекция шрифта в пикселях
        # отличается от логической проекции панелей и кнопок.
        if self.text_projection is None:
            text.draw()
            return
        window = self.window
        projection = window.projection
        window.projection = self.text_projection
        try:
            text.draw()
        finally:
            window.projection = projection

    def input(self, x, y):
        vp = self.viewport()
        return vp.logical(x, y) if vp is not None else (-1, -1)

    def toggle(self):
        # No custom video mode; native monitor resolution. Resources are retained.
        if self.window.fullscreen:
            self.window.set_fullscreen(False)
        else:
            self.window.set_fullscreen(True, screen=current_screen(self.window))

    def resize_window(self, choice):
        """Переключение размера с учётом доступного монитора."""
        if self.window.fullscreen:
            self.window.set_fullscreen(False)
        screen = current_screen(self.window)
        width, height = screen_window_size(screen, choice)
        self.window.set_minimum_size(min(640, width), min(360, height))
        self.window.set_size(width, height)
        center_on_screen(self.window, screen)
