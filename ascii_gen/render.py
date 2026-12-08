"""Отрисовка ASCII-кадра: ANSI для терминала, чистый текст и HTML."""

from __future__ import annotations

import html
from functools import lru_cache

import numpy as np

from .core import AsciiConfig, AsciiFrame, mono_color

# Стандартная палитра ANSI: RGB и код цвета текста.
_ANSI16: tuple[tuple[tuple[int, int, int], int], ...] = (
    ((0, 0, 0), 30),
    ((128, 0, 0), 31),
    ((0, 128, 0), 32),
    ((128, 128, 0), 33),
    ((0, 0, 128), 34),
    ((128, 0, 128), 35),
    ((0, 128, 128), 36),
    ((192, 192, 192), 37),
    ((128, 128, 128), 90),
    ((255, 0, 0), 91),
    ((0, 255, 0), 92),
    ((255, 255, 0), 93),
    ((0, 0, 255), 94),
    ((255, 0, 255), 95),
    ((0, 255, 255), 96),
    ((255, 255, 255), 97),
)

# Полная палитра xterm-256: куб 6x6x6 и 24 оттенка серого.
_CUBE_LEVELS = (0, 95, 135, 175, 215, 255)
_ANSI256_RGB: tuple[tuple[int, int, int], ...] = tuple(
    (r, g, b)
    for r in _CUBE_LEVELS
    for g in _CUBE_LEVELS
    for b in _CUBE_LEVELS
) + tuple((v, v, v) for v in range(8, 239, 10))


def _linear_channel(value: float) -> float:
    c = value / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _rgb_to_lab(r: int, g: int, b: int) -> tuple[float, float, float]:
    """sRGB -> CIE L*a*b* (D65). Нужен для честного сравнения цветов."""
    rl = _linear_channel(r)
    gl = _linear_channel(g)
    bl = _linear_channel(b)
    x = (rl * 0.4124564 + gl * 0.3575761 + bl * 0.1804375) / 0.95047
    y = rl * 0.2126729 + gl * 0.7151522 + bl * 0.0721750
    z = (rl * 0.0193339 + gl * 0.1191920 + bl * 0.9503041) / 1.08883

    def pivot(value: float) -> float:
        if value > 0.008856:
            return value ** (1.0 / 3.0)
        return 7.787 * value + 16.0 / 116.0

    fx, fy, fz = pivot(x), pivot(y), pivot(z)
    return 116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz)


_ANSI16_LAB = np.array(
    [_rgb_to_lab(*color) for color, _ in _ANSI16], dtype=np.float32
)
_ANSI16_CODES = tuple(code for _, code in _ANSI16)
_ANSI256_LAB = np.array(
    [_rgb_to_lab(*color) for color in _ANSI256_RGB], dtype=np.float32
)


def render_text(frame: AsciiFrame) -> str:
    """Чистый текст без ANSI-кодов."""
    return frame.text


@lru_cache(maxsize=8192)
def rgb_to_ansi256(r: int, g: int, b: int) -> int:
    """Индекс ближайшего цвета xterm-256 в перцептивном пространстве Lab."""
    lab = np.array(_rgb_to_lab(r, g, b), dtype=np.float32)
    diff = _ANSI256_LAB - lab
    return 16 + int(np.argmin(np.einsum("ij,ij->i", diff, diff)))


@lru_cache(maxsize=8192)
def rgb_to_ansi16(r: int, g: int, b: int) -> int:
    """Код ближайшего цвета из базовой 16-цветной палитры ANSI."""
    lab = np.array(_rgb_to_lab(r, g, b), dtype=np.float32)
    diff = _ANSI16_LAB - lab
    index = int(np.argmin(np.einsum("ij,ij->i", diff, diff)))
    return _ANSI16_CODES[index]


@lru_cache(maxsize=16384)
def _fg_escape(r: int, g: int, b: int, mode: str) -> str:
    if mode == "truecolor":
        return f"\x1b[38;2;{r};{g};{b}m"
    if mode == "256":
        return f"\x1b[38;5;{rgb_to_ansi256(r, g, b)}m"
    if mode == "16":
        return f"\x1b[{rgb_to_ansi16(r, g, b)}m"
    return ""


