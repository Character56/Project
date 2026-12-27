"""Два авторских уровня, построенных из свободных тайлов."""

import math
import random
from collections import defaultdict
from dataclasses import dataclass

import arcade

from . import graphics
from PIL import Image, ImageChops, ImageDraw

from .data import (
    MAP_COLS,
    MAP_ROWS,
    NPCS,
    TILE,
    TRAVELER_POS,
    WORLD_H,
    WORLD_W,
)

# Полные самостоятельные объекты, не обрезки соседних групп в атласе.
ROCK_CROPS = {1: (208, 128, 32, 32), 2: (256, 128, 32, 32)}
POND_CROP = (0, 96, 48, 48)


class GroundLayer:
    """Собирает неподвижные тайлы в одну текстуру в исходном разрешении."""

    def __init__(self, min_col, min_row, cols, rows):
        self.min_col, self.min_row = min_col, min_row
        self.cols, self.rows = cols, rows
        self.image = Image.new("RGBA", (cols * 16, rows * 16))
        self.texture = None

    def add(self, texture, col, row, color=None):
        tile = texture.image
        if color is not None:
            tile = ImageChops.multiply(
                tile, Image.new("RGBA", tile.size, (*color, 255))
            )
        self.image.paste(
            tile, ((col - self.min_col) * 16, (self.rows - 1 - row + self.min_row) * 16)
        )

    def finish(self):
        self.texture = arcade.Texture(self.image)
        self.image = None

    def draw(self):
        graphics.draw_texture_rect(
            self.texture,
            arcade.LBWH(
                self.min_col * TILE,
                self.min_row * TILE,
                self.cols * TILE,
                self.rows * TILE,
            ),
            pixelated=True,
        )


@dataclass
class Prop:
    texture: arcade.Texture
    x: float
    y: float
    width: float
    height: float
    obstacle: bool = False
    sway: bool = False
    footprint: str = "small"

    @property
    def bounds(self):
        """Прямоугольник основания, не всей видимой кроны/крыши."""
        if self.footprint == "building":
            half, top = self.width * 0.43 + 6, self.height * 0.72
        elif self.footprint == "water":
            half, top = self.width * 0.38, self.height * 0.82
        elif self.sway:
            half, top = self.width * 0.23 + 5, self.height * 0.23
        else:
            half, top = self.width * 0.36 + 5, self.height * 0.30
        return self.x - half, self.x + half, self.y - 17, self.y + top

    def draw(self, clock=0):
        graphics.draw_texture_rect(
            self.texture,
            arcade.LBWH(self.x - self.width / 2, self.y - 8, self.width, self.height),
            pixelated=True,
            angle=math.sin(clock * 1.5 + self.x * 0.025) * 1.6 if self.sway else 0,
        )


