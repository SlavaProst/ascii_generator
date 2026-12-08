"""Утилиты терминала: ANSI на Windows, подгонка размера, управление курсором."""

from __future__ import annotations

import os
import shutil
import sys
from dataclasses import replace

from .core import AsciiConfig


def enable_ansi() -> None:
    """Включить UTF-8 и ANSI-последовательности в консоли Windows."""
    if os.name == "nt":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            kernel32.SetConsoleOutputCP(65001)
            kernel32.SetConsoleCP(65001)
            handle = kernel32.GetStdHandle(-11)
            mode = ctypes.c_uint32()
            if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                # ENABLE_VIRTUAL_TERMINAL_PROCESSING
                kernel32.SetConsoleMode(handle, mode.value | 0x0004)
        except Exception:
            pass

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def fit_config_to_terminal(
    cfg: AsciiConfig, image_size: tuple[int, int]
) -> AsciiConfig:
    """Уменьшить ширину, чтобы арт целиком поместился в текущий терминал."""
    if not sys.stdout.isatty():
        return cfg

    term = shutil.get_terminal_size(fallback=(100, 30))
    if term.columns < 20 or term.lines < 10:
        return cfg

    max_cols = term.columns - 1
    max_rows = term.lines - 2
    img_w, img_h = image_size
    if img_w <= 0 or img_h <= 0:
        return cfg

    width = min(cfg.width, max_cols)
    rows = width * img_h / img_w * cfg.aspect
    if rows > max_rows:
        width = int(max_rows * img_w / (img_h * cfg.aspect))

    width = max(20, min(width, max_cols))
    return replace(cfg, width=width)


def hide_cursor() -> None:
    sys.stdout.write("\x1b[?25l")
    sys.stdout.flush()


def show_cursor() -> None:
    sys.stdout.write("\x1b[?25h")
    sys.stdout.flush()


def quit_pressed() -> bool:
    """Проверить, нажата ли q или Esc (без блокировки)."""
    try:
        if not sys.stdin.isatty():
            return False
    except (AttributeError, ValueError):
        return False

    if os.name == "nt":
        import msvcrt

        while msvcrt.kbhit():
            char = msvcrt.getwch()
            if char in ("q", "Q", "\x1b"):
                return True
        return False

    import select

    if select.select([sys.stdin], [], [], 0)[0]:
        char = sys.stdin.read(1)
        return char in ("q", "Q", "\x1b")
    return False
