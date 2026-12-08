from __future__ import annotations

import base64
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

from ascii_gen.studio import (
    StudioHandler,
    StudioServer,
    _cleanup_uploads,
    _config_from_payload,
)

ROOT = Path(__file__).resolve().parents[1]


def _image_bytes(size=(64, 48), color=(90, 140, 210)) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", size, color).save(buffer, format="PNG")
    return buffer.getvalue()


class StudioConfigTests(unittest.TestCase):
    def test_defaults_and_clamps(self) -> None:
        cfg = _config_from_payload({})
        self.assertEqual(cfg.width, 100)
        self.assertEqual(cfg.edge, 0.35)
        self.assertEqual(cfg.saturation, 1.0)
        self.assertEqual(cfg.tint, "green")
        self.assertEqual(cfg.tint_strength, 0.22)
        self.assertEqual(cfg.contrast, 1.06)
        self.assertEqual(cfg.structure, 0.25)
        self.assertEqual(cfg.scanlines, 0.22)

        cfg = _config_from_payload(
            {
                "width": 500,
                "edge": 3,
                "saturation": -1,
                "gamma": 0,
                "contrast": 9,
                "structure": -2,
                "tint": "unknown",
                "tint_strength": 4,
                "posterize": -1,
                "scanlines": 2,
                "vignette": -1,
                "glow": 5,
            }
        )
        self.assertEqual(cfg.width, 240)
        self.assertEqual(cfg.edge, 1.0)
        self.assertEqual(cfg.saturation, 0.0)
        self.assertGreater(cfg.gamma, 0)
        self.assertEqual(cfg.contrast, 3.0)
        self.assertEqual(cfg.structure, 0.0)
        self.assertEqual(cfg.tint, "none")
        self.assertEqual(cfg.tint_strength, 1.0)
        self.assertEqual(cfg.posterize, 0.0)
        self.assertEqual(cfg.scanlines, 1.0)
        self.assertEqual(cfg.vignette, 0.0)
        self.assertEqual(cfg.glow, 1.0)

    def test_custom_ramp_fallback(self) -> None:
        cfg = _config_from_payload(
            {"ramp": "custom", "custom_ramp": " .#"}
        )
        self.assertEqual(cfg.ramp, " .#")
        cfg = _config_from_payload({"ramp": "custom", "custom_ramp": ""})
        self.assertEqual(cfg.ramp, "@%#*+=-:. ")


class StudioApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = StudioServer(("127.0.0.1", 0), StudioHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(
            target=cls.server.serve_forever, daemon=True
        )
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)
        _cleanup_uploads()

    def _request(
        self,
        path: str,
        payload: dict | None = None,
        data: bytes | None = None,
        content_type: str = "application/json",
    ):
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.base + path,
            data=data,
            headers={"Content-Type": content_type},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return response.status, dict(response.headers), response.read()
        except urllib.error.HTTPError as exc:
            status = exc.code
            headers = dict(exc.headers)
            body = exc.read()
            exc.close()
            return status, headers, body

    def _upload_image(self) -> dict:
        data = "data:image/png;base64," + base64.b64encode(
            _image_bytes()
        ).decode("ascii")
        status, _, body = self._request(
            "/api/upload", {"name": "test image.png", "data": data}
        )
        self.assertEqual(status, 200, body)
        return json.loads(body)

    def test_static_frontend_is_served(self) -> None:
        with urllib.request.urlopen(self.base + "/", timeout=10) as response:
            html = response.read().decode("utf-8")
        self.assertIn("ASCII Studio", html)
        self.assertIn("Веб-камера", html)

        with urllib.request.urlopen(
            self.base + "/static/app.js", timeout=10
        ) as response:
            js = response.read().decode("utf-8")
        self.assertIn("requestVideoFrame", js)
        self.assertIn("startWebcam", js)

    def test_mono_preview_reports_phosphor_color(self) -> None:
        upload = self._upload_image()
        status, _, body = self._request(
            "/api/preview",
            {
                "id": upload["id"],
                "width": 30,
                "color": "mono",
                "tint": "green",
                "tint_strength": 1.0,
            },
        )
        self.assertEqual(status, 200, body)
        preview = json.loads(body)
        self.assertTrue(preview["mono"])
        self.assertNotIn("fg", preview)
        self.assertEqual(len(preview["mono_color"]), 3)
        self.assertGreater(preview["mono_color"][1], preview["mono_color"][0])

    def test_image_preview_and_stills(self) -> None:
        upload = self._upload_image()
        self.assertEqual(upload["width"], 64)
        self.assertEqual(upload["height"], 48)

        settings = {
            "id": upload["id"],
            "width": 30,
            "style": "chars",
            "color": "truecolor",
            "ramp": "standard",
            "edge": 0.35,
            "saturation": 1.15,
        }
        status, _, body = self._request("/api/preview", settings)
        self.assertEqual(status, 200, body)
        preview = json.loads(body)
        self.assertEqual(preview["cols"], 30)
        self.assertGreater(preview["rows"], 0)
        self.assertEqual(preview["mode"], "chars")
        self.assertEqual(preview["fx"]["scanlines"], 0.22)
        self.assertEqual(preview["fx"]["vignette"], 0.16)
        self.assertEqual(preview["fx"]["glow"], 0.16)
        self.assertGreater(preview["bg_tint"], 0)
        lines = preview["text"].split("\n")
        self.assertEqual(len(lines), preview["rows"])
        self.assertTrue(all(len(line) == 30 for line in lines))
        colors = base64.b64decode(preview["fg"])
        self.assertEqual(len(colors), preview["cols"] * preview["rows"] * 3)

        status, _, body = self._request(
            "/api/preview", {**settings, "style": "blocks"}
        )
        self.assertEqual(status, 200, body)
        blocks = json.loads(body)
        self.assertEqual(blocks["mode"], "blocks")
        cell_count = blocks["cols"] * blocks["rows"] * 3
        self.assertEqual(len(base64.b64decode(blocks["fg"])), cell_count)
        self.assertEqual(len(base64.b64decode(blocks["bg"])), cell_count)

        expected = {
            "png": "image/png",
            "html": "text/html; charset=utf-8",
            "txt": "text/plain; charset=utf-8",
            "ansi": "text/plain; charset=utf-8",
        }
        for fmt, content_type in expected.items():
            status, headers, data = self._request(
                "/api/export", {**settings, "format": fmt}
            )
            self.assertEqual(status, 200, data[:200])
            self.assertEqual(headers["Content-Type"], content_type)
            self.assertGreater(len(data), 0)
            self.assertTrue(headers.get("X-Filename"))

    def test_export_png_is_valid(self) -> None:
        upload = self._upload_image()
        status, _, data = self._request(
            "/api/export",
            {
                "id": upload["id"],
                "format": "png",
                "width": 20,
                "style": "blocks",
                "saturation": 1.2,
            },
        )
        self.assertEqual(status, 200)
        with Image.open(BytesIO(data)) as image:
            self.assertEqual(image.mode, "RGB")
            self.assertGreater(image.width, 0)
            self.assertGreater(image.height, 0)

    def test_unknown_upload_and_format(self) -> None:
        status, _, body = self._request(
            "/api/preview", {"id": "missing"}
        )
        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(body))

        upload = self._upload_image()
        status, _, body = self._request(
            "/api/export", {"id": upload["id"], "format": "bmp"}
        )
        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(body))

    def test_path_traversal_is_blocked(self) -> None:
        for path in ("/static/../studio.py", "/../studio.py"):
            with self.assertRaises(urllib.error.HTTPError) as context:
                urllib.request.urlopen(self.base + path, timeout=10)
            error = context.exception
            self.assertEqual(error.code, 404)
            error.close()

    def test_webcam_endpoints_without_camera(self) -> None:
        status, _, body = self._request("/api/webcam/frame", {})
        self.assertEqual(status, 400)
        self.assertIn("камера", json.loads(body)["error"].lower())
        status, _, body = self._request("/api/webcam/stop", {})
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["ok"])

    def test_video_preview_and_mp4_export(self) -> None:
        try:
            import cv2
        except ImportError:
            self.skipTest("OpenCV не установлен")

        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            source = folder / "clip.mp4"
            writer = cv2.VideoWriter(
                str(source), cv2.VideoWriter_fourcc(*"mp4v"), 8, (48, 32)
            )
            if not writer.isOpened():
                self.skipTest("Кодек mp4v недоступен")
            try:
                for index in range(8):
                    frame = Image.new(
                        "RGB", (48, 32), (30 + index * 20, 60, 140)
                    )
                    writer.write(
                        cv2.cvtColor(np.asarray(frame), cv2.COLOR_RGB2BGR)
                    )
            finally:
                writer.release()

            status, _, body = self._request(
                "/api/video/upload?name=clip.mp4",
                data=source.read_bytes(),
                content_type="video/mp4",
            )
            self.assertEqual(status, 200, body)
            upload = json.loads(body)
            self.assertEqual(upload["kind"], "video")
            self.assertGreater(upload["duration"], 0)
            self.assertEqual(upload["width"], 48)

            status, _, body = self._request(
                "/api/video/frame",
                {"id": upload["id"], "time": 0.2, "width": 30},
            )
            self.assertEqual(status, 200, body)
            preview = json.loads(body)
            self.assertEqual(preview["cols"], 30)
            self.assertEqual(preview["mode"], "chars")
            self.assertEqual(len(preview["text"].split("\n")), preview["rows"])
            self.assertEqual(
                len(base64.b64decode(preview["fg"])),
                preview["cols"] * preview["rows"] * 3,
            )

            # Постоянный декодер должен перематываться и вперёд, и назад.
            for moment in (0.0, 0.3, 0.1):
                status, _, body = self._request(
                    "/api/video/frame",
                    {"id": upload["id"], "time": moment, "width": 20},
                )
                self.assertEqual(status, 200, body)
                frame = json.loads(body)
                self.assertAlmostEqual(frame["time"], moment, places=2)

            status, headers, data = self._request(
                "/api/export",
                {
                    "source": "video",
                    "id": upload["id"],
                    "format": "mp4",
                    "width": 20,
                    "font_size": 8,
                },
            )
            self.assertEqual(status, 200, data[:200])
            self.assertEqual(headers["Content-Type"], "video/mp4")
            self.assertGreater(len(data), 1000)

            output = folder / "out.mp4"
            output.write_bytes(data)
            capture = cv2.VideoCapture(str(output))
            try:
                self.assertTrue(capture.isOpened())
                ok, _ = capture.read()
                self.assertTrue(ok)
            finally:
                capture.release()


if __name__ == "__main__":
    unittest.main()
