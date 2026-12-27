"""Совместимая отрисовка: отдельные текстуры и обычные вершинные буферы.

Статические SpriteList остаются пакетными. Одиночные спрайты, интерфейс
и боевые примитивы не зависят от расширения общего атласа Arcade.
"""

import math
from array import array
from collections import OrderedDict
from functools import lru_cache

import arcade
from arcade.gl import BufferDescription, geometry

WINDOW = """
layout(std140) uniform WindowBlock {
    mat4 projection;
    mat4 view;
} window;
"""
TEXTURE_VERTEX = """
#version 330
""" + WINDOW + """
in vec2 in_vert;
in vec2 in_uv;
uniform vec4 rect;
uniform vec2 rotation;
out vec2 uv;
void main() {
    mat2 rot = mat2(rotation.x, -rotation.y, rotation.y, rotation.x);
    vec2 p = rect.xy + rot * (in_vert * rect.zw);
    gl_Position = window.projection * window.view * vec4(p, 0.0, 1.0);
    uv = vec2(in_uv.x, 1.0 - in_uv.y);
}
"""
TEXTURE_FRAGMENT = """
#version 330
uniform sampler2D image;
uniform vec4 tint;
in vec2 uv;
out vec4 frag;
void main() { frag = texture(image, uv) * tint; }
"""
SHAPE_VERTEX = """
#version 330
""" + WINDOW + """
in vec2 in_vert;
in float in_inner;
uniform vec2 center;
uniform vec2 outer_size;
uniform vec2 inner_size;
uniform vec2 rotation;
void main() {
    mat2 rot = mat2(rotation.x, -rotation.y, rotation.y, rotation.x);
    vec2 p = center + rot * (in_vert * mix(outer_size, inner_size, in_inner));
    gl_Position = window.projection * window.view * vec4(p, 0.0, 1.0);
}
"""
SHAPE_FRAGMENT = """
#version 330
uniform vec4 tint;
out vec4 frag;
void main() { frag = tint; }
"""


def rgba(color, alpha=255):
    r, g, b = color[:3]
    a = color[3] if len(color) == 4 else 255
    return r / 255, g / 255, b / 255, a * max(0, min(255, alpha)) / 65025


def rotation(angle):
    a = math.radians(angle)
    return math.cos(a), math.sin(a)


@lru_cache(maxsize=48)
def ellipse_vertices(segments, outline):
    points = (
        (math.cos(math.tau * i / segments), math.sin(math.tau * i / segments))
        for i in range(segments + 1)
    )
    if outline:
        return tuple(v for x, y in points for v in (x, y, 1, x, y, 0))
    return (0, 0, 0) + tuple(v for x, y in points for v in (x, y, 0))


