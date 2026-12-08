"""Локальное мини-приложение: браузерный редактор ASCII-арта."""

from __future__ import annotations

import base64
import json
import os
import re
import sys
import tempfile
import threading
import time
import webbrowser
from collections import OrderedDict
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from .core import (
    COLOR_MODES,
    STYLES,
    TINT_MODES,
    AsciiConfig,
    make_frame,
    mono_color,
    resolve_ramp,
)
from .render import render_ansi, render_html, render_text
from .video import export_video, render_frame_image

WEB_ROOT = Path(__file__).resolve().parent / "web"
MAX_BODY_BYTES = 40 * 1024 * 1024
MAX_VIDEO_BYTES = 512 * 1024 * 1024
MAX_IMAGE_PIXELS = 60_000_000
MAX_UPLOADS = 8

_TEMP_DIR = Path(tempfile.gettempdir()) / "ascii-gen-studio"
_VIDEO_SUFFIXES = {".mp4", ".m4v", ".mov", ".avi", ".mkv", ".webm"}

_MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".mp4": "video/mp4",
}


@dataclass
class Upload:
    name: str
    kind: str = "image"
    image: Image.Image | None = None
    path: Path | None = None
    width: int = 0
    height: int = 0
    fps: float = 0.0
    duration: float = 0.0
    reader: Any = None


_uploads: "OrderedDict[str, Upload]" = OrderedDict()
_uploads_lock = threading.Lock()


class StudioError(Exception):
    """Ошибка, которую можно показать пользователю в интерфейсе."""


def _cv2():
    try:
        import cv2
    except ImportError as exc:  # pragma: no cover - зависит от окружения
        raise StudioError(
            "Для видео и веб-камеры нужен OpenCV. "
            "Установите: pip install opencv-python-headless"
        ) from exc
    return cv2


class VideoReader:
    """Постоянный декодер одного видео.

    Перемотка через ``CAP_PROP_POS_MSEC`` на каждом кадре заставляет OpenCV
    заново искать ключевой кадр. Здесь позиция хранится между запросами:
    последовательное воспроизведение читает кадры подряд, а перемотка
    выполняется только при заметном скачке.
    """

    MAX_FORWARD_GRAB = 24

    def __init__(self, path: Path, capture: Any, fps: float) -> None:
        self.path = path
        self.fps = max(fps, 1.0)
        self._capture = capture
        self._lock = threading.Lock()
        self._next_frame = 0
        self._last_frame: Image.Image | None = None
        self._last_index = -1

    def close(self) -> None:
        with self._lock:
            capture = self._capture
            self._capture = None
        if capture is not None:
            try:
                capture.release()
            except Exception:
                pass

    def read(self, moment: float) -> Image.Image:
        with self._lock:
            target = max(0, int(round(moment * self.fps)))
            # Пока видео стоит на паузе, браузер присылает тот же момент
            # после каждой правки настроек. Отдаём уже декодированный кадр,
            # чтобы ползунки не ждали лишний проход по декодеру.
            if self._last_frame is not None and target == self._last_index:
                return self._last_frame
            capture = self._capture
            if capture is None:
                raise StudioError("Видео не найдено. Загрузите его заново.")
            cv2 = _cv2()
            if (
                target < self._next_frame
                or target - self._next_frame > self.MAX_FORWARD_GRAB
            ):
                capture.set(cv2.CAP_PROP_POS_FRAMES, target)
                self._next_frame = target

            while self._next_frame < target:
                if not capture.grab():
                    break
                self._next_frame += 1

            ok, bgr = capture.read()
            if not ok and target > 0:
                # Некоторые кодеки не любят точную перемотку к последнему кадру.
                capture.set(cv2.CAP_PROP_POS_FRAMES, target)
                ok, bgr = capture.read()
            if not ok:
                raise StudioError("Не удалось прочитать кадр видео.")
            self._next_frame = target + 1
            frame = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
            self._last_frame = frame
            self._last_index = target
            return frame


def _safe_name(value: str) -> str:
    name = Path(str(value).replace("\\", "/")).name
    name = re.sub(r'[<>:"/\\|?*\r\n]+', "_", name).strip(" .")
    return name[:120] or "image"


def _safe_stem(value: str) -> str:
    stem = Path(_safe_name(value)).stem
    return stem[:60] or "ascii"


def _discard(upload: Upload) -> None:
    reader = upload.reader
    if reader is not None:
        try:
            reader.close()
        except Exception:
            pass
    if upload.path is None:
        return
    try:
        upload.path.unlink(missing_ok=True)
    except OSError:
        pass