@lru_cache(maxsize=16384)
def _pair_escape(
    tr: int, tg: int, tb: int, br: int, bg: int, bb: int, mode: str
) -> str:
    if mode == "truecolor":
        return f"\x1b[38;2;{tr};{tg};{tb};48;2;{br};{bg};{bb}m"
    if mode == "256":
        fg = rgb_to_ansi256(tr, tg, tb)
        bg = rgb_to_ansi256(br, bg, bb)
        return f"\x1b[38;5;{fg};48;5;{bg}m"
    if mode == "16":
        # Для фона коды 30..37 и 90..97 превращаются в 40..47 и 100..107.
        fg = rgb_to_ansi16(tr, tg, tb)
        back = rgb_to_ansi16(br, bg, bb) + 10
        return f"\x1b[{fg};{back}m"
    return ""


def render_ansi(frame: AsciiFrame, cfg: AsciiConfig) -> str:
    """Кадр с ANSI-цветами для терминала."""
    if frame.top is not None and cfg.color != "mono":
        return _render_blocks_ansi(frame, cfg)
    return _render_chars_ansi(frame, cfg)


def _render_chars_ansi(frame: AsciiFrame, cfg: AsciiConfig) -> str:
    if cfg.color == "mono":
        return frame.text

    tinted = cfg.bg_tint > 0.0
    if tinted:
        background = np.clip(
            frame.colors.astype(np.float32) * cfg.bg_tint, 0.0, 255.0
        ).astype(np.uint8)

    lines: list[str] = []
    for row_index, (row, colors) in enumerate(zip(frame.chars, frame.colors)):
        parts: list[str] = []
        last_escape: str | None = None
        for col, (char, color) in enumerate(zip(row, colors)):
            if tinted:
                bg = background[row_index, col]
                escape = _pair_escape(
                    int(color[0]),
                    int(color[1]),
                    int(color[2]),
                    int(bg[0]),
                    int(bg[1]),
                    int(bg[2]),
                    cfg.color,
                )
            else:
                escape = _fg_escape(
                    int(color[0]), int(color[1]), int(color[2]), cfg.color
                )
            if escape != last_escape:
                parts.append(escape)
                last_escape = escape
            parts.append(char)
        parts.append("\x1b[0m")
        lines.append("".join(parts))
    return "\n".join(lines)


def _render_blocks_ansi(frame: AsciiFrame, cfg: AsciiConfig) -> str:
    assert frame.top is not None and frame.bottom is not None
    lines: list[str] = []
    for row in range(frame.rows):
        parts: list[str] = []
        last_escape: str | None = None
        for col in range(frame.cols):
            top = frame.top[row, col]
            bottom = frame.bottom[row, col]
            escape = _pair_escape(
                int(top[0]),
                int(top[1]),
                int(top[2]),
                int(bottom[0]),
                int(bottom[1]),
                int(bottom[2]),
                cfg.color,
            )
            if escape != last_escape:
                parts.append(escape)
                last_escape = escape
            parts.append("▀")
        parts.append("\x1b[0m")
        lines.append("".join(parts))
    return "\n".join(lines)


def _hex(color: np.ndarray) -> str:
    return "#{:02x}{:02x}{:02x}".format(
        int(color[0]), int(color[1]), int(color[2])
    )


