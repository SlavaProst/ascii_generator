"""Видео: живое воспроизведение ASCII в терминале и экспорт в MP4."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .core import AsciiConfig, AsciiFrame, grid_size, make_frame, mono_color
from .render import render_ansi
from .terminal import (
    enable_ansi,
    fit_config_to_terminal,
    hide_cursor,
    quit_pressed,
    show_cursor,
)

DEFAULT_FPS = 25.0


def _cv2():
    try:
        import cv2
    except ImportError as exc:  # pragma: no cover - зависит от окружения
        raise RuntimeError(
            "Для работы с видео нужен OpenCV. Установите: "
            "pip install opencv-python-headless"
        ) from exc
    return cv2


def _open_capture(cv2, source) -> "object":
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        if isinstance(source, int):
            raise RuntimeError(f"Не удалось открыть камеру {source}.")
        raise RuntimeError(f"Не удалось открыть видео: {source}")
    return cap


def _source_fps(cv2, cap) -> float:
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    if not np.isfinite(fps) or fps <= 0 or fps > 240:
        return DEFAULT_FPS
    return fps


def _load_font(size: int) -> ImageFont.FreeTypeFont:
    windir = os.environ.get("WINDIR", r"C:\Windows")
    names = (
        "consola.ttf",
        "CascadiaMono.ttf",
        "CascadiaCode.ttf",
        "DejaVuSansMono.ttf",
        "LiberationMono-Regular.ttf",
        "Courier New.ttf",
    )
    candidates = list(names) + [
        os.path.join(windir, "Fonts", name) for name in names
    ] + [
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        "/System/Library/Fonts/Menlo.ttc",
        "/System/Library/Fonts/Supplemental/Courier New.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10
        return ImageFont.load_default()


def _font_cell(font: ImageFont.FreeTypeFont, size: int) -> tuple[int, int]:
    try:
        ascent, descent = font.getmetrics()
        cell_h = ascent + descent
    except (AttributeError, OSError):
        cell_h = int(round(size * 1.2))

    try:
        cell_w = int(round(font.getlength("M")))
    except AttributeError:
        bbox = font.getbbox("M")
        cell_w = bbox[2] - bbox[0]

    return max(1, cell_w), max(1, cell_h)


def _even(value: int) -> int:
    return value + (value % 2)


def _rgb(color) -> tuple[int, int, int]:
    return int(color[0]), int(color[1]), int(color[2])


def _apply_raster_effects(
    img: Image.Image, cfg: AsciiConfig, cell_h: int
) -> Image.Image:
    """Добавить растровые CRT-эффекты: свечение, сканлайны, виньетку."""
    if cfg.scanlines <= 0.0 and cfg.vignette <= 0.0 and cfg.glow <= 0.0:
        return img

    arr = np.asarray(img).astype(np.float32)
    height, width = arr.shape[:2]
    if height < 1 or width < 1:
        return img

    if cfg.glow > 0.0:
        base = Image.fromarray(np.clip(arr, 0.0, 255.0).astype(np.uint8))
        blurred = np.asarray(
            base.filter(
                ImageFilter.GaussianBlur(radius=max(1.0, cell_h * 0.85))
            ),
            dtype=np.float32,
        )
        screen = 255.0 - (255.0 - arr) * (255.0 - blurred) / 255.0
        arr = arr * (1.0 - cfg.glow) + screen * cfg.glow

    if cfg.scanlines > 0.0:
        arr[::3] *= 1.0 - cfg.scanlines * 0.5

    if cfg.vignette > 0.0:
        yy, xx = np.mgrid[0:height, 0:width]
        nx = (xx - width / 2.0) / max(1.0, width / 2.0)
        ny = (yy - height / 2.0) / max(1.0, height / 2.0)
        radius = np.sqrt(nx * nx + ny * ny) / np.sqrt(2.0)
        mask = 1.0 - cfg.vignette * 0.7 * np.clip(
            (radius - 0.45) / 0.55, 0.0, 1.0
        ) ** 1.5
        arr *= mask[..., None]

    return Image.fromarray(np.clip(arr, 0.0, 255.0).astype(np.uint8))


def _frame_to_image(
    frame: AsciiFrame,
    cfg: AsciiConfig,
    font: ImageFont.FreeTypeFont,
    cell_w: int,
    cell_h: int,
    size: tuple[int, int],
) -> Image.Image:
    """Нарисовать ASCII-кадр в обычное изображение (для MP4)."""
    width, height = size

    if frame.top is not None and cfg.color != "mono":
        # Полуячейки — это просто цветные прямоугольники 1 x 2 на ячейку.
        small = np.empty((frame.rows * 2, frame.cols, 3), dtype=np.uint8)
        small[0::2] = frame.top
        small[1::2] = frame.bottom
        return Image.fromarray(small).resize(
            (width, height), Image.Resampling.NEAREST
        )

    img = Image.new("RGB", size, (0, 0, 0))
    if cfg.color != "mono" and frame.top is None and cfg.bg_tint > 0.0:
        # Цветная подложка: заметно повышает насыщенность и читаемость
        # разреженных символов на тёмном фоне.
        background = np.clip(
            frame.colors.astype(np.float32) * cfg.bg_tint, 0.0, 255.0
        ).astype(np.uint8)
        img.paste(
            Image.fromarray(background).resize(size, Image.Resampling.NEAREST)
        )
    draw = ImageDraw.Draw(img)
    foreground = mono_color(cfg)

    if cfg.color == "mono" or frame.top is not None:
        for row, text in enumerate(frame.chars):
            draw.text((0, row * cell_h), text, font=font, fill=foreground)
        return img

    for row, (text, colors) in enumerate(zip(frame.chars, frame.colors)):
        y = row * cell_h
        start = 0
        length = len(text)
        while start < length:
            color = _rgb(colors[start])
            end = start + 1
            while end < length and _rgb(colors[end]) == color:
                end += 1
            draw.text(
                (start * cell_w, y), text[start:end], font=font, fill=color
            )
            start = end
    return img


def render_frame_image(
    frame: AsciiFrame, cfg: AsciiConfig, font_size: int = 16
) -> Image.Image:
    """Нарисовать кадр в обычное изображение (для PNG/MP4)."""
    if font_size < 1:
        raise ValueError("Размер шрифта должен быть положительным.")
    font = _load_font(font_size)
    cell_w, cell_h = _font_cell(font, font_size)
    size = (_even(frame.cols * cell_w), _even(frame.rows * cell_h))
    image = _frame_to_image(frame, cfg, font, cell_w, cell_h, size)
    return _apply_raster_effects(image, cfg, cell_h)


def play(
    source,
    cfg: AsciiConfig,
    fps: float | None = None,
    loop: bool = False,
    start: float = 0.0,
    end: float | None = None,
    fit: bool = True,
    mirror: bool = False,
) -> None:
    """Проиграть видео или камеру в терминале. q / Esc — выход."""
    cv2 = _cv2()
    enable_ansi()
    hide_cursor()

    is_camera = isinstance(source, int)
    local_cfg: AsciiConfig | None = None

    try:
        while True:
            cap = _open_capture(cv2, source)
            try:
                src_fps = _source_fps(cv2, cap)
                play_fps = float(fps or src_fps)
                if play_fps <= 0:
                    play_fps = DEFAULT_FPS

                if start > 0 and not is_camera:
                    cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000.0)

                frame_index = 0
                next_time = time.perf_counter()

                while True:
                    ok, bgr = cap.read()
                    if not ok:
                        break

                    if (
                        end is not None
                        and not is_camera
                        and start + frame_index / src_fps >= end
                    ):
                        break

                    image = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                    if mirror:
                        image = ImageOps.mirror(image)

                    if local_cfg is None:
                        local_cfg = (
                            fit_config_to_terminal(cfg, image.size) if fit else cfg
                        )

                    text = render_ansi(make_frame(image, local_cfg), local_cfg)
                    sys.stdout.write("\x1b[H" + text + "\x1b[0m\x1b[J")
                    sys.stdout.flush()

                    frame_index += 1
                    next_time += 1.0 / play_fps
                    delay = next_time - time.perf_counter()
                    if delay > 0:
                        time.sleep(delay)
                    else:
                        next_time = time.perf_counter()

                    if quit_pressed():
                        return
            finally:
                cap.release()

            if is_camera or not loop:
                break
    finally:
        show_cursor()
        sys.stdout.write("\x1b[0m\n")
        sys.stdout.flush()


def export_video(
    input_path: str | Path,
    output_path: str | Path,
    cfg: AsciiConfig,
    fps: float | None = None,
    start: float = 0.0,
    end: float | None = None,
    font_size: int = 16,
    max_frames: int | None = None,
) -> int:
    """Отрендерить ASCII-видео в MP4. Возвращает число кадров."""
    cv2 = _cv2()
    cap = _open_capture(cv2, str(input_path))

    try:
        src_fps = _source_fps(cv2, cap)
        out_fps = float(fps or src_fps)
        if out_fps <= 0:
            raise ValueError("FPS должен быть больше нуля.")

        if start > 0:
            cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000.0)

        ok, bgr = cap.read()
        if not ok:
            raise RuntimeError("Не удалось прочитать ни одного кадра видео.")

        height_px, width_px = bgr.shape[:2]
        cols, rows = grid_size(width_px, height_px, cfg)

        font = _load_font(font_size)
        cell_w, cell_h = _font_cell(font, font_size)
        canvas = (_even(cols * cell_w), _even(rows * cell_h))

        writer = cv2.VideoWriter(
            str(output_path),
            cv2.VideoWriter_fourcc(*"mp4v"),
            out_fps,
            canvas,
        )
        if not writer.isOpened():
            writer.release()
            raise RuntimeError(
                "Не удалось создать MP4. Проверьте, что путь доступен, "
                "а OpenCV собран с поддержкой FFmpeg."
            )

        frame_index = 0
        try:
            while ok:
                if (
                    end is not None
                    and start + frame_index / src_fps >= end
                ):
                    break
                if max_frames is not None and frame_index >= max_frames:
                    break

                image = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                ascii_frame = make_frame(image, cfg)
                rendered = _frame_to_image(
                    ascii_frame, cfg, font, cell_w, cell_h, canvas
                )
                rendered = _apply_raster_effects(rendered, cfg, cell_h)
                writer.write(
                    cv2.cvtColor(np.asarray(rendered), cv2.COLOR_RGB2BGR)
                )

                frame_index += 1
                ok, bgr = cap.read()
        finally:
            writer.release()

        return frame_index
    finally:
        cap.release()