def _store(upload: Upload) -> str:
    token = base64.urlsafe_b64encode(
        f"{time.time_ns()}:{upload.name}".encode("utf-8")
    ).decode("ascii")[:22]
    with _uploads_lock:
        _uploads[token] = upload
        while len(_uploads) > MAX_UPLOADS:
            _old_key, old_upload = _uploads.popitem(last=False)
            _discard(old_upload)
    return token


def _get_upload(token: str) -> Upload:
    with _uploads_lock:
        upload = _uploads.get(token)
        if upload is not None:
            _uploads.move_to_end(token)
    if upload is None:
        raise StudioError("Файл не найден. Загрузите его заново.")
    return upload


def _cleanup_uploads() -> None:
    with _uploads_lock:
        uploads = list(_uploads.values())
        _uploads.clear()
    for upload in uploads:
        _discard(upload)
    _webcam_stop()


def _decode_image(name: str, data_url: str) -> Upload:
    if not isinstance(data_url, str) or "," not in data_url:
        raise StudioError("Не удалось прочитать файл изображения.")
    _header, payload = data_url.split(",", 1)
    try:
        raw = base64.b64decode(payload)
    except (ValueError, TypeError) as exc:
        raise StudioError("Файл повреждён или это не изображение.") from exc
    if not raw:
        raise StudioError("Файл пустой.")
    if len(raw) > MAX_BODY_BYTES:
        raise StudioError("Файл слишком большой (максимум 40 МБ).")

    try:
        image = Image.open(BytesIO(raw))
        image.load()
        image = ImageOps.exif_transpose(image)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise StudioError(
            "Pillow не смог открыть этот файл. Попробуйте PNG, JPEG или WebP."
        ) from exc

    if image.width * image.height > MAX_IMAGE_PIXELS:
        raise StudioError("Слишком большое изображение (больше 60 мегапикселей).")
    if image.width < 1 or image.height < 1:
        raise StudioError("Изображение пустое.")
    return Upload(
        name=_safe_name(name),
        image=image,
        width=image.width,
        height=image.height,
    )