def render_html(
    frame: AsciiFrame, cfg: AsciiConfig, title: str = "ASCII art"
) -> str:
    """Автономная HTML-страница с ASCII-артом."""
    body = render_html_fragment(frame, cfg)
    safe_title = html.escape(title)

    fx_css = ""
    if cfg.scanlines > 0.0:
        alpha = min(0.65, cfg.scanlines * 0.55)
        fx_css += f"""
  .screen::before {{
    content: ""; position: absolute; inset: 0; z-index: 1;
    border-radius: 10px; pointer-events: none;
    background: repeating-linear-gradient(
      to bottom, rgba(0, 0, 0, {alpha:.3f}) 0 1px, transparent 1px 3px);
  }}"""
    if cfg.vignette > 0.0:
        alpha = min(0.9, cfg.vignette * 0.8)
        fx_css += f"""
  .screen::after {{
    content: ""; position: absolute; inset: 0; z-index: 1;
    border-radius: 10px; pointer-events: none;
    background: radial-gradient(
      ellipse at center, transparent 42%, rgba(0, 0, 0, {alpha:.3f}) 100%);
  }}"""

    glow_css = ""
    if cfg.glow > 0.0:
        radius = round(2 + cfg.glow * 7)
        glow_css = f"""
  pre.ascii, pre.ascii span {{ text-shadow: 0 0 {radius}px currentColor; }}"""

    return f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{safe_title}</title>
<style>
  :root {{ color-scheme: dark; }}
  html, body {{ margin: 0; min-height: 100%; background: #05070d; }}
  body {{
    display: flex; justify-content: center; align-items: flex-start;
    padding: 24px; box-sizing: border-box;
  }}
  .screen {{
    position: relative; display: inline-block;
    max-width: calc(100vw - 48px);
  }}
  pre.ascii {{
    position: relative; z-index: 0;
    margin: 0; padding: 18px 22px;
    background: #000; color: #e6edf3;
    border: 1px solid #1f2937; border-radius: 10px;
    box-shadow: 0 12px 40px rgba(0, 0, 0, .55);
    max-width: 100%; box-sizing: border-box;
    font-family: "Cascadia Mono", "Consolas", "DejaVu Sans Mono",
                 "Liberation Mono", monospace;
    font-size: 12px; line-height: 1.0; letter-spacing: 0;
    font-variant-ligatures: none; white-space: pre; overflow: auto;
  }}{fx_css}{glow_css}
</style>
</head>
<body><div class="screen"><pre class="ascii">{body}</pre></div></body>
</html>"""


def render_html_fragment(frame: AsciiFrame, cfg: AsciiConfig) -> str:
    """HTML-содержимое ASCII-арта без страницы и стилей."""
    if frame.top is not None and cfg.color != "mono":
        return _html_blocks(frame)
    return _html_chars(frame, cfg)



def _html_chars(frame: AsciiFrame, cfg: AsciiConfig) -> str:
    if cfg.color == "mono":
        text = html.escape(frame.text)
        if cfg.tint != "none" and cfg.tint_strength > 0.0:
            color = _hex(mono_color(cfg))
            return f'<span style="color:{color}">{text}</span>'
        return text

    tinted = cfg.bg_tint > 0.0
    lines: list[str] = []
    for row, colors in zip(frame.chars, frame.colors):
        parts: list[str] = []
        start = 0
        length = len(row)
        while start < length:
            color = colors[start]
            end = start + 1
            while end < length and np.array_equal(colors[end], color):
                end += 1
            text = html.escape(row[start:end])
            style = f"color:{_hex(color)}"
            if tinted:
                background = np.clip(
                    color.astype(np.float32) * cfg.bg_tint, 0.0, 255.0
                ).astype(np.uint8)
                style += f";background:{_hex(background)}"
            parts.append(f'<span style="{style}">{text}</span>')
            start = end
        lines.append("".join(parts))
    return "\n".join(lines)


def _html_blocks(frame: AsciiFrame) -> str:
    assert frame.top is not None and frame.bottom is not None
    lines: list[str] = []
    for row in range(frame.rows):
        parts: list[str] = []
        start = 0
        while start < frame.cols:
            top = frame.top[row, start]
            bottom = frame.bottom[row, start]
            end = start + 1
            while (
                end < frame.cols
                and np.array_equal(frame.top[row, end], top)
                and np.array_equal(frame.bottom[row, end], bottom)
            ):
                end += 1
            style = f"color:{_hex(top)};background:{_hex(bottom)}"
            parts.append(
                f'<span style="{style}">{html.escape("▀" * (end - start))}</span>'
            )
            start = end
        lines.append("".join(parts))
    return "\n".join(lines)