class Graphics:
    # Ограничиваем видеопамять даже при многократном открытии новых окон UI.
    CACHE_BYTES = 64 * 1024 * 1024
    STREAM_VERTICES = 8192
    VERTEX_BYTES = 12

    def __init__(self, ctx):
        self.ctx = ctx
        self.textures = OrderedDict()
        self.texture_bytes = 0
        self.quad = geometry.quad_2d()
        self.texture_program = ctx.program(
            vertex_shader=TEXTURE_VERTEX, fragment_shader=TEXTURE_FRAGMENT
        )
        self.texture_program["image"] = 0
        self.shape_program = ctx.program(
            vertex_shader=SHAPE_VERTEX, fragment_shader=SHAPE_FRAGMENT
        )
        self.shape_buffer = ctx.buffer(
            reserve=self.VERTEX_BYTES * self.STREAM_VERTICES, usage="stream"
        )
        self.stream_pos = 0
        self.dynamic_shape = ctx.geometry([
            BufferDescription(self.shape_buffer, "2f 1f", ["in_vert", "in_inner"])
        ])
        self.shapes = {}

    def prepare(self, tex):
        key = tex.atlas_name
        cached = self.textures.get(key)
        if cached is not None:
            self.textures.move_to_end(key)
            return cached[0]
        image = tex.image
        # Используем независимые текстуры; не изменяем фильтрацию SpriteList.
        if image.mode != "RGBA":
            image = image.convert("RGBA")
        size = image.width * image.height * 4
        while self.textures and self.texture_bytes + size > self.CACHE_BYTES:
            _, (old, n) = self.textures.popitem(last=False)
            old.delete()
            self.texture_bytes -= n
        gpu = self.ctx.texture(
            image.size, components=4, data=image.tobytes(),
            filter=(self.ctx.NEAREST, self.ctx.NEAREST),
            wrap_x=self.ctx.CLAMP_TO_EDGE, wrap_y=self.ctx.CLAMP_TO_EDGE,
        )
        self.textures[key] = (gpu, size)
        self.texture_bytes += size
        return gpu

    def texture(self, tex, rect, *, color=arcade.color.WHITE, angle=0,
                blend=True, alpha=255, pixelated=False):
        if rect.width <= 0 or rect.height <= 0 or alpha <= 0:
            return
        ctx = self.ctx
        gpu = self.prepare(tex)
        filt = ctx.NEAREST if pixelated else ctx.LINEAR
        if gpu.filter != (filt, filt):
            gpu.filter = (filt, filt)
        gpu.use(0)
        program = self.texture_program
        program["rect"] = rect.x, rect.y, rect.width, rect.height
        program["rotation"] = rotation(angle)
        program["tint"] = rgba(color, alpha)
        with ctx.enabled_only(ctx.BLEND) if blend else ctx.enabled_only():
            self.quad.render(program)

    def mesh(self, vertices, mode, color, center=(0, 0), outer=(1, 1),
             inner=(1, 1), angle=0, cache_key=None):
        ctx = self.ctx
        count = len(vertices) // 3
        first = 0
        if cache_key is not None:
            mesh = self.shapes.get(cache_key)
            if mesh is None:
                buffer = ctx.buffer(data=array("f", vertices))
                mesh = ctx.geometry([
                    BufferDescription(buffer, "2f 1f", ["in_vert", "in_inner"])
                ], mode=mode)
                self.shapes[cache_key] = mesh
        else:
            # Не перезаписываем вершины, которые GPU ещё может читать.
            if self.stream_pos + count > self.shape_buffer.size // self.VERTEX_BYTES:
                self.shape_buffer.orphan(
                    max(self.shape_buffer.size, count * self.VERTEX_BYTES)
                )
                self.stream_pos = 0
            first = self.stream_pos
            self.shape_buffer.write(array("f", vertices), offset=first * self.VERTEX_BYTES)
            self.stream_pos += count
            mesh = self.dynamic_shape
        program = self.shape_program
        program["center"] = center
        program["outer_size"] = outer
        program["inner_size"] = inner
        program["rotation"] = rotation(angle)
        program["tint"] = rgba(color)
        with ctx.enabled_only(ctx.BLEND):
            mesh.render(program, mode=mode, first=first, vertices=count)

    def ellipse(self, x, y, w, h, color, border=0, angle=0, segments=-1):
        if min(w, h) <= 0:
            return
        n = max(3, min(128, segments if segments > 0 else 32))
        ctx = self.ctx
        vertices = ellipse_vertices(n, bool(border))
        if border:
            outer = (w / 2 + border / 2, h / 2 + border / 2)
            inner = (max(0, w / 2 - border / 2), max(0, h / 2 - border / 2))
            mode = ctx.TRIANGLE_STRIP
        else:
            outer = inner = (w / 2, h / 2)
            mode = ctx.TRIANGLE_FAN
        self.mesh(vertices, mode, color, (x, y), outer, inner, angle,
                  ("ellipse", n, bool(border)))


def renderer():
    ctx = arcade.get_window().ctx
    instance = getattr(ctx, "_aincrad_graphics", None)
    if instance is None:
        instance = ctx._aincrad_graphics = Graphics(ctx)
    return instance


def prepare_texture(tex):
    renderer().prepare(tex)


