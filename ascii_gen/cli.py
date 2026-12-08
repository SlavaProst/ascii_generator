"""Командная строка ASCII-генератора."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from . import __version__
from .core import (
    COLOR_MODES,
    RAMPS,
    STYLES,
    TINT_MODES,
    AsciiConfig,
    make_frame,
    resolve_ramp,
)
from .render import render_ansi, render_html, render_text
from .terminal import enable_ansi, fit_config_to_terminal
from .video import export_video, play


def _add_common(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("параметры ASCII")
    group.add_argument(
        "-w",
        "--width",
        type=int,
        default=100,
        help="ширина в символах (по умолчанию 100)",
    )
    group.add_argument(
        "-c",
        "--color",
        choices=COLOR_MODES,
        default="truecolor",
        help="режим цвета (по умолчанию truecolor)",
    )
    group.add_argument(
        "-r",
        "--ramp",
        default="standard",
        metavar="ПРЕСЕТ|СИМВОЛЫ",
        help="пресет символов или своя строка от плотных к разреженным",
    )
    group.add_argument(
        "--style",
        choices=STYLES,
        default="chars",
        help="chars — символы, blocks — цветные полублоки ▀",
    )
    group.add_argument(
        "--invert",
        action="store_true",
        help="поменять полярность: тёмное станет плотным (для светлого фона)",
    )
    group.add_argument(
        "--gamma",
        type=float,
        default=0.72,
        help="гамма-коррекция яркости (по умолчанию 0.72 — мягче тени)",
    )
    group.add_argument(
        "--dither",
        action="store_true",
        help="добавить упорядоченный дизеринг (плавные градиенты)",
    )
    group.add_argument(
        "--boost",
        type=float,
        default=0.2,
        metavar="0..1",
        help="осветление цвета с сохранением оттенка, 0..1 (по умолчанию 0.2)",
    )
    group.add_argument(
        "--bg-tint",
        type=float,
        default=0.22,
        metavar="0..1",
        help="цветная подложка под символами, 0..1 (0 — чистый чёрный фон)",
    )
    group.add_argument(
        "--edge",
        type=float,
        default=0.35,
        metavar="0..1",
        help="усиление контуров, 0..1 (по умолчанию 0.35)",
    )
    group.add_argument(
        "--saturation",
        type=float,
        default=1.0,
        metavar="0..3",
        help="насыщенность цвета, 1 — как в оригинале (по умолчанию 1.0)",
    )
    group.add_argument(
        "--contrast",
        type=float,
        default=1.06,
        metavar="0.5..3",
        help="контраст яркости вокруг середины (по умолчанию 1.06)",
    )
    group.add_argument(
        "--structure",
        type=float,
        default=0.25,
        metavar="0..1",
        help="доля направленных штрихов на контурах, 0..1 (по умолчанию 0.25)",
    )
    group.add_argument(
        "--tint",
        choices=TINT_MODES,
        default="green",
        help="фосфорная палитра: green, amber, ice, magenta, sepia",
    )
    group.add_argument(
        "--tint-strength",
        type=float,
        default=0.22,
        metavar="0..1",
        help="сила фосфорной палитры, 0..1 (по умолчанию 0.22)",
    )
    group.add_argument(
        "--posterize",
        type=float,
        default=0.12,
        metavar="0..1",
        help="ограничение палитры цветов, 0..1 (по умолчанию 0.12)",
    )
    group.add_argument(
        "--scanlines",
        type=float,
        default=0.22,
        metavar="0..1",
        help="сканлайны в PNG/HTML/MP4, 0..1 (по умолчанию 0.22)",
    )
    group.add_argument(
        "--vignette",
        type=float,
        default=0.16,
        metavar="0..1",
        help="затемнение краёв в PNG/HTML/MP4, 0..1 (по умолчанию 0.16)",
    )
    group.add_argument(
        "--glow",
        type=float,
        default=0.16,
        metavar="0..1",
        help="свечение символов в PNG/HTML/MP4, 0..1 (по умолчанию 0.16)",
    )
    group.add_argument(
        "--aspect",
        type=float,
        default=0.5,
        help="высота символа / ширина (по умолчанию 0.5)",
    )
    group.add_argument(
        "--fit",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="подгонять размер под терминал (по умолчанию включено)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ascii-gen",
        description=(
            "Генератор ASCII-арта из изображений и видео: терминал, HTML, MP4."
        ),
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    image = subparsers.add_parser(
        "image", help="превратить изображение в ASCII"
    )
    image.add_argument("input", help="файл изображения")
    image.add_argument(
        "-o",
        "--output",
        help="сохранить в .html, .txt или .ansi (иначе вывести в терминал)",
    )
    image.add_argument("--title", help="заголовок HTML-страницы")
    _add_common(image)
    image.set_defaults(handler=_cmd_image)

    video = subparsers.add_parser(
        "video", help="проиграть видео в терминале или сохранить в MP4"
    )
    video.add_argument("input", help="файл видео")
    video.add_argument(
        "-o",
        "--output",
        help="сохранить ASCII-видео в .mp4 (иначе проиграть в терминале)",
    )
    video.add_argument(
        "--fps", type=float, help="частота кадров (по умолчанию из файла)"
    )
    video.add_argument(
        "--loop", action="store_true", help="повторять видео бесконечно"
    )
    video.add_argument(
        "--start", type=float, default=0.0, metavar="СЕК", help="начало, сек"
    )
    video.add_argument(
        "--end", type=float, metavar="СЕК", help="конец, сек"
    )
    video.add_argument(
        "--font-size",
        type=int,
        default=16,
        help="размер шрифта при экспорте MP4 (по умолчанию 16)",
    )
    _add_common(video)
    video.set_defaults(handler=_cmd_video)

    webcam = subparsers.add_parser(
        "webcam", help="показать веб-камеру в реальном времени"
    )
    webcam.add_argument(
        "--camera", type=int, default=0, help="номер камеры (по умолчанию 0)"
    )
    webcam.add_argument(
        "--fps", type=float, default=24.0, help="частота кадров (по умолчанию 24)"
    )
    webcam.add_argument(
        "--mirror",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="зеркалить изображение камеры (по умолчанию включено)",
    )
    _add_common(webcam)
    webcam.set_defaults(handler=_cmd_webcam)

    presets = subparsers.add_parser("presets", help="показать пресеты символов")
    presets.set_defaults(handler=_cmd_presets)

    studio = subparsers.add_parser(
        "studio", help="открыть мини-приложение в браузере"
    )
    studio.add_argument(
        "--port",
        type=int,
        default=8765,
        help="порт локального сервера (по умолчанию 8765)",
    )
    studio.add_argument(
        "--host",
        default="127.0.0.1",
        help="адрес прослушивания (по умолчанию 127.0.0.1)",
    )
    studio.add_argument(
        "--no-browser",
        action="store_true",
        help="не открывать браузер автоматически",
    )
    studio.set_defaults(handler=_cmd_studio)

    return parser


def _config_from_args(args: argparse.Namespace) -> AsciiConfig:
    return AsciiConfig(
        width=args.width,
        aspect=args.aspect,
        color=args.color,
        ramp=resolve_ramp(args.ramp),
        invert=args.invert,
        gamma=args.gamma,
        dither=args.dither,
        style=args.style,
        boost=args.boost,
        bg_tint=args.bg_tint,
        edge=args.edge,
        saturation=args.saturation,
        contrast=args.contrast,
        structure=args.structure,
        tint=args.tint,
        tint_strength=args.tint_strength,
        posterize=args.posterize,
        scanlines=args.scanlines,
        vignette=args.vignette,
        glow=args.glow,
    )


def _load_image(path: Path) -> Image.Image:
    if not path.exists():
        raise FileNotFoundError(f"Файл не найден: {path}")
    try:
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source)
            image.load()
            image = image.copy()
    except UnidentifiedImageError as exc:
        raise ValueError(f"Не удалось распознать изображение: {path}") from exc
    return image


def _cmd_image(args: argparse.Namespace) -> None:
    path = Path(args.input)
    image = _load_image(path)
    cfg = _config_from_args(args)

    if args.output:
        frame = make_frame(image, cfg)
        output = Path(args.output)
        suffix = output.suffix.lower()
        if suffix in (".html", ".htm"):
            data = render_html(
                frame, cfg, title=args.title or path.stem
            )
        elif suffix in (".txt", ".text"):
            data = render_text(frame)
        elif suffix == ".ansi":
            data = render_ansi(frame, cfg)
        else:
            raise ValueError(
                "Неизвестный формат вывода. Используйте .html, .txt или .ansi."
            )

        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(data + "\n", encoding="utf-8")
        print(f"Сохранено: {output} ({len(data):,} символов)".replace(",", " "))
        return

    enable_ansi()
    if args.fit and sys.stdout.isatty():
        cfg = fit_config_to_terminal(cfg, image.size)
    frame = make_frame(image, cfg)
    print(render_ansi(frame, cfg))


def _cmd_video(args: argparse.Namespace) -> None:
    path = Path(args.input)
    if not path.exists():
        raise FileNotFoundError(f"Файл не найден: {path}")

    cfg = _config_from_args(args)
    if args.start < 0:
        raise ValueError("Начало не может быть отрицательным.")
    if args.end is not None and args.end <= args.start:
        raise ValueError("Конец должен быть больше начала.")
    if args.fps is not None and args.fps <= 0:
        raise ValueError("FPS должен быть больше нуля.")
    if args.output and args.font_size < 1:
        raise ValueError("Размер шрифта должен быть положительным.")

    if args.output:
        output = Path(args.output)
        if output.suffix.lower() != ".mp4":
            raise ValueError("Видео можно сохранить только в формате .mp4.")
        output.parent.mkdir(parents=True, exist_ok=True)
        count = export_video(
            path,
            output,
            cfg,
            fps=args.fps,
            start=args.start,
            end=args.end,
            font_size=args.font_size,
        )
        print(f"Сохранено: {output} ({count} кадров)")
        return

    enable_ansi()
    play(
        str(path),
        cfg,
        fps=args.fps,
        loop=args.loop,
        start=args.start,
        end=args.end,
        fit=args.fit,
    )


def _cmd_webcam(args: argparse.Namespace) -> None:
    cfg = _config_from_args(args)
    if args.camera < 0:
        raise ValueError("Номер камеры не может быть отрицательным.")
    if args.fps <= 0:
        raise ValueError("FPS должен быть больше нуля.")
    enable_ansi()
    play(
        args.camera,
        cfg,
        fps=args.fps,
        fit=args.fit,
        mirror=args.mirror,
    )


def _cmd_presets(_args: argparse.Namespace) -> None:
    print("Пресеты символов (от плотных к разреженным):")
    for name, ramp in RAMPS.items():
        print(f"  {name:9} {ramp!r}")
    print()
    print("По умолчанию светлые участки получают плотные символы.")
    print("Флаг --invert меняет полярность для светлого фона.")
    print()
    print("Режимы цвета: " + ", ".join(COLOR_MODES))
    print("Стили:        " + ", ".join(STYLES))
    print("Палитры:      " + ", ".join(TINT_MODES))
    print()
    print("Терминальный вид: --tint green --tint-strength 0.85 \\")
    print("                  --posterize 0.5 --scanlines 0.35 --glow 0.3")
    print()
    print("Своя строка:  --ramp \" .:-=+*#%@\" --invert")


def _cmd_studio(args: argparse.Namespace) -> None:
    from .studio import run_studio

    run_studio(
        port=args.port,
        open_browser=not args.no_browser,
        host=args.host,
    )


def main(argv: list[str] | None = None) -> int:
    enable_ansi()
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        args.handler(args)
    except KeyboardInterrupt:
        print("\nПрервано.", file=sys.stderr)
        return 130
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1
    return 0