def _probe_video(path: Path, name: str) -> Upload:
    cv2 = _cv2()
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        capture.release()
        raise StudioError(
            "OpenCV не смог открыть видео. Попробуйте MP4 (H.264) или AVI."
        )
    try:
        fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
        if not 0.0 < fps < 1000.0:
            fps = 25.0
        frames = float(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
        width = int(round(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0.0))
        height = int(round(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0.0))
    except Exception:
        capture.release()
        raise

    if width < 1 or height < 1:
        capture.release()
        raise StudioError("Не удалось определить размеры видео.")
    duration = frames / fps if frames > 0.0 else 0.0
    return Upload(
        name=_safe_name(name),
        kind="video",
        path=path,
        width=width,
        height=height,
        fps=fps,
        duration=max(0.0, duration),
        reader=VideoReader(path, capture, fps),
    )


def _content_length(handler: BaseHTTPRequestHandler) -> int:
    try:
        length = int(handler.headers.get("Content-Length", "0"))
    except ValueError as exc:
        raise StudioError("Некорректный размер запроса.") from exc
    return length


def _receive_video(handler: BaseHTTPRequestHandler, name: str) -> Upload:
    length = _content_length(handler)
    if length <= 0:
        raise StudioError("Пустой файл.")
    if length > MAX_VIDEO_BYTES:
        raise StudioError("Видео слишком большое (максимум 512 МБ).")

    suffix = Path(_safe_name(name)).suffix.lower()
    if suffix not in _VIDEO_SUFFIXES:
        suffix = ".mp4"
    _TEMP_DIR.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(
        prefix="video-", suffix=suffix, dir=_TEMP_DIR
    )
    path = Path(temporary)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            remaining = length
            while remaining > 0:
                chunk = handler.rfile.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise StudioError("Загрузка видео прервалась.")
                stream.write(chunk)
                remaining -= len(chunk)
        return _probe_video(path, name)
    except Exception:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _clamp(value: Any, default: float, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if number != number:  # NaN
        return default
    return min(high, max(low, number))


def _config_from_payload(data: dict[str, Any]) -> AsciiConfig:
    style = str(data.get("style", "chars")).lower()
    if style not in STYLES:
        style = "chars"
    color = str(data.get("color", "truecolor")).lower()
    if color not in COLOR_MODES:
        color = "truecolor"

    ramp_value = str(data.get("ramp", "standard"))
    if ramp_value == "custom":
        ramp_value = str(data.get("custom_ramp", ""))[:120]
        if not ramp_value.strip():
            ramp_value = "standard"
    try:
        ramp = resolve_ramp(ramp_value)
    except ValueError:
        ramp = resolve_ramp("standard")

    width = int(round(_clamp(data.get("width"), 100, 30, 240)))
    tint = str(data.get("tint", "green")).lower()
    if tint not in TINT_MODES:
        tint = "none"
    return AsciiConfig(
        width=width,
        aspect=0.5,
        color=color,
        ramp=ramp,
        invert=bool(data.get("invert", False)),
        gamma=_clamp(data.get("gamma"), 0.72, 0.3, 2.0),
        dither=bool(data.get("dither", False)),
        style=style,
        boost=_clamp(data.get("boost"), 0.2, 0.0, 0.8),
        bg_tint=_clamp(data.get("bg_tint"), 0.22, 0.0, 0.8),
        edge=_clamp(data.get("edge"), 0.35, 0.0, 1.0),
        saturation=_clamp(data.get("saturation"), 1.0, 0.0, 2.5),
        contrast=_clamp(data.get("contrast"), 1.06, 0.5, 3.0),
        structure=_clamp(data.get("structure"), 0.25, 0.0, 1.0),
        tint=tint,
        tint_strength=_clamp(data.get("tint_strength"), 0.22, 0.0, 1.0),
        posterize=_clamp(data.get("posterize"), 0.12, 0.0, 1.0),
        scanlines=_clamp(data.get("scanlines"), 0.22, 0.0, 1.0),
        vignette=_clamp(data.get("vignette"), 0.16, 0.0, 1.0),
        glow=_clamp(data.get("glow"), 0.16, 0.0, 1.0),
    )


def _font_size_from_payload(data: dict[str, Any]) -> int:
    return int(round(_clamp(data.get("font_size"), 16, 6, 48)))


def _video_time(payload: dict[str, Any], upload: Upload) -> float:
    limit = upload.duration if upload.duration > 0.0 else 24 * 3600.0
    if upload.duration > 0.0:
        limit = max(0.0, limit - 1.0 / max(upload.fps, 1.0))
    return _clamp(payload.get("time"), 0.0, 0.0, limit)


def _video_frame(upload: Upload, moment: float) -> Image.Image:
    if upload.reader is None:
        raise StudioError("Видео не найдено. Загрузите его заново.")
    return upload.reader.read(moment)


_webcam_state_lock = threading.Lock()
_webcam_control_lock = threading.Lock()
_webcam_stream: "_WebcamStream | None" = None


class _WebcamStream:
    """Фоновый захват камеры.

    Постоянно вычитывает кадры, поэтому в браузер всегда попадает свежий
    кадр, а не накопившийся в буфере драйвера. Рендер в запросе больше не
    блокирует захват.
    """

    def __init__(self, capture: Any, index: int, first_bgr: Any) -> None:
        self.index = index
        self._capture = capture
        self._lock = threading.Lock()
        self._running = threading.Event()
        self._running.set()
        self._error: str | None = None
        # Храним сырой BGR-кадр: конвертация в PIL выполняется только тогда,
        # когда браузер действительно запросил кадр, а не на каждый кадр камеры.
        self._latest_bgr = first_bgr
        self._thread = threading.Thread(
            target=self._loop, name="ascii-webcam", daemon=True
        )

    def start(self) -> None:
        self._thread.start()

    def _loop(self) -> None:
        while self._running.is_set():
            ok, bgr = self._capture.read()
            if not ok:
                with self._lock:
                    self._error = (
                        "Камера перестала отдавать кадры. Попробуйте снова."
                    )
                break
            # Некоторые камеры игнорируют запрошенное разрешение.
            if bgr.shape[1] > 960:
                cv2 = _cv2()
                height = max(1, round(bgr.shape[0] * 960 / bgr.shape[1]))
                bgr = cv2.resize(
                    bgr, (960, height), interpolation=cv2.INTER_AREA
                )
            with self._lock:
                self._latest_bgr = bgr

    def snapshot(self) -> Image.Image:
        with self._lock:
            if self._error is not None:
                raise StudioError(self._error)
            frame = self._latest_bgr
            if frame is None:
                raise StudioError("Камера ещё не отдала кадр.")
            frame = frame.copy()
        cv2 = _cv2()
        return Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))

    def stop(self) -> None:
        self._running.clear()
        if self._thread.is_alive():
            self._thread.join(timeout=2.0)
        capture = self._capture
        self._capture = None
        if capture is not None:
            try:
                capture.release()
            except Exception:
                pass