def draw_texture_rect(tex, rect, **kwargs):
    renderer().texture(tex, rect, **kwargs)


def draw_ellipse_filled(x, y, width, height, color, tilt_angle=0, num_segments=-1):
    renderer().ellipse(x, y, width, height, color, angle=tilt_angle, segments=num_segments)


def draw_ellipse_outline(x, y, width, height, color, border_width=1,
                         tilt_angle=0, num_segments=-1):
    renderer().ellipse(x, y, width, height, color, border_width, tilt_angle, num_segments)


def draw_circle_filled(x, y, radius, color, tilt_angle=0, num_segments=-1):
    draw_ellipse_filled(x, y, radius * 2, radius * 2, color, tilt_angle, num_segments)


def draw_circle_outline(x, y, radius, color, border_width=1, tilt_angle=0, num_segments=-1):
    draw_ellipse_outline(x, y, radius * 2, radius * 2, color, border_width,
                         tilt_angle, num_segments)


def draw_arc_outline(x, y, width, height, color, start_angle, end_angle,
                     border_width=1, tilt_angle=0, num_segments=128):
    if min(width, height) <= 0 or end_angle <= start_angle:
        return
    n = max(2, min(128, math.ceil((end_angle - start_angle) * num_segments / 360)))
    vertices = []
    for i in range(n + 1):
        a = math.radians(start_angle + (end_angle - start_angle) * i / n)
        px, py = math.cos(a), math.sin(a)
        vertices.extend((px, py, 1, px, py, 0))
    r = renderer()
    r.mesh(vertices, r.ctx.TRIANGLE_STRIP, color, (x, y),
           (width / 2 + border_width / 2, height / 2 + border_width / 2),
           (max(0, width / 2 - border_width / 2), max(0, height / 2 - border_width / 2)),
           tilt_angle)


def draw_polygon_filled(points, color):
    # Все многоугольники игры выпуклые (секторы, ромбы, прямоугольники).
    if len(points) < 3:
        return
    r = renderer()
    r.mesh([v for x, y in points for v in (x, y, 0)], r.ctx.TRIANGLE_FAN, color)


def segment_vertices(x, y, ex, ey, width):
    length = math.hypot(ex - x, ey - y)
    if not length:
        return []
    dx, dy = -(ey - y) * width / (2 * length), (ex - x) * width / (2 * length)
    a, b = (x + dx, y + dy), (x - dx, y - dy)
    c, d = (ex + dx, ey + dy), (ex - dx, ey - dy)
    return [v for px, py in (a, b, c, b, d, c) for v in (px, py, 0)]


def draw_line(x, y, ex, ey, color, line_width=1):
    r = renderer()
    data = segment_vertices(x, y, ex, ey, line_width)
    if data:
        r.mesh(data, r.ctx.TRIANGLES, color)


def draw_polygon_outline(points, color, line_width=1):
    if len(points) < 2:
        return
    vertices = []
    for (x, y), (ex, ey) in zip(points, (*points[1:], points[0])):
        vertices.extend(segment_vertices(x, y, ex, ey, line_width))
    if vertices:
        r = renderer()
        r.mesh(vertices, r.ctx.TRIANGLES, color)


def draw_triangle_filled(x1, y1, x2, y2, x3, y3, color):
    draw_polygon_filled(((x1, y1), (x2, y2), (x3, y3)), color)


def draw_rect_filled(rect, color):
    if min(rect.width, rect.height) <= 0:
        return
    r = renderer()
    r.mesh([-1, 1, 0, -1, -1, 0, 1, 1, 0, 1, -1, 0],
           r.ctx.TRIANGLE_STRIP, color, (rect.x, rect.y),
           (rect.width / 2, rect.height / 2), cache_key="rect")


def draw_rect_outline(rect, color, border_width=1):
    draw_polygon_outline(
        ((rect.left, rect.bottom), (rect.right, rect.bottom),
         (rect.right, rect.top), (rect.left, rect.top)), color, border_width)
