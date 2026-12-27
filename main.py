"""Точка входа: обычный запуск или проверка файлов готовой EXE-сборки."""

import os
import sys


def main():
    if "--verify-bundle" in sys.argv:
        from aincrad_arcade.bundle_check import verify_bundle, verify_runtime

        verify_bundle()
        verify_runtime()
        return

    # Проверка каждого вызова OpenGL замедляет игровой цикл. Для диагностики
    # её можно включить через PYGLET_DEBUG_GL=true перед запуском из исходников.
    os.environ.setdefault("PYGLET_DEBUG_GL", "false")
    from aincrad_arcade.application import run

    run()


if __name__ == "__main__":
    main()