def _webcam_stop() -> None:
    global _webcam_stream
    with _webcam_control_lock:
        with _webcam_state_lock:
            stream = _webcam_stream
            _webcam_stream = None
        if stream is not None:
            stream.stop()


def _webcam_start(index: int) -> dict[str, Any]:
    global _webcam_stream
    if index < 0 or index > 9:
        raise StudioError("Номер камеры должен быть от 0 до 9.")
    cv2 = _cv2()
    with _webcam_control_lock:
        with _webcam_state_lock:
            old = _webcam_stream
            _webcam_stream = None
        if old is not None:
            old.stop()

        capture = cv2.VideoCapture(index)
        if not capture.isOpened():
            capture.release()
            raise StudioError(
                f"Не удалось открыть камеру {index}. "
                "Проверьте подключение и разрешения Windows."
            )
        # 640×360 достаточно для ASCII-сетки до 240 колонок: на ячейку
        # приходится больше двух пикселей кадра, а захват и конвертация
        # заметно дешевле 720p/1080p.
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
        try:
            ok, bgr = capture.read()
            if not ok:
                raise StudioError("Камера открылась, но не отдаёт кадры.")
            height, width = bgr.shape[:2]
            stream = _WebcamStream(capture, index, bgr)
            stream.start()
        except Exception:
            capture.release()
            raise

        with _webcam_state_lock:
            _webcam_stream = stream
    return {"camera": index, "width": width, "height": height}


def _current_webcam() -> _WebcamStream:
    with _webcam_state_lock:
        stream = _webcam_stream
    if stream is None:
        raise StudioError("Камера выключена. Нажмите «Включить камеру».")
    return stream


def _webcam_read(mirror: bool) -> Image.Image:
    image = _current_webcam().snapshot()
    return ImageOps.mirror(image) if mirror else image


def _webcam_snapshot(mirror: bool) -> Image.Image:
    image = _current_webcam().snapshot()
    return ImageOps.mirror(image) if mirror else image


def _send(
    handler: BaseHTTPRequestHandler,
    status: int,
    body: bytes,
    content_type: str,
    headers: dict[str, str] | None = None,
) -> None:
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    for key, value in (headers or {}).items():
        handler.send_header(key, value)
    handler.end_headers()
    if handler.command != "HEAD":
        handler.wfile.write(body)


def _send_json(
    handler: BaseHTTPRequestHandler,
    payload: dict[str, Any],
    status: int = HTTPStatus.OK,
) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    _send(handler, status, body, "application/json; charset=utf-8")


