"""Запуск без аргументов сразу открывает мини-приложение, а ``menu`` — меню."""

from __future__ import annotations

import sys
from pathlib import Path

from .cli import main as cli_main
from .terminal import enable_ansi

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
DEFAULT_IMAGE = str(EXAMPLES / "sample.png")
DEFAULT_VIDEO = str(EXAMPLES / "demo.mp4")
DEFAULT_HTML = str(EXAMPLES / "art.html")
DEFAULT_MP4 = str(EXAMPLES / "ascii_demo.mp4")


def _ask(prompt: str, default: str = "") -> str | None:
    suffix = f" [{default}]" if default else ""
    try:
        value = input(f"{prompt}{suffix}: ").strip()
    except EOFError:
        return None
    if not value:
        return default
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    return value


def _pause() -> None:
    try:
        input("\nНажмите Enter, чтобы вернуться в меню...")
    except EOFError:
        pass


def _run(args: list[str]) -> int:
    code = cli_main(args)
    if code not in (0, 130):
        _pause()
    return code


def _image_terminal() -> None:
    path = _ask("Путь к картинке", DEFAULT_IMAGE)
    if path is None:
        return
    width = _ask("Ширина в символах", "100")
    style = _ask("Стиль (chars/blocks)", "blocks")
    color = _ask("Цвет (mono/16/256/truecolor)", "truecolor")
    _run(
        [
            "image",
            path,
            "-w",
            width or "100",
            "--style",
            style or "blocks",
            "-c",
            color or "truecolor",
        ]
    )


def _image_html() -> None:
    path = _ask("Путь к картинке", DEFAULT_IMAGE)
    if path is None:
        return
    width = _ask("Ширина в символах", "120")
    style = _ask("Стиль (chars/blocks)", "blocks")
    output = _ask("Куда сохранить HTML", DEFAULT_HTML)
    if not output:
        return
    code = _run(
        [
            "image",
            path,
            "-w",
            width or "120",
            "--style",
            style or "blocks",
            "-o",
            output,
        ]
    )
    if code == 0 and Path(output).exists():
        print(f"Готово: {output}")


def _video_terminal() -> None:
    path = _ask("Путь к видео", DEFAULT_VIDEO)
    if path is None:
        return
    width = _ask("Ширина в символах", "100")
    color = _ask("Цвет (mono/16/256/truecolor)", "truecolor")
    style = _ask("Стиль (chars/blocks)", "blocks")
    _run(
        [
            "video",
            path,
            "-w",
            width or "100",
            "-c",
            color or "truecolor",
            "--style",
            style or "blocks",
        ]
    )


def _video_mp4() -> None:
    path = _ask("Путь к видео", DEFAULT_VIDEO)
    if path is None:
        return
    width = _ask("Ширина в символах", "80")
    color = _ask("Цвет (mono/16/256/truecolor)", "truecolor")
    style = _ask("Стиль (chars/blocks)", "blocks")
    output = _ask("Куда сохранить MP4", DEFAULT_MP4)
    if not output:
        return
    font_size = _ask("Размер шрифта", "14")
    code = _run(
        [
            "video",
            path,
            "-w",
            width or "80",
            "-c",
            color or "truecolor",
            "--style",
            style or "blocks",
            "-o",
            output,
            "--font-size",
            font_size or "14",
        ]
    )
    if code == 0 and Path(output).exists():
        print(f"Готово: {output}")


def _webcam() -> None:
    width = _ask("Ширина в символах", "80")
    fps = _ask("Кадров в секунду", "24")
    style = _ask("Стиль (chars/blocks)", "blocks")
    _run(
        [
            "webcam",
            "-w",
            width or "80",
            "--fps",
            fps or "24",
            "--style",
            style or "blocks",
        ]
    )


def _studio() -> None:
    _run(["studio"])


def menu() -> int:
    enable_ansi()
    while True:
        print()
        print("=" * 48)
        print("   ASCII Studio — ASCII-арт из фото и видео")
        print("=" * 48)
        print("   1. Картинка в терминал")
        print("   2. Картинка в HTML")
        print("   3. Видео в терминале")
        print("   4. Видео в MP4")
        print("   5. Веб-камера")
        print("   6. Мини-приложение (браузер)")
        print("   7. Пресеты символов")
        print("   0. Выход")
        choice = _ask("Выберите пункт", "1")

        if choice is None or choice == "0":
            print("Пока!")
            return 0
        if choice == "1":
            _image_terminal()
        elif choice == "2":
            _image_html()
        elif choice == "3":
            _video_terminal()
        elif choice == "4":
            _video_mp4()
        elif choice == "5":
            _webcam()
        elif choice == "6":
            _studio()
        elif choice == "7":
            _run(["presets"])
        else:
            print("Нет такого пункта. Введите число от 0 до 7.")


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        if not args:
            # Двойной клик по run.bat сразу открывает мини-приложение.
            return _studio()
        if args[0] in ("menu", "--menu"):
            return menu()
        return cli_main(args)
    except KeyboardInterrupt:
        print("\nПока!")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
