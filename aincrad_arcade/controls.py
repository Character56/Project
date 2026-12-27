"""Клавиатура, мышь и переключение режима окна."""

import arcade

from .theme import CH, CW, H, W


class Controls:
    def on_resize(self, width, height):
        # После изменения окна следующая отрисовка восстановит viewport.
        # Не сохраняем прежние экранные координаты при наведении.
        self.mouse = (-1, -1)
        self.aim_mouse = None
        self.finish_slider()
        self.buttons.clear()
        self.sliders.clear()

    def toggle_fullscreen(self):
        if self.fs_debounce > 0:
            return
        self.finish_slider()
        self.fs_debounce = 0.45
        self.keys.clear()
        self.mouse = (-1, -1)
        self.aim_mouse = None
        try:
            self.display.toggle()
            self.display_message = ""
        except Exception as exc:  # noqa: BLE001
            self.display_message = "Не удалось переключить режим окна."
            self.notice(self.display_message)
            print("Fullscreen:", exc)

    def change_window_size(self, choice):
        self.finish_slider()
        self.keys.clear()
        self.mouse = (-1, -1)
        self.aim_mouse = None
        try:
            self.display.resize_window(choice)
            self.sound.settings.window_size = choice
            self.sound.save()
            self.display_message = ""
        except (OSError, RuntimeError) as exc:
            self.display_message = "Не удалось изменить размер окна."
            self.notice(self.display_message)
            print("Window size:", exc)

    def movement_vector(self):
        key = arcade.key
        return (
            int(key.D in self.keys or key.RIGHT in self.keys)
            - int(key.A in self.keys or key.LEFT in self.keys),
            int(key.W in self.keys or key.UP in self.keys)
            - int(key.S in self.keys or key.DOWN in self.keys),
        )

    def on_key_press(self, symbol, modifiers):
        k = arcade.key
        if symbol == k.F11:
            self.toggle_fullscreen()
            return
        if symbol == k.F1 and self.modal != "defeat":
            if self.modal == "guide":
                self.close()
            else:
                self.open("guide")
            return
        if symbol == k.ESCAPE:
            if self.modal == "defeat":
                return
            if self.modal:
                self.close()
            elif self.mode == "game":
                self.open("pause")
            return
        if self.modal or self.mode != "game":
            return
        if symbol in self.keys:
            return
        self.keys.add(symbol)
        if symbol == k.SPACE:
            self.attack()
        elif symbol == k.Q:
            self.attack(True)
        elif symbol == k.R:
            self.attack(ultimate=True)
        elif symbol in (k.LSHIFT, k.RSHIFT):
            self.dash()
        elif symbol == k.F:
            self.parry()
        elif symbol == k.E:
            self.interact()
        elif symbol == k.H:
            self.heal()
        elif symbol == k.C:
            self.open("character")
        elif symbol == k.I:
            self.open("inventory")
        elif symbol == k.M:
            self.open("map")
        elif symbol == k.K:
            self.open("talents")

    def on_key_release(self, symbol, modifiers):
        self.keys.discard(symbol)

    @staticmethod
    def in_world_view(x, y):
        """Игровая область без HUD и полей letterbox."""
        return (
            0 <= x <= W
            and 0 <= y <= H
            and not (
                (x < 330 and y > 535)
                or (x > 1010 and y > 310)
                or y < 101
                or (410 < x < 870 and y > 650)
            )
        )

    def update_pointer(self, x, y):
        self.mouse = self.display.input(x, y)
        if self.mode == "game" and not self.modal and self.in_world_view(*self.mouse):
            self.aim_mouse = self.mouse

    def on_mouse_motion(self, x, y, dx, dy):
        self.update_pointer(x, y)

    def on_mouse_drag(self, x, y, dx, dy, buttons, modifiers):
        self.update_pointer(x, y)

        if self.drag_slider is not None and buttons & arcade.MOUSE_BUTTON_LEFT:
            self.drag_slider.set_position(self.mouse[0])

    def finish_slider(self):
        if self.drag_slider is not None:
            self.drag_slider = None
            self.sound.save()

    def on_mouse_release(self, x, y, button, modifiers):
        if button == arcade.MOUSE_BUTTON_LEFT and self.drag_slider is not None:
            self.update_pointer(x, y)
            self.drag_slider.set_position(self.mouse[0])
            self.finish_slider()

    def cursor_target(self):
        point = self.mouse if self.in_world_view(*self.mouse) else self.aim_mouse
        if point is None:
            return None
        x, y = point
        cx, cy = self.camera.position
        return (cx + (x - W / 2) * CW / W, cy + (y - H / 2) * CH / H)

    def on_mouse_press(self, x, y, button, modifiers):
        self.update_pointer(x, y)
        x, y = self.mouse
        if not (0 <= x < W and 0 <= y < H):
            return
        if (
            button == arcade.MOUSE_BUTTON_RIGHT
            and self.mode == "game"
            and not self.modal
        ):
            self.parry()
            return
        if button != arcade.MOUSE_BUTTON_LEFT:
            return
        if self.modal == "settings":
            for slider in self.sliders:
                if slider.contains(x, y):
                    self.drag_slider = slider
                    slider.set_position(x)
                    return
        for b in reversed(self.buttons):
            if b.contains(x, y):
                if b.enabled:
                    self.sound.play("click")
                    b.callback()
                return
        if self.mode == "game" and not self.modal and self.in_world_view(x, y):
            self.attack(aim=self.cursor_target())