def _read_json(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    length = _content_length(handler)
    if length <= 0:
        raise StudioError("Пустой запрос.")
    if length > MAX_BODY_BYTES:
        raise StudioError("Запрос слишком большой (максимум 40 МБ).")
    raw = handler.rfile.read(length)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise StudioError("Некорректный JSON в запросе.") from exc
    if not isinstance(payload, dict):
        raise StudioError("Ожидался JSON-объект.")
    return payload


def _upload_json(token: str, upload: Upload) -> dict[str, Any]:
    return {
        "id": token,
        "name": upload.name,
        "kind": upload.kind,
        "width": upload.width,
        "height": upload.height,
        "fps": round(upload.fps, 3),
        "duration": round(upload.duration, 3),
    }


def _rgb_base64(array: np.ndarray) -> str:
    """Компактно упаковать RGB-сетку для canvas-предпросмотра."""
    data = np.ascontiguousarray(array, dtype=np.uint8).tobytes()
    return base64.b64encode(data).decode("ascii")


def _render_preview(
    image: Image.Image,
    cfg: AsciiConfig,
    name: str,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    frame = make_frame(image, cfg)
    result: dict[str, Any] = {
        "cols": frame.cols,
        "rows": frame.rows,
        "text": frame.text,
        "mono": cfg.color == "mono",
        "name": name,
        "fx": {
            "scanlines": round(cfg.scanlines, 4),
            "vignette": round(cfg.vignette, 4),
            "glow": round(cfg.glow, 4),
        },
    }
    if cfg.color == "mono":
        result["mono_color"] = list(mono_color(cfg))
    if frame.top is not None and cfg.color != "mono":
        # Полублоки: верхняя и нижняя половины ячейки красятся отдельно.
        result["mode"] = "blocks"
        result["fg"] = _rgb_base64(frame.top)
        result["bg"] = _rgb_base64(frame.bottom)
    else:
        result["mode"] = "chars"
        if cfg.color != "mono":
            result["fg"] = _rgb_base64(frame.colors)
            if cfg.bg_tint > 0.0:
                result["bg_tint"] = round(cfg.bg_tint, 4)
    elapsed = (time.perf_counter() - started) * 1000.0
    result["elapsed_ms"] = round(elapsed, 1)
    if extra:
        result.update(extra)
    return result


def _preview(payload: dict[str, Any]) -> dict[str, Any]:
    upload = _get_upload(str(payload.get("id", "")))
    if upload.image is None:
        raise StudioError("Это видео, а не изображение.")
    cfg = _config_from_payload(payload)
    return _render_preview(upload.image, cfg, upload.name)


def _video_preview(payload: dict[str, Any]) -> dict[str, Any]:
    upload = _get_upload(str(payload.get("id", "")))
    if upload.kind != "video":
        raise StudioError("Это не видео.")
    cfg = _config_from_payload(payload)
    moment = _video_time(payload, upload)
    image = _video_frame(upload, moment)
    return _render_preview(
        image,
        cfg,
        upload.name,
        {
            "time": round(moment, 3),
            "duration": round(upload.duration, 3),
            "fps": round(upload.fps, 3),
        },
    )


def _webcam_preview(payload: dict[str, Any]) -> dict[str, Any]:
    cfg = _config_from_payload(payload)
    image = _webcam_read(bool(payload.get("mirror", True)))
    return _render_preview(image, cfg, "Веб-камера", {"live": True})


def _still_export(frame, cfg: AsciiConfig, fmt: str, stem: str):
    if fmt == "html":
        data = render_html(frame, cfg, title=stem).encode("utf-8")
        return f"{stem}.html", "text/html; charset=utf-8", data
    if fmt == "txt":
        data = (render_text(frame) + "\n").encode("utf-8")
        return f"{stem}.txt", "text/plain; charset=utf-8", data
    if fmt == "ansi":
        data = (render_ansi(frame, cfg) + "\n").encode("utf-8")
        return f"{stem}.ansi", "text/plain; charset=utf-8", data
    if fmt == "png":
        image = render_frame_image(frame, cfg, font_size=16)
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        return f"{stem}.png", "image/png", buffer.getvalue()
    raise StudioError("Неизвестный формат экспорта.")


def _export_video_mp4(
    upload: Upload,
    cfg: AsciiConfig,
    font_size: int,
    stem: str,
) -> tuple[str, str, bytes]:
    if upload.path is None:
        raise StudioError("Видео не найдено. Загрузите его заново.")
    _TEMP_DIR.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(
        prefix="export-", suffix=".mp4", dir=_TEMP_DIR
    )
    os.close(descriptor)
    output = Path(temporary)
    try:
        try:
            count = export_video(
                upload.path, output, cfg, font_size=font_size
            )
        except StudioError:
            raise
        except Exception as exc:
            raise StudioError(f"Не удалось экспортировать MP4: {exc}") from exc
        if count < 1 or not output.exists():
            raise StudioError("В MP4 не попал ни один кадр.")
        data = output.read_bytes()
    finally:
        try:
            output.unlink(missing_ok=True)
        except OSError:
            pass
    return f"{stem}-ascii.mp4", "video/mp4", data


def _export(payload: dict[str, Any]) -> tuple[str, str, bytes]:
    fmt = str(payload.get("format", "html")).lower()
    cfg = _config_from_payload(payload)
    source = str(payload.get("source", "image")).lower()
    font_size = _font_size_from_payload(payload)

    if source == "video":
        upload = _get_upload(str(payload.get("id", "")))
        if upload.kind != "video":
            raise StudioError("Это не видео.")
        stem = _safe_stem(upload.name)
        if fmt == "mp4":
            return _export_video_mp4(upload, cfg, font_size, stem)
        image = _video_frame(upload, _video_time(payload, upload))
    elif source == "webcam":
        image = _webcam_snapshot(bool(payload.get("mirror", True)))
        stem = "webcam"
    else:
        upload = _get_upload(str(payload.get("id", "")))
        if upload.image is None:
            raise StudioError("Это видео, а не изображение.")
        image = upload.image
        stem = _safe_stem(upload.name)

    frame = make_frame(image, cfg)
    return _still_export(frame, cfg, fmt, stem)


class StudioHandler(BaseHTTPRequestHandler):
    server_version = "ASCIIStudio/1.1"
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        # В консоли полезнее видеть только запуск и ошибки, а не каждый запрос.
        return

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/health":
            with _webcam_state_lock:
                live = _webcam_stream is not None
            _send_json(self, {"ok": True, "webcam": live})
            return

        if path == "/":
            path = "/index.html"
        if path.startswith("/static/"):
            path = path[len("/static") :]
        target = (WEB_ROOT / path.lstrip("/")).resolve()
        try:
            target.relative_to(WEB_ROOT)
        except ValueError:
            _send(self, HTTPStatus.NOT_FOUND, b"Not found", "text/plain")
            return
        if not target.is_file():
            _send(self, HTTPStatus.NOT_FOUND, b"Not found", "text/plain")
            return
        data = target.read_bytes()
        content_type = _MIME.get(target.suffix.lower(), "application/octet-stream")
        _send(self, HTTPStatus.OK, data, content_type)

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if path == "/api/video/upload":
                name = parse_qs(parsed.query).get("name", ["video.mp4"])[0]
                upload = _receive_video(self, name)
                token = _store(upload)
                _send_json(self, _upload_json(token, upload))
                return

            payload = _read_json(self)
            if path == "/api/upload":
                name = str(payload.get("name", "image"))
                data_url = str(payload.get("data", ""))
                upload = _decode_image(name, data_url)
                token = _store(upload)
                _send_json(self, _upload_json(token, upload))
                return
            if path == "/api/preview":
                _send_json(self, _preview(payload))
                return
            if path == "/api/video/frame":
                _send_json(self, _video_preview(payload))
                return
            if path == "/api/webcam/start":
                index = int(round(_clamp(payload.get("camera"), 0, 0, 9)))
                _send_json(self, _webcam_start(index))
                return
            if path == "/api/webcam/frame":
                _send_json(self, _webcam_preview(payload))
                return
            if path == "/api/webcam/stop":
                _webcam_stop()
                _send_json(self, {"ok": True})
                return
            if path == "/api/export":
                filename, content_type, data = _export(payload)
                encoded = quote(filename)
                _send(
                    self,
                    HTTPStatus.OK,
                    data,
                    content_type,
                    {
                        "Content-Disposition": (
                            f'attachment; filename="ascii"; '
                            f"filename*=UTF-8''{encoded}"
                        ),
                        "X-Filename": encoded,
                    },
                )
                return
            raise StudioError("Неизвестный запрос.")
        except StudioError as exc:
            _send_json(self, {"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:  # pragma: no cover - защита от падений сервера
            _send_json(
                self,
                {"error": f"Внутренняя ошибка: {exc}"},
                HTTPStatus.INTERNAL_SERVER_ERROR,
            )


class StudioServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address) -> None:
        # Браузер часто закрывает соединение сам — это не ошибка приложения.
        error = sys.exc_info()[1]
        if isinstance(
            error, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)
        ):
            return
        super().handle_error(request, client_address)


def _create_server(port: int, host: str = "127.0.0.1") -> StudioServer:
    last_error: OSError | None = None
    for candidate in range(port, port + 20):
        try:
            return StudioServer((host, candidate), StudioHandler)
        except OSError as exc:
            last_error = exc
    raise RuntimeError(
        f"Не удалось занять порт {port}..{port + 19}."
    ) from last_error


def run_studio(
    port: int = 8765,
    open_browser: bool = True,
    host: str = "127.0.0.1",
) -> None:
    """Запустить локальный сервер мини-приложения до Ctrl+C."""
    if port < 0 or port > 65535:
        raise ValueError("Порт должен быть в диапазоне 0..65535.")
    server = _create_server(port, host)
    _bound_host, actual_port = server.server_address[:2]
    display_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{display_host}:{actual_port}/"
    print()
    print("=" * 52)
    print("  ASCII Studio — мини-приложение")
    print("=" * 52)
    print(f"  Открыто в браузере: {url}")
    if host == "0.0.0.0":
        print(f"  Доступ в локальной сети: порт {actual_port}")
    print("  Картинки, видео и веб-камера — в одном окне")
    print("  Остановить: Ctrl+C в этом окне")
    print()
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nМини-приложение остановлено.")
    finally:
        _webcam_stop()
        _cleanup_uploads()
        server.server_close()
