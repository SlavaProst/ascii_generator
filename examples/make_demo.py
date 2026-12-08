"""Создаёт примеры: examples/sample.png и examples/demo.mp4."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass


def _font(name: str, size: int):
    try:
        return ImageFont.truetype(name, size)
    except OSError:
        return ImageFont.load_default()


def make_sample_image() -> None:
    width, height = 900, 560
    y, x = np.mgrid[0:height, 0:width]
    xn = x / (width - 1)
    yn = y / (height - 1)

    top = np.array([18, 30, 82], dtype=np.float32)
    bottom = np.array([255, 150, 76], dtype=np.float32)
    blend = (yn[..., None] ** 1.25)
    pixels = top * (1 - blend) + bottom * blend

    # Мягкие облака, чтобы в ASCII появились светлые полутона.
    clouds = (
        (0.20, 0.29, 0.17, 0.055, 0.55),
        (0.44, 0.21, 0.20, 0.045, 0.35),
        (0.82, 0.33, 0.13, 0.040, 0.30),
    )
    for cx, cy, rx, ry, strength in clouds:
        distance = ((xn - cx) / rx) ** 2 + ((yn - cy) / ry) ** 2
        cloud = np.clip(1.0 - distance, 0.0, 1.0)[..., None] ** 1.8
        pixels = pixels * (1 - cloud * strength) + np.array(
            [255, 235, 235], dtype=np.float32
        ) * cloud * strength

    rng = np.random.default_rng(7)
    for _ in range(140):
        sx = int(rng.integers(0, width))
        sy = int(rng.integers(0, int(height * 0.55)))
        brightness = float(rng.uniform(0.35, 1.0))
        star = np.array([255, 252, 225], dtype=np.float32)
        pixels[sy, sx] = pixels[sy, sx] * (1 - brightness) + star * brightness

    # Солнце и мягкое свечение вокруг него.
    distance = (xn - 0.72) ** 2 + (yn - 0.56) ** 2
    pixels[distance < 0.0085] = [255, 244, 205]
    glow = np.clip(1.0 - distance / 0.11, 0.0, 1.0)[..., None] ** 2
    pixels = pixels * (1 - glow * 0.6) + np.array([255, 190, 120]) * glow * 0.6

    image = Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(image)

    draw.polygon(
        [
            (0, height), (0, 365), (120, 255), (235, 345), (370, 235),
            (500, 350), (640, 265), (760, 350), (900, 300), (900, height),
        ],
        fill=(38, 34, 72),
    )
    draw.polygon(
        [
            (0, height), (0, 450), (170, 390), (320, 455), (470, 395),
            (650, 460), (790, 410), (900, 440), (900, height),
        ],
        fill=(14, 12, 30),
    )

    font = _font("arialbd.ttf", 58)

    draw.text((48, 42), "SUNSET", font=font, fill=(255, 245, 230))
    draw.text(
        (52, 112),
        "ASCII ART GENERATOR",
        font=_font("arial.ttf", 24),
        fill=(255, 214, 170),
    )

    image.save(HERE / "sample.png")
    print(f"Создано: {HERE / 'sample.png'}")


def make_demo_video() -> None:
    import cv2

    width, height = 640, 360
    fps = 24
    seconds = 4
    output = HERE / "demo.mp4"

    writer = cv2.VideoWriter(
        str(output),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (width, height),
    )
    if not writer.isOpened():
        raise SystemExit("Не удалось создать demo.mp4 (нет кодека mp4v).")

    yy, xx = np.mgrid[0:height, 0:width]
    colors = [
        (90, 220, 255),
        (255, 170, 90),
        (200, 120, 255),
        (120, 255, 170),
        (255, 120, 160),
    ]

    for index in range(fps * seconds):
        t = index / fps
        wave = 0.5 + 0.5 * np.sin(xx / width * 7.0 + t * 2.2)
        pixels = np.zeros((height, width, 3), dtype=np.float32)
        pixels[..., 0] = 18 + 55 * wave + 25 * (yy / height)
        pixels[..., 1] = 10 + 28 * wave
        pixels[..., 2] = 55 + 85 * (1 - yy / height) + 30 * wave

        for k, color in enumerate(colors):
            angle = t * 1.5 + k * 2 * math.pi / len(colors)
            cx = int(width / 2 + 210 * math.cos(angle))
            cy = int(height / 2 + 105 * math.sin(angle))
            cv2.circle(
                pixels, (cx, cy), 24, color, -1, lineType=cv2.LINE_AA
            )

        cv2.circle(
            pixels, (width - 105, 85), 52, (120, 225, 255), -1,
            lineType=cv2.LINE_AA,
        )
        frame = np.clip(pixels, 0, 255).astype(np.uint8)
        cv2.putText(
            frame,
            "ASCII VIDEO",
            (36, height - 28),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (238, 240, 245),
            2,
            cv2.LINE_AA,
        )
        writer.write(frame)

    writer.release()
    print(f"Создано: {output}")


if __name__ == "__main__":
    make_sample_image()
    make_demo_video()