class World:
    def __init__(self, art, floor):
        self.floor = floor
        self.region = "field"
        self.map_bounds = (0, MAP_COLS * TILE, 0, MAP_ROWS * TILE)
        self.ground = GroundLayer(-12, -7, MAP_COLS + 24, MAP_ROWS + 14)
        self.details = arcade.SpriteList()
        self.shadows = arcade.SpriteList()
        self.props = []
        self.water = (6.5 * TILE, 15.8 * TILE)
        self.plaza = {(x, y) for x in range(3, 14) for y in range(4, 12)}
        self.lanterns = [
            (3.2 * TILE, 5 * TILE),
            (13.5 * TILE, 5 * TILE),
            (9.7 * TILE, 8.6 * TILE),
            (13.3 * TILE, 8.6 * TILE),
            (33.3 * TILE, 20 * TILE),
            (39.7 * TILE, 20 * TILE),
            (33.3 * TILE, 24 * TILE),
            (39.7 * TILE, 24 * TILE),
        ]
        self.arena = {(x, y) for x in range(33, 40) for y in range(19, 24)}
        rng = random.Random(137 + floor)
        # Основная дорога от безопасного поселения к арене.
        self.paths = set()
        for x in range(2, 34):
            for y in range(5, 8):
                if x <= 14 or x >= 21:
                    self.paths.add((x, y if x <= 14 else y + 11))
        for x in range(13, 17):
            for y in range(6, 14):
                self.paths.add((x, y))
        for x in range(14, 24):
            for y in range(12, 15):
                self.paths.add((x, y))
        for x in range(21, 25):
            for y in range(13, 19):
                self.paths.add((x, y))
        for x in range(3, 10):
            for y in range(4, 9):
                self.paths.add((x, y))
        for x in range(27, 34):
            for y in range(16, 21):
                self.paths.add((x, y))
        # Северная площадь поселения, новый маршрут к дальним руинам.
        self.paths.update((x, y) for x in range(3, 12) for y in range(8, 13))
        self.paths.update((x, y) for x in range(10, 14) for y in range(7, 11))
        self.paths.update((x, y) for x in range(25, 34) for y in range(17, 20))
        self.paths.update((x, y) for x in range(30, 34) for y in range(18, 22))
        self.paths.update(self.arena)
        self.paths.update(self.plaza)
        self.paths.update((x, y) for x in range(26, 34) for y in range(10, 12))
        self.paths.update((x, y) for x in range(32, 35) for y in range(10, 18))
        self.paths.update((x, y) for x in range(24, 27) for y in range(11, 14))
        # Мини-карта — одна закэшированная текстура вместо десятков прямоугольников.
        mm = Image.new(
            "RGBA",
            (MAP_COLS * 4, MAP_ROWS * 4),
            (50, 79, 59) if floor == 1 else (126, 90, 54),
        )
        draw = ImageDraw.Draw(mm)
        for x, y in self.paths:
            draw.rectangle(
                (x * 4, (MAP_ROWS - y - 1) * 4, x * 4 + 3, (MAP_ROWS - y) * 4 - 1),
                fill=(196, 175, 125)
                if (x, y) in self.plaza
                else (153, 132, 88)
                if floor == 1
                else (196, 146, 101),
            )
        for y in range(-7, MAP_ROWS + 7):
            for x in range(-12, MAP_COLS + 12):
                inside = 0 <= x < MAP_COLS and 0 <= y < MAP_ROWS
                if not inside:
                    tex = art.tile("TilesetField", 16, 64 if floor == 1 else 16)
                elif (x, y) in self.arena:
                    tex = art.tile("TilesetTemple", 96 if (x + y) % 3 else 112, 16)
                elif (x, y) in self.plaza:
                    tex = art.tile("TilesetTemple", 96, 16)
                elif (x, y) in self.paths:
                    # Окрашенные тропы, отдельные края и небольшие детали.
                    if floor == 1:
                        # Autotile: мягкие травяные края дороги.
                        tx = (
                            0
                            if (x - 1, y) not in self.paths
                            else 32
                            if (x + 1, y) not in self.paths
                            else 16
                        )
                        ty = (
                            112
                            if (x, y + 1) not in self.paths
                            else 144
                            if (x, y - 1) not in self.paths
                            else 128
                        )
                        tex = art.tile("TilesetFloor", tx, ty)
                    else:
                        tx = (
                            0
                            if (x - 1, y) not in self.paths
                            else 32
                            if (x + 1, y) not in self.paths
                            else 16
                        )
                        ty = (
                            0
                            if (x, y + 1) not in self.paths
                            else 32
                            if (x, y - 1) not in self.paths
                            else 16
                        )
                        tex = art.tile("TilesetFloor", tx, ty)
                else:
                    if floor == 1:
                        tex = art.tile(
                            "TilesetFloor", rng.choice([0, 0, 0, 16, 32]), 192
                        )
                    else:
                        tex = art.tile("TilesetField", 16, 16)
                color = None
                if (x, y) in self.plaza:
                    # Неброский каменный бордюр и дорожка к учебному двору.
                    if x in (3, 13) or y in (4, 11):
                        color = (214, 203, 185) if floor == 1 else (217, 181, 139)
                    elif x in (11, 12) and 5 <= y <= 8:
                        color = (206, 221, 229) if floor == 1 else (232, 214, 192)
                    elif floor == 2:
                        color = (245, 220, 180)
                self.ground.add(tex, x, y, color)
                if inside and (x, y) not in self.paths and rng.random() < 0.14:
                    if floor == 1:
                        tex = art.tile(
                            "TilesetNature", rng.choice([0, 16, 32, 48, 64, 80]), 176
                        )
                    else:
                        tex = art.tile(
                            "TilesetNature", rng.choice([256, 272, 288, 304]), 288
                        )
                    spr = arcade.Sprite(
                        tex,
                        scale=2.2,
                        center_x=(x + 0.5) * TILE,
                        center_y=(y + 0.5) * TILE,
                    )
                    # Пруд имеет непрозрачный травяной берег; не оставляем
                    # обрезанные цветы и кусты вдоль его прямоугольной границы.
                    wx, wy = self.water
                    if not (
                        abs(spr.center_x - wx) < 72 + spr.width / 2
                        and wy - 8 - spr.height / 2
                        < spr.center_y
                        < wy + 136 + spr.height / 2
                    ):
                        self.details.append(spr)

        self.ground.finish()

        def prop(
            sheet, crop, x, y, scale=3, block=False, sway=False, footprint="small"
        ):
            # Не размещаем природные декорации на площади и у учебных ворот.
            if (
                sheet in ("TilesetNature", "TilesetDesert")
                and footprint == "small"
                and 1.8 < x < 15
                and 2.5 < y < 14.5
            ):
                return
            tex = art.tile(sheet, *crop)
            self.props.append(
                Prop(
                    tex,
                    x * TILE,
                    y * TILE,
                    crop[2] * scale,
                    crop[3] * scale,
                    block,
                    sway,
                    footprint,
                )
            )

        # Небольшой город: дома, кузница, рыночная площадь.
        if floor == 1:
            for crop, x, y in [
                ((0, 0, 64, 48), 3.2, 2.0),
                ((128, 0, 64, 48), 8.3, 2.0),
                ((256, 0, 48, 48), 12.3, 2.0),
                ((192, 0, 64, 48), 3.3, 12.5),
                ((64, 0, 64, 48), 8.0, 12.5),
                ((128, 0, 64, 48), 12.5, 12.5),
            ]:
                prop("TilesetHouse", crop, x, y, 2.4, True, footprint="building")
            for x, y in [
                (2, 11),
                (11, 11),
                (12, 3),
                (17, 4),
                (20, 2),
                (23, 4),
                (27, 3),
                (29, 8),
                (32, 5),
                (11, 19),
                (14, 20),
                (17, 17),
                (17, 22),
                (3, 17),
                (5, 19),
                (7, 22),
                (10, 22),
                (25, 9),
                (28, 12),
                (33, 12),
                (35, 8),
                (2, 4),
                (1.5, 7),
                (1.5, 14),
                (33, 22),
                (29, 23),
                (24, 22),
                (34, 3),
                (38, 6),
                (30, 7),
                (38, 9),
                (39, 18),
                (37, 17),
                (31, 24),
                (40, 12),
                (35, 25),
                (26, 25),
                (15, 25),
                (3, 24),
            ]:
                prop(
                    "TilesetNature",
                    rng.choice(
                        [
                            (0, 0, 32, 32),
                            (32, 0, 32, 32),
                            (32, 0, 32, 32),
                            (96, 0, 32, 32),
                        ]
                    ),
                    x,
                    y,
                    3,
                    True,
                    True,
                )
            for x, y in [
                (12, 9),
                (16, 16),
                (23, 11),
                (18, 9),
                (28, 14),
                (32, 15),
                (9, 17),
                (4, 15),
            ]:
                prop("TilesetNature", ROCK_CROPS[1], x, y, 2.4, True)
            prop("TilesetWater", POND_CROP, 6.5, 15.8, 3, True, footprint="water")
        else:
            for crop, x, y in [
                ((96, 0, 64, 48), 3.2, 2.0),
                ((160, 0, 96, 64), 8.3, 2.0),
                ((256, 0, 64, 64), 12.3, 2.0),
                ((48, 0, 48, 80), 3.3, 12.5),
                ((96, 0, 64, 48), 8.0, 12.5),
                ((256, 0, 64, 64), 12.5, 12.5),
            ]:
                prop(
                    "TilesetDesert",
                    crop,
                    x,
                    y,
                    1.8 if crop[2] == 96 else 2.0,
                    True,
                    footprint="building",
                )
            for x, y in [
                (2, 10),
                (10, 14),
                (13, 3),
                (19, 3),
                (23, 4),
                (28, 5),
                (32, 8),
                (11, 18),
                (14, 20),
                (17, 17),
                (3, 17),
                (5, 20),
                (9, 22),
                (24, 9),
                (28, 12),
                (34, 13),
                (34, 23),
                (28, 23),
                (24, 22),
                (18, 22),
                (38, 6),
                (30, 7),
                (38, 9),
                (39, 18),
                (37, 17),
                (31, 24),
                (40, 12),
                (35, 25),
                (26, 25),
                (15, 25),
                (3, 24),
            ]:
                prop(
                    "TilesetDesert",
                    rng.choice([(160, 64, 64, 48), (160, 112, 64, 48)]),
                    x,
                    y,
                    2,
                    True,
                    True,
                )
            for x, y in [
                (12, 9),
                (16, 16),
                (23, 11),
                (18, 9),
                (28, 14),
                (32, 15),
                (9, 17),
            ]:
                prop("TilesetNature", ROCK_CROPS[2], x, y, 2.4, True)
            prop(
                "TilesetDesert",
                (272, 112, 48, 48),
                6.5,
                15.8,
                3,
                True,
                footprint="water",
            )
        # Линия кромки мира, не перекрывающая проходы.
        for x in range(1, MAP_COLS, 3):
            prop(
                "TilesetNature",
                (0, 0, 32, 32) if floor == 1 else ROCK_CROPS[2],
                x,
                MAP_ROWS - 1,
                2.7,
                True,
            )

        for x, y in (
            [(x, -1.2) for x in range(-10, MAP_COLS + 12, 3)]
            + [(x, MAP_ROWS + 0.5) for x in range(-10, MAP_COLS + 12, 3)]
            + [(-1.5, y) for y in range(1, MAP_ROWS, 3)]
            + [(MAP_COLS + 1.5, y) for y in range(1, MAP_ROWS, 3)]
        ):
            if floor == 1:
                prop(
                    "TilesetNature",
                    rng.choice([(0, 0, 32, 32), (32, 0, 32, 32), (96, 0, 32, 32)]),
                    x,
                    y,
                    3.8,
                    False,
                    True,
                )
            else:
                prop("TilesetDesert", (160, 64, 64, 48), x, y, 2, False, True)
        # Архитектурные акценты: ворота арены, колонны, ящики рынка.
        for x, y in [(33.3, 20), (39.7, 20), (33.3, 24), (39.7, 24)]:
            prop("TilesetTemple", (0, 0, 16, 48), x, y, 2.4, True)
        for x, y in [(3.2, 10.7), (13.2, 10.8), (3.4, 4.3), (12.9, 4.3)]:
            prop("TilesetElement", (0, 0, 16, 16), x, y, 2, True)
        for x, y in [(3.3, 9.8), (13.1, 6.0), (12.8, 11.5)]:
            prop("TilesetElement", (16, 0, 16, 16), x, y, 2, True)
        if floor == 1:
            for x, y in [
                (10.5, 10.4),
                (12.2, 14.4),
                (18.1, 17.4),
                (23.6, 20.0),
                (29.2, 10.9),
                (5.6, 19.5),
                (7.7, 17.7),
                (18, 3.8),
                (2.7, 15.8),
                (32.4, 11.0),
            ]:
                prop("TilesetNature", (32, 160, 16, 16), x, y, 3, False, True)
        else:
            for x, y in [(18, 17), (24, 19), (31, 12), (6, 20)]:
                prop("TilesetTemple", (0, 0, 16, 48), x, y, 2, True)
        # Мелкие камни, цветы и веточки вдоль троп.
        for x, y in sorted(self.paths):
            if (
                (x, y) not in self.arena
                and (x, y) not in self.plaza
                and rng.random() < 0.12
            ):
                crop = (0, 0, 16, 16) if floor == 1 else (128, 0, 16, 16)
                tex = art.tile("TilesetFloorDetail", *crop)
                self.details.append(
                    arcade.Sprite(
                        tex,
                        scale=1.5,
                        center_x=(x + 0.5) * TILE,
                        center_y=(y + 0.5) * TILE,
                    )
                )

        # Тени деревьев и пальм неподвижны. Один батч вместо отдельного
        # вызова отрисовки эллипса для каждого видимого дерева.
        shadow_image = Image.new("RGBA", (64, 16))
        ImageDraw.Draw(shadow_image).ellipse((0, 0, 63, 15), fill=(27, 42, 37, 85))
        shadow_texture = arcade.Texture(shadow_image)
        for p in self.props:
            if p.sway:
                shadow = arcade.Sprite(
                    shadow_texture, center_x=p.x + 10, center_y=p.y - 4
                )
                shadow.width, shadow.height = p.width * 0.82, 19
                self.shadows.append(shadow)

        # Пространственный индекс использует те же границы, что и коллизии.
        self.obstacles = defaultdict(list)
        for p in self.props:
            if not p.obstacle:
                continue
            l, r, b, t = p.bounds
            draw.rectangle(
                (
                    round(l / TILE * 4),
                    round((MAP_ROWS - t / TILE) * 4),
                    round(r / TILE * 4),
                    round((MAP_ROWS - b / TILE) * 4),
                ),
                fill=(31, 56, 46, 255) if floor == 1 else (99, 68, 43, 255),
            )
            for ix in range(int(l // TILE), int(r // TILE) + 1):
                for iy in range(int(b // TILE), int(t // TILE) + 1):
                    self.obstacles[ix, iy].append((l, r, b, t))
        self.map_texture = arcade.Texture(mm)

    def npc_poses(self, clock):
        # Торговцы стоят на месте, наставник и путник ходят по прямым участкам,
        # меняя направление только в конце маршрута.
        for kind, name, role, x, y in NPCS:
            if kind == "kai":
                offset, facing = self.patrol(clock, 25, 12)
                yield kind, name, role, x * TILE + offset, y * TILE, facing, True
            else:
                yield kind, name, role, x * TILE, y * TILE, 0, False
        offset, facing = self.patrol(clock + 2, 70, 18)
        yield (
            "traveler",
            "Путник",
            "Житель",
            TRAVELER_POS[0] + offset,
            TRAVELER_POS[1],
            facing,
            True,
        )

    @staticmethod
    def patrol(clock, half, speed):
        phase = clock * speed % (4 * half)
        if phase < 2 * half:
            return phase - half, 2
        return 3 * half - phase, 1

    def npc_positions(self, clock):
        return [pose[:5] for pose in self.npc_poses(clock)]

    def blocked(self, x, y):
        if not (30 <= x <= WORLD_W - 30 and 30 <= y <= WORLD_H - 30):
            return True
        return any(
            l < x < r and b < y < t
            for l, r, b, t in self.obstacles.get((int(x // TILE), int(y // TILE)), ())
        )

    def draw_ground(self, clock=0):
        self.ground.draw()
        # Пульсация листвы оставлена на больших видимых объектах.
        # Мелкие детали — статический батч, без обновления десятков углов за кадр.
        self.details.draw(pixelated=True)
        self.shadows.draw(pixelated=True)
