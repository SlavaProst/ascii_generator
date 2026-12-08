"""Собрать картинку-витрину docs/preview.png из пресетов мини-приложения."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ascii_gen.core import AsciiConfig, make_frame
from ascii_gen.video import render_frame_image

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples" / "sample.png"
OUTPUT = ROOT / "docs" / "preview.png"

PRESETS = [
    (
        "Терминал",
        dict(
            width=150, edge=0.5, gamma=0.82, boost=0.22, bg_tint=0.34,
            saturation=0.9, contrast=1.12, structure=0.3,
            tint="green", tint_strength=0.88, posterize=0.5,
            scanlines=0.34, vignette=0.32, glow=0.36,
        ),
    ),
    (
        "Янтарь",
        dict(
            width=150, edge=0.5, gamma=0.8, boost=0.26, bg_tint=0.32,
            saturation=0.9, contrast=1.12, structure=0.28,
            tint="amber", tint_strength=0.9, posterize=0.56,
            scanlines=0.3, vignette=0.3, glow=0.34,
        ),
    ),
    (
        "CRT",
        dict(
            width=150, edge=0.55, gamma=0.76, boost=0.24, bg_tint=0.26,
            saturation=1.3, contrast=1.1, structure=0.22,
            tint="none", tint_strength=0.0, posterize=0.28,
            scanlines=0.44, vignette=0.38, glow=0.44,
        ),
    ),
    (
        "Неон",
        dict(
            width=150, edge=0.3, gamma=0.62, boost=0.32, bg_tint=0.36,
            saturation=1.55, contrast=1.05, structure=0.15,
            tint="magenta", tint_strength=0.22, posterize=0.18,
            scanlines=0.2, vignette=0.24, glow=0.3,
        ),
    ),
]


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def build() -> Image.Image:
    source = Image.open(SOURCE).convert("RGB")
    width = 580
    caption = 30
    font = _font(15)
    panels = []
    for label, options in PRESETS:
        cfg = AsciiConfig(**options)
        art = render_frame_image(make_frame(source, cfg), cfg, font_size=16)
        art = art.resize(
            (width, round(art.height * width / art.width)),
            Image.Resampling.LANCZOS,
        )
        panel = Image.new("RGB", (width, art.height + caption), (11, 14, 20))
        panel.paste(art, (0, caption))
        ImageDraw.Draw(panel).text(
            (8, 7), label, fill=(255, 183, 107), font=font
        )
        panels.append(panel)

    gap = 14
    height = max(panel.height for panel in panels)
    canvas = Image.new(
        "RGB",
        (width * 2 + gap * 3, height * 2 + gap * 3),
        (5, 7, 13),
    )
    for index, panel in enumerate(panels):
        x = gap + (index % 2) * (width + gap)
        y = gap + (index // 2) * (height + gap)
        canvas.paste(panel, (x, y))
    return canvas


if __name__ == "__main__":
    OUTPUT.parent.mkdir(exist_ok=True)
    image = build()
    image.save(OUTPUT, optimize=True)
    print(f"Готово: {OUTPUT} ({image.width}x{image.height})")
