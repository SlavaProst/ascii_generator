"""Ядро ASCII-генератора: превращает изображение в сетку символов и цветов."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageFilter

# Наборы символов записаны от плотных (тёмных) к разреженным (светлым).
RAMPS: dict[str, str] = {
    "standard": "@%#*+=-:. ",
    "detailed": (
        "$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\\|()1{}[]?-_+~<>i!lI;:,\"^`'. "
    ),
    "blocks": "█▓▒░ ",
    "simple": "#*+=-:. ",
    "minimal": "@:. ",
    "binary": "@ ",
}
DEFAULT_RAMP = "standard"
COLOR_MODES = ("mono", "16", "256", "truecolor")
STYLES = ("chars", "blocks")

# Для режима blocks без цвета: тёмное -> пробел, светлое -> плотный блок.
SHADE_RAMP = " ░▒▓█"

# Фосфорные палитры: цвет тени и цвет максимума.
# Это главный «терминальный» акцент: он окрашивает кадр целиком,
# но сохраняет распределение яркости исходника.
TINTS: dict[str, tuple[tuple[int, int, int], tuple[int, int, int]]] = {
    "none": ((0, 0, 0), (255, 255, 255)),
    "green": ((2, 22, 9), (108, 255, 174)),
    "amber": ((28, 11, 0), (255, 190, 82)),
    "ice": ((2, 16, 40), (128, 232, 255)),
    "magenta": ((22, 0, 32), (255, 92, 214)),
    "sepia": ((30, 20, 10), (246, 222, 178)),
}
TINT_MODES = tuple(TINTS)

_BAYER4 = np.array(
    [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]],
    dtype=np.float32,
) / 16.0 - 0.5


def resolve_ramp(value: str) -> str:
    """Вернуть набор символов по имени пресета или использовать строку как есть."""
    preset = RAMPS.get(value.lower())
    if preset is not None:
        return preset
    if not value:
        raise ValueError("Набор символов не может быть пустым.")
    return value


@dataclass
class AsciiConfig:
    """Настройки преобразования изображения в ASCII."""

    width: int = 100
    aspect: float = 0.5
    color: str = "truecolor"
    ramp: str = RAMPS[DEFAULT_RAMP]
    invert: bool = False
    gamma: float = 0.72
    dither: bool = False
    style: str = "chars"
    boost: float = 0.2
    bg_tint: float = 0.22
    edge: float = 0.35
    saturation: float = 1.0
    contrast: float = 1.06
    structure: float = 0.25
    tint: str = "green"
    tint_strength: float = 0.22
    posterize: float = 0.12
    scanlines: float = 0.22
    vignette: float = 0.16
    glow: float = 0.16

    def __post_init__(self) -> None:
        if self.width < 1:
            raise ValueError("Ширина должна быть положительным числом.")
        if self.aspect <= 0:
            raise ValueError("Соотношение сторон символа должно быть больше нуля.")
        if self.color not in COLOR_MODES:
            raise ValueError(
                f"Неизвестный режим цвета: {self.color!r}. "
                f"Доступно: {', '.join(COLOR_MODES)}."
            )
        if self.style not in STYLES:
            raise ValueError(
                f"Неизвестный стиль: {self.style!r}. "
                f"Доступно: {', '.join(STYLES)}."
            )
        if self.gamma <= 0:
            raise ValueError("Гамма должна быть больше нуля.")
        if not 0.0 <= self.boost <= 1.0:
            raise ValueError("Осветление цвета должно быть в диапазоне 0..1.")
        if not 0.0 <= self.bg_tint <= 1.0:
            raise ValueError("Подложка цвета должна быть в диапазоне 0..1.")
        if not 0.0 <= self.edge <= 1.0:
            raise ValueError("Усиление контуров должно быть в диапазоне 0..1.")
        if not 0.0 <= self.saturation <= 3.0:
            raise ValueError("Насыщенность должна быть в диапазоне 0..3.")
        if not 0.5 <= self.contrast <= 3.0:
            raise ValueError("Контраст должен быть в диапазоне 0.5..3.")
        if not 0.0 <= self.structure <= 1.0:
            raise ValueError("Структурные символы должны быть в диапазоне 0..1.")
        if self.tint not in TINTS:
            raise ValueError(
                f"Неизвестная палитра: {self.tint!r}. "
                f"Доступно: {', '.join(TINT_MODES)}."
            )
        if not 0.0 <= self.tint_strength <= 1.0:
            raise ValueError("Сила палитры должна быть в диапазоне 0..1.")
        if not 0.0 <= self.posterize <= 1.0:
            raise ValueError("Постеризация должна быть в диапазоне 0..1.")
        if not 0.0 <= self.scanlines <= 1.0:
            raise ValueError("Сканлайны должны быть в диапазоне 0..1.")
        if not 0.0 <= self.vignette <= 1.0:
            raise ValueError("Виньетка должна быть в диапазоне 0..1.")
        if not 0.0 <= self.glow <= 1.0:
            raise ValueError("Свечение должно быть в диапазоне 0..1.")
        if not self.ramp:
            raise ValueError("Набор символов не может быть пустым.")

    @property
    def effective_ramp(self) -> str:
        # Терминал по умолчанию тёмный, поэтому светлое должно быть плотным.
        return self.ramp if self.invert else self.ramp[::-1]


@dataclass
class AsciiFrame:
    """Готовый ASCII-кадр: строки символов и цвет каждой ячейки."""

    cols: int
    rows: int
    chars: list[str]
    colors: np.ndarray
    # Для стиля blocks: цвет верхней и нижней половинки ячейки.
    top: np.ndarray | None = None
    bottom: np.ndarray | None = None

    @property
    def text(self) -> str:
        return "\n".join(self.chars)


def to_rgb(img: Image.Image) -> Image.Image:
    """Привести изображение к RGB, заменив прозрачность чёрным фоном."""
    has_alpha = img.mode in ("RGBA", "LA") or (
        img.mode == "P" and "transparency" in img.info
    )
    if has_alpha:
        rgba = img.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (0, 0, 0, 255))
        return Image.alpha_composite(background, rgba).convert("RGB")
    return img.convert("RGB")


def grid_size(img_w: int, img_h: int, cfg: AsciiConfig) -> tuple[int, int]:
    """Размер сетки в символах с поправкой на вытянутость символов терминала."""
    if img_w < 1 or img_h < 1:
        raise ValueError("Изображение пустое.")
    cols = cfg.width
    rows = max(1, round(img_h / img_w * cols * cfg.aspect))
    return cols, rows


def _resize_rgb(img: Image.Image, cols: int, rows: int) -> np.ndarray:
    source = to_rgb(img)
    # При уменьшении усредняем площади (без резких гало от Lanczos),
    # при увеличении сохраняем чёткость.
    if source.width > cols or source.height > rows:
        resample = Image.Resampling.BOX
    else:
        resample = Image.Resampling.LANCZOS
    small = source.resize((cols, rows), resample)
    return np.asarray(small, dtype=np.uint8)


def _luminance(rgb: np.ndarray) -> np.ndarray:
    """Яркость по Rec.709, результат в диапазоне 0..1."""
    arr = rgb.astype(np.float32)
    lum = arr[..., 0] * 0.2126 + arr[..., 1] * 0.7152 + arr[..., 2] * 0.0722
    return lum / 255.0


def _prepare_lum(rgb: np.ndarray, cfg: AsciiConfig) -> np.ndarray:
    lum = _luminance(rgb)
    if cfg.contrast != 1.0:
        # Глобальный контраст вокруг середины: на малой ширине
        # помогает разделить близкие по яркости области.
        lum = np.clip((lum - 0.5) * cfg.contrast + 0.5, 0.0, 1.0)
    if cfg.edge > 0.0:
        # Unsharp mask по сетке ячеек: светлая сторона контура становится
        # плотнее, тёмная — разреженнее. Так границы читаются даже там,
        # где средняя яркость соседних областей почти одинаковая.
        image = Image.fromarray(
            np.clip(lum * 255.0, 0.0, 255.0).astype(np.uint8), mode="L"
        )
        blurred = np.asarray(
            image.filter(ImageFilter.GaussianBlur(radius=1.1)),
            dtype=np.float32,
        ) / 255.0
        lum = np.clip(lum + cfg.edge * 1.7 * (lum - blurred), 0.0, 1.0)
    if cfg.gamma != 1.0:
        lum = np.power(lum, cfg.gamma)
    return lum


def _map_chars(lum: np.ndarray, ramp: str, dither: bool) -> list[str]:
    levels = len(ramp)
    if levels == 1:
        return [ramp[0] * lum.shape[1] for _ in range(lum.shape[0])]

    if dither:
        h, w = lum.shape
        tile = np.tile(_BAYER4, (h // 4 + 1, w // 4 + 1))[:h, :w]
        lum = np.clip(lum + tile / (levels - 1), 0.0, 1.0)

    indices = np.clip(np.rint(lum * (levels - 1)).astype(np.int32), 0, levels - 1)
    table = np.array(list(ramp), dtype="<U1")
    return ["".join(row) for row in table[indices]]


def _saturate_colors(rgb: np.ndarray, saturation: float) -> np.ndarray:
    """Изменить насыщенность, сохранив яркость и оттенок."""
    if abs(saturation - 1.0) < 1e-3:
        return rgb
    arr = rgb.astype(np.float32)
    gray = _luminance(rgb)[..., None] * 255.0
    return np.clip(
        gray + (arr - gray) * saturation, 0.0, 255.0
    ).astype(np.uint8)


def _boost_colors(rgb: np.ndarray, boost: float) -> np.ndarray:
    """Осветлить цвета, сохраняя оттенок и насыщенность.

    В отличие от подмешивания белого, здесь растягивается яркость (HSV V),
    поэтому синий остаётся синим, а не становится серо-голубым.
    """
    if boost <= 0.0:
        return rgb
    arr = rgb.astype(np.float32)
    max_channel = arr.max(axis=-1, keepdims=True)
    scale = np.where(
        max_channel > 0.0,
        (max_channel + boost * (255.0 - max_channel))
        / np.maximum(max_channel, 1e-6),
        1.0,
    )
    return np.clip(arr * scale, 0.0, 255.0).astype(np.uint8)


def _tint_colors(rgb: np.ndarray, tint: str, strength: float) -> np.ndarray:
    """Перекрасить кадр в фосфорную палитру, сохранив яркость."""
    if tint == "none" or strength <= 0.0:
        return rgb
    shadow = np.array(TINTS[tint][0], dtype=np.float32)
    highlight = np.array(TINTS[tint][1], dtype=np.float32)
    lum = _luminance(rgb)[..., None]
    palette = shadow + (highlight - shadow) * lum
    mixed = (
        rgb.astype(np.float32) * (1.0 - strength) + palette * strength
    )
    return np.clip(mixed, 0.0, 255.0).astype(np.uint8)


def _posterize_colors(rgb: np.ndarray, amount: float) -> np.ndarray:
    """Уменьшить число цветовых уровней — эффект ограниченной палитры."""
    if amount <= 0.0:
        return rgb
    levels = max(2, round(16.0 - amount * 14.0))
    step = 255.0 / (levels - 1)
    arr = np.round(rgb.astype(np.float32) / step) * step
    return np.clip(arr, 0.0, 255.0).astype(np.uint8)


def _style_colors(rgb: np.ndarray, cfg: AsciiConfig) -> np.ndarray:
    """Полный цветовой конвейер: насыщенность, яркость, палитра, постеризация."""
    colors = _saturate_colors(rgb, cfg.saturation)
    colors = _boost_colors(colors, cfg.boost)
    colors = _tint_colors(colors, cfg.tint, cfg.tint_strength)
    return _posterize_colors(colors, cfg.posterize)


def mono_color(cfg: AsciiConfig) -> tuple[int, int, int]:
    """Цвет символов для монохромного растра и HTML."""
    base = np.array((235.0, 240.0, 245.0), dtype=np.float32)
    if cfg.tint != "none" and cfg.tint_strength > 0.0:
        highlight = np.array(TINTS[cfg.tint][1], dtype=np.float32)
        base = base * (1.0 - cfg.tint_strength) + highlight * cfg.tint_strength
    return tuple(int(value) for value in np.clip(base, 0.0, 255.0))


def _enhance_structure(
    image: Image.Image,
    base_chars: list[str],
    lum: np.ndarray,
    cfg: AsciiConfig,
) -> list[str]:
    """Заменить часть символов на направленные штрихи контуров.

    Тензор структуры считается по увеличенной копии исходника, поэтому
    направление контура не зависит от того, насколько крупная сетка
    получилась. На малой ширине это возвращает форму, которую не может
    передать одна градация яркости.
    """
    if cfg.structure <= 0.0 or not base_chars:
        return base_chars

    rows, cols = lum.shape
    # Двухкратного увеличения достаточно: штрих всё равно один на
    # ячейку, а тензор по 4x стоит вчетверо дороже на широкой сетке.
    scale = 2
    big = _resize_rgb(image, cols * scale, rows * scale)
    big_lum = _luminance(big)
    smoothed = Image.fromarray(
        np.clip(big_lum * 255.0, 0.0, 255.0).astype(np.uint8), mode="L"
    ).filter(ImageFilter.GaussianBlur(radius=1.2))
    big_lum = np.asarray(smoothed, dtype=np.float32) / 255.0

    padded = np.pad(big_lum, 1, mode="edge")
    gx = (
        padded[:-2, 2:]
        + 2.0 * padded[1:-1, 2:]
        + padded[2:, 2:]
        - padded[:-2, :-2]
        - 2.0 * padded[1:-1, :-2]
        - padded[2:, :-2]
    ) / 8.0
    gy = (
        padded[2:, :-2]
        + 2.0 * padded[2:, 1:-1]
        + padded[2:, 2:]
        - padded[:-2, :-2]
        - 2.0 * padded[:-2, 1:-1]
        - padded[:-2, 2:]
    ) / 8.0

    def cell_sums(values: np.ndarray) -> np.ndarray:
        return values.reshape(rows, scale, cols, scale).sum(axis=(1, 3))

    jxx = cell_sums(gx * gx)
    jyy = cell_sums(gy * gy)
    jxy = cell_sums(gx * gy)
    trace = jxx + jyy
    spread = np.sqrt((jxx - jyy) ** 2 + 4.0 * jxy * jxy)
    coherence = spread / np.maximum(trace, 1e-9)
    magnitude = np.sqrt(np.maximum((trace + spread) * 0.5, 0.0))
    angle = 0.5 * np.arctan2(2.0 * jxy, jxx - jyy)

    # На малой ширине ячеек меньше, поэтому доля контурных символов выше.
    # На большой ширине хватает тона, поэтому штрихи только подчёркивают
    # самые сильные границы и не превращают текст в шум.
    if cols < 100:
        fraction = cfg.structure * 0.24
    elif cols < 160:
        fraction = cfg.structure * 0.11
    else:
        fraction = cfg.structure * 0.05
    if fraction <= 0.0:
        return base_chars

    # Штрихи рисуем только на средних тонах: яркие буквы и мелкие
    # блики должны оставаться символами, иначе надпись рассыпается.
    # Локальная средняя яркость помогает отличить крупный контур
    # пейзажа от кромки яркой надписи.
    context = np.asarray(
        Image.fromarray(
            np.clip(lum * 255.0, 0.0, 255.0).astype(np.uint8), mode="L"
        ).filter(ImageFilter.GaussianBlur(radius=1.6)),
        dtype=np.float32,
    ) / 255.0
    eligible = (
        (lum > 0.03)
        & (lum < 0.45)
        & (context < 0.38)
        & (coherence >= 0.45)
    )
    if not eligible.any():
        return base_chars
    cutoff = np.quantile(magnitude[eligible], 1.0 - fraction)
    mask = eligible & (magnitude >= cutoff) & (magnitude > 1e-5)
    if not mask.any():
        return base_chars

    # Направление градиента перпендикулярно контуру: горизонтальный
    # градиент рисуем вертикальным штрихом и наоборот.
    vx = np.cos(angle)
    vy = np.sin(angle)
    ax = np.abs(vx)
    ay = np.abs(vy)
    glyphs = np.where(ax >= ay, "|", "-")
    diagonal = np.minimum(ax, ay) > 0.55 * np.maximum(ax, ay)
    glyphs = np.where(diagonal & (vx * vy > 0.0), "/", glyphs)
    glyphs = np.where(diagonal & (vx * vy <= 0.0), "\\", glyphs)

    table = np.array([list(row) for row in base_chars], dtype="<U1")
    table[mask] = glyphs[mask]
    return ["".join(row) for row in table]


def make_frame(img: Image.Image, cfg: AsciiConfig) -> AsciiFrame:
    """Преобразовать изображение в ASCII-кадр."""
    if img.width < 1 or img.height < 1:
        raise ValueError("Изображение пустое.")

    cols, rows = grid_size(img.width, img.height, cfg)

    if cfg.style == "blocks":
        # Каждый символ — две вертикальные полуячейки: верхняя и нижняя.
        rgb = _resize_rgb(img, cols, rows * 2)
        top = _style_colors(np.ascontiguousarray(rgb[0::2]), cfg)
        bottom = _style_colors(np.ascontiguousarray(rgb[1::2]), cfg)
        average = (
            (top.astype(np.uint16) + bottom.astype(np.uint16)) // 2
        ).astype(np.uint8)
        shade_ramp = SHADE_RAMP[::-1] if cfg.invert else SHADE_RAMP
        chars = _map_chars(_prepare_lum(average, cfg), shade_ramp, cfg.dither)
        return AsciiFrame(cols, rows, chars, average, top, bottom)

    rgb = _resize_rgb(img, cols, rows)
    lum = _prepare_lum(rgb, cfg)
    chars = _map_chars(lum, cfg.effective_ramp, cfg.dither)
    chars = _enhance_structure(img, chars, _luminance(rgb), cfg)
    colors = _style_colors(rgb, cfg)
    return AsciiFrame(cols, rows, chars, colors)
