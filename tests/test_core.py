from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from ascii_gen.core import (
    AsciiConfig,
    make_frame,
    mono_color,
    resolve_ramp,
    to_rgb,
)
from ascii_gen.render import (
    render_ansi,
    render_html,
    render_html_fragment,
    render_text,
    rgb_to_ansi16,
    rgb_to_ansi256,
)
from ascii_gen.video import export_video, render_frame_image

ROOT = Path(__file__).resolve().parents[1]


class CoreTests(unittest.TestCase):
    def test_black_maps_to_space(self) -> None:
        cfg = AsciiConfig(width=10, color="mono", ramp="@%#*+=-:. ")
        frame = make_frame(Image.new("RGB", (100, 50), (0, 0, 0)), cfg)
        self.assertEqual(set(frame.chars[0]), {" "})

    def test_white_maps_to_dense_character(self) -> None:
        cfg = AsciiConfig(width=10, color="mono", ramp="@%#*+=-:. ")
        frame = make_frame(Image.new("RGB", (100, 50), (255, 255, 255)), cfg)
        self.assertEqual(set(frame.chars[0]), {"@"})

    def test_invert(self) -> None:
        cfg = AsciiConfig(width=10, color="mono", invert=True)
        frame = make_frame(Image.new("RGB", (100, 50), (0, 0, 0)), cfg)
        self.assertEqual(set(frame.chars[0]), {"@"})

    def test_grid_size_keeps_proportions(self) -> None:
        cfg = AsciiConfig(width=100, aspect=0.5)
        frame = make_frame(Image.new("RGB", (200, 100)), cfg)
        self.assertEqual((frame.cols, frame.rows), (100, 25))

    def test_colors_shape(self) -> None:
        cfg = AsciiConfig(
            width=30,
            boost=0.0,
            tint="none",
            tint_strength=0.0,
            posterize=0.0,
        )
        frame = make_frame(Image.new("RGB", (300, 200), (10, 200, 30)), cfg)
        self.assertEqual(frame.colors.shape, (frame.rows, frame.cols, 3))
        self.assertTrue((frame.colors == np.array([10, 200, 30])).all())

    def test_boost_lightens_colors(self) -> None:
        cfg = AsciiConfig(width=10, boost=0.5)
        frame = make_frame(Image.new("RGB", (100, 100), (80, 80, 80)), cfg)
        self.assertTrue((frame.colors > 80).all())

    def test_boost_preserves_hue_and_black(self) -> None:
        cfg = AsciiConfig(width=10, boost=0.5)
        frame = make_frame(Image.new("RGB", (100, 100), (0, 0, 80)), cfg)
        color = frame.colors[0, 0]
        self.assertEqual(int(color[0]), 0)
        self.assertEqual(int(color[1]), 0)
        self.assertGreater(int(color[2]), 80)

        black = make_frame(Image.new("RGB", (100, 100), (0, 0, 0)), cfg)
        self.assertTrue((black.colors == 0).all())

    def test_edge_enhances_local_contrast(self) -> None:
        half = np.zeros((100, 200, 3), dtype=np.uint8)
        half[:, :100] = 60
        half[:, 100:] = 190
        image = Image.fromarray(half)

        flat = AsciiConfig(width=20, color="mono", edge=0.0)
        sharp = AsciiConfig(width=20, color="mono", edge=0.8)
        plain_chars = make_frame(image, flat).chars
        sharp_chars = make_frame(image, sharp).chars
        self.assertNotEqual(plain_chars, sharp_chars)

    def test_edge_keeps_uniform_area(self) -> None:
        image = Image.new("RGB", (100, 100), (128, 128, 128))
        flat = make_frame(image, AsciiConfig(width=10, color="mono", edge=0.0))
        sharp = make_frame(image, AsciiConfig(width=10, color="mono", edge=0.8))
        self.assertEqual(flat.chars, sharp.chars)

    def test_saturation_zero_makes_gray(self) -> None:
        cfg = AsciiConfig(
            width=10,
            saturation=0.0,
            boost=0.0,
            tint="none",
            tint_strength=0.0,
            posterize=0.0,
        )
        frame = make_frame(Image.new("RGB", (100, 100), (120, 60, 20)), cfg)
        color = frame.colors[0, 0].astype(np.int16)
        self.assertLessEqual(int(color.max() - color.min()), 1)

    def test_saturation_preserves_luminance(self) -> None:
        cfg = AsciiConfig(
            width=10,
            saturation=1.6,
            boost=0.0,
            tint="none",
            tint_strength=0.0,
            posterize=0.0,
        )
        frame = make_frame(Image.new("RGB", (100, 100), (100, 80, 120)), cfg)

        weights = np.array([0.2126, 0.7152, 0.0722], dtype=np.float64)

        def lum(rgb) -> float:
            return float(np.dot(np.asarray(rgb, dtype=np.float64), weights) / 255.0)

        self.assertAlmostEqual(lum((100, 80, 120)), lum(frame.colors[0, 0]), delta=0.01)
        self.assertGreater(int(np.ptp(frame.colors[0, 0])), 40)

    def test_blocks_apply_saturation(self) -> None:
        cfg = AsciiConfig(
            width=10,
            style="blocks",
            saturation=0.0,
            boost=0.0,
            tint="none",
            tint_strength=0.0,
            posterize=0.0,
        )
        frame = make_frame(Image.new("RGB", (100, 100), (120, 60, 20)), cfg)
        for color in (frame.top[0, 0], frame.bottom[0, 0]):
            channel = color.astype(np.int16)
            self.assertLessEqual(int(channel.max() - channel.min()), 1)

    def test_edge_and_saturation_validation(self) -> None:
        with self.assertRaises(ValueError):
            AsciiConfig(edge=-0.01)
        with self.assertRaises(ValueError):
            AsciiConfig(edge=1.01)
        with self.assertRaises(ValueError):
            AsciiConfig(saturation=-0.01)
        with self.assertRaises(ValueError):
            AsciiConfig(saturation=3.01)

    def test_new_control_validation(self) -> None:
        for kwargs in (
            {"contrast": 0.4},
            {"contrast": 3.1},
            {"structure": -0.1},
            {"structure": 1.1},
            {"tint": "purple"},
            {"tint_strength": -0.1},
            {"posterize": 1.1},
            {"scanlines": -0.1},
            {"vignette": 1.2},
            {"glow": -0.2},
        ):
            with self.assertRaises(ValueError, msg=kwargs):
                AsciiConfig(**kwargs)

    def test_defaults_keep_terminal_vibe(self) -> None:
        cfg = AsciiConfig()
        self.assertEqual(cfg.tint, "green")
        self.assertGreater(cfg.tint_strength, 0.0)
        self.assertGreater(cfg.scanlines, 0.0)
        self.assertGreater(cfg.structure, 0.0)
        self.assertLess(cfg.gamma, 1.0)

    def test_tint_replaces_colors_with_phosphor_palette(self) -> None:
        cfg = AsciiConfig(
            width=10,
            boost=0.0,
            saturation=1.0,
            tint="green",
            tint_strength=1.0,
            posterize=0.0,
        )
        frame = make_frame(Image.new("RGB", (100, 100), (255, 255, 255)), cfg)
        self.assertEqual(tuple(int(v) for v in frame.colors[0, 0]), (108, 255, 174))

    def test_posterize_limits_color_levels(self) -> None:
        gradient = np.repeat(
            np.arange(256, dtype=np.uint8)[None, :, None], 3, axis=2
        )
        image = Image.fromarray(np.repeat(gradient, 64, axis=0))
        cfg = AsciiConfig(
            width=64,
            boost=0.0,
            tint="none",
            tint_strength=0.0,
            posterize=1.0,
        )
        frame = make_frame(image, cfg)
        self.assertLessEqual(len(np.unique(frame.colors)), 2)

    def test_structure_adds_direction_glyphs(self) -> None:
        array = np.full((200, 200, 3), 50, dtype=np.uint8)
        array[:, 100:] = 110
        image = Image.fromarray(array)
        plain = make_frame(
            image,
            AsciiConfig(width=20, structure=0.0, scanlines=0.0, glow=0.0),
        )
        enhanced = make_frame(
            image,
            AsciiConfig(width=20, structure=1.0, scanlines=0.0, glow=0.0),
        )
        plain_text = "".join(plain.chars)
        enhanced_text = "".join(enhanced.chars)
        self.assertFalse(set("|/\\") & set(plain_text))
        self.assertTrue(set("|/\\") & set(enhanced_text))

    def test_structure_leaves_bright_fields_alone(self) -> None:
        cfg = AsciiConfig(width=20, structure=1.0)
        image = Image.new("RGB", (200, 100), (255, 255, 255))
        plain = make_frame(image, AsciiConfig(width=20, structure=0.0))
        enhanced = make_frame(image, cfg)
        self.assertEqual(plain.chars, enhanced.chars)

    def test_mono_color_follows_tint(self) -> None:
        plain = mono_color(AsciiConfig(tint="none", tint_strength=0.0))
        green = mono_color(
            AsciiConfig(tint="green", tint_strength=1.0)
        )
        self.assertEqual(plain, (235, 240, 245))
        self.assertGreater(green[1], green[0])
        self.assertGreater(green[1], green[2])

    def test_blocks_have_two_halves(self) -> None:
        cfg = AsciiConfig(width=20, style="blocks")
        frame = make_frame(Image.new("RGB", (200, 100)), cfg)
        self.assertIsNotNone(frame.top)
        self.assertIsNotNone(frame.bottom)
        self.assertEqual(frame.top.shape, (frame.rows, frame.cols, 3))
        self.assertEqual(frame.bottom.shape, (frame.rows, frame.cols, 3))
        self.assertEqual(len(frame.chars), frame.rows)

    def test_alpha_is_composited_on_black(self) -> None:
        transparent = Image.new("RGBA", (4, 4), (255, 255, 255, 0))
        self.assertEqual(to_rgb(transparent).getpixel((0, 0)), (0, 0, 0))

    def test_custom_ramp(self) -> None:
        self.assertEqual(resolve_ramp("standard"), "@%#*+=-:. ")
        self.assertEqual(resolve_ramp(" .#"), " .#")
        with self.assertRaises(ValueError):
            resolve_ramp("")

    def test_dither_does_not_change_grid(self) -> None:
        cfg = AsciiConfig(width=40, dither=True)
        frame = make_frame(Image.new("RGB", (400, 200)), cfg)
        self.assertEqual(len(frame.chars), frame.rows)
        self.assertTrue(all(len(row) == frame.cols for row in frame.chars))


class RenderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.image = Image.new("RGB", (200, 100), (120, 60, 220))

    def test_text_has_no_ansi(self) -> None:
        cfg = AsciiConfig(width=20, color="truecolor")
        frame = make_frame(self.image, cfg)
        text = render_text(frame)
        self.assertNotIn("\x1b", text)
        self.assertEqual(len(text.splitlines()), frame.rows)

    def test_ansi_truecolor(self) -> None:
        cfg = AsciiConfig(width=20, color="truecolor")
        frame = make_frame(self.image, cfg)
        output = render_ansi(frame, cfg)
        self.assertIn("\x1b[38;2;", output)
        self.assertIn("\x1b[0m", output)
        self.assertEqual(len(output.splitlines()), frame.rows)

    def test_ansi_mono_has_no_escapes(self) -> None:
        cfg = AsciiConfig(width=20, color="mono")
        frame = make_frame(self.image, cfg)
        self.assertNotIn("\x1b", render_ansi(frame, cfg))

    def test_ansi_256(self) -> None:
        cfg = AsciiConfig(width=20, color="256")
        frame = make_frame(self.image, cfg)
        self.assertIn("\x1b[38;5;", render_ansi(frame, cfg))

    def test_ansi16(self) -> None:
        cfg = AsciiConfig(width=20, color="16")
        frame = make_frame(self.image, cfg)
        self.assertIn("\x1b[", render_ansi(frame, cfg))

    def test_blocks_ansi(self) -> None:
        cfg = AsciiConfig(width=20, color="truecolor", style="blocks")
        frame = make_frame(self.image, cfg)
        output = render_ansi(frame, cfg)
        self.assertIn("▀", output)
        self.assertIn("48;2;", output)

    def test_html_escapes_ramp(self) -> None:
        cfg = AsciiConfig(width=20, color="mono", ramp="<&> ")
        gradient = Image.fromarray(
            np.repeat(np.arange(256, dtype=np.uint8)[:, None, None], 3, axis=2)
        )
        frame = make_frame(gradient, cfg)
        output = render_html(frame, cfg)
        self.assertIn("&lt;", output)
        self.assertIn("&amp;", output)
        self.assertIn("&gt;", output)
        self.assertNotIn("<&>", output)

    def test_html_contains_color_spans(self) -> None:
        cfg = AsciiConfig(width=20, color="truecolor")
        frame = make_frame(self.image, cfg)
        output = render_html(frame, cfg, title="Test")
        self.assertIn('<span style="color:#', output)
        self.assertIn("<title>Test</title>", output)

    def test_html_fragment_has_no_page_wrapper(self) -> None:
        cfg = AsciiConfig(width=20, color="truecolor")
        frame = make_frame(self.image, cfg)
        fragment = render_html_fragment(frame, cfg)
        self.assertIn('<span style="color:#', fragment)
        self.assertNotIn("<!doctype", fragment.lower())
        self.assertNotIn("<html", fragment.lower())
        self.assertNotIn("<style", fragment.lower())

    def test_html_fragment_blocks(self) -> None:
        cfg = AsciiConfig(width=20, color="truecolor", style="blocks")
        frame = make_frame(self.image, cfg)
        fragment = render_html_fragment(frame, cfg)
        self.assertIn("▀", fragment)
        self.assertIn("background:#", fragment)

    def test_render_frame_image(self) -> None:
        cfg = AsciiConfig(width=20, color="truecolor")
        frame = make_frame(Image.new("RGB", (200, 100), (255, 255, 255)), cfg)
        image = render_frame_image(frame, cfg, font_size=10)
        self.assertEqual(image.mode, "RGB")
        self.assertGreater(image.width, 0)
        self.assertGreater(image.height, 0)
        self.assertIsNotNone(image.getbbox())

    def test_html_background_tint(self) -> None:
        cfg = AsciiConfig(width=20, color="truecolor", bg_tint=0.25)
        frame = make_frame(self.image, cfg)
        output = render_html(frame, cfg)
        self.assertIn("background:#", output)

    def test_ansi_background_tint(self) -> None:
        cfg = AsciiConfig(width=20, color="truecolor", bg_tint=0.25)
        frame = make_frame(self.image, cfg)
        output = render_ansi(frame, cfg)
        self.assertIn("48;2;", output)

    def test_html_contains_crt_overlays(self) -> None:
        cfg = AsciiConfig(
            width=20,
            color="truecolor",
            scanlines=0.5,
            vignette=0.5,
            glow=0.5,
        )
        frame = make_frame(self.image, cfg)
        output = render_html(frame, cfg)
        self.assertIn("repeating-linear-gradient", output)
        self.assertIn("radial-gradient", output)
        self.assertIn("text-shadow", output)

    def test_html_mono_uses_tint_color(self) -> None:
        cfg = AsciiConfig(width=20, color="mono", tint="green", tint_strength=1.0)
        frame = make_frame(self.image, cfg)
        output = render_html(frame, cfg)
        self.assertIn("color:#", output)
        self.assertNotIn("#eef2f8", output)

    def test_png_raster_effects_change_image(self) -> None:
        image = Image.new("RGB", (200, 100), (200, 200, 200))
        plain_cfg = AsciiConfig(
            width=20,
            color="truecolor",
            scanlines=0.0,
            vignette=0.0,
            glow=0.0,
        )
        fx_cfg = AsciiConfig(
            width=20,
            color="truecolor",
            scanlines=0.6,
            vignette=0.4,
            glow=0.0,
        )
        plain = np.asarray(
            render_frame_image(
                make_frame(image, plain_cfg), plain_cfg, font_size=10
            ),
            dtype=np.float32,
        )
        enhanced = np.asarray(
            render_frame_image(
                make_frame(image, fx_cfg), fx_cfg, font_size=10
            ),
            dtype=np.float32,
        )
        self.assertEqual(plain.shape, enhanced.shape)
        self.assertLess(enhanced.mean(), plain.mean())

    def test_png_glow_brightens_around_glyphs(self) -> None:
        image = Image.new("RGB", (100, 100), (255, 255, 255))
        plain_cfg = AsciiConfig(
            width=10, color="truecolor", scanlines=0.0, vignette=0.0, glow=0.0
        )
        glow_cfg = AsciiConfig(
            width=10, color="truecolor", scanlines=0.0, vignette=0.0, glow=0.8
        )
        plain = np.asarray(
            render_frame_image(
                make_frame(image, plain_cfg), plain_cfg, font_size=16
            ),
            dtype=np.float32,
        )
        glowing = np.asarray(
            render_frame_image(
                make_frame(image, glow_cfg), glow_cfg, font_size=16
            ),
            dtype=np.float32,
        )
        self.assertGreater(glowing.mean(), plain.mean())

    def test_ansi256_bounds(self) -> None:
        for color in [(0, 0, 0), (255, 255, 255), (255, 0, 0), (7, 99, 200)]:
            index = rgb_to_ansi256(*color)
            self.assertGreaterEqual(index, 16)
            self.assertLessEqual(index, 255)
        self.assertEqual(rgb_to_ansi256(0, 0, 0), 16)
        self.assertEqual(rgb_to_ansi256(255, 255, 255), 231)

    def test_ansi256_primary_colors(self) -> None:
        self.assertEqual(rgb_to_ansi256(255, 0, 0), 196)
        self.assertEqual(rgb_to_ansi256(0, 255, 0), 46)
        self.assertEqual(rgb_to_ansi256(0, 0, 255), 21)
        self.assertEqual(rgb_to_ansi256(255, 255, 0), 226)
        self.assertEqual(rgb_to_ansi256(0, 255, 255), 51)
        self.assertEqual(rgb_to_ansi256(255, 0, 255), 201)

    def test_ansi16_primary_colors(self) -> None:
        self.assertEqual(rgb_to_ansi16(255, 0, 0), 91)
        self.assertEqual(rgb_to_ansi16(0, 255, 0), 92)
        self.assertEqual(rgb_to_ansi16(0, 0, 255), 94)
        self.assertEqual(rgb_to_ansi16(255, 255, 255), 97)


class VideoTests(unittest.TestCase):
    def test_export_short_video(self) -> None:
        try:
            import cv2
        except ImportError:
            self.skipTest("OpenCV не установлен")

        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            source = folder / "input.mp4"
            output = folder / "output.mp4"

            writer = cv2.VideoWriter(
                str(source),
                cv2.VideoWriter_fourcc(*"mp4v"),
                10,
                (64, 48),
            )
            if not writer.isOpened():
                self.skipTest("Кодек mp4v недоступен")
            try:
                for index in range(6):
                    frame = np.zeros((48, 64, 3), dtype=np.uint8)
                    frame[:, :, 2] = 200
                    cv2.circle(
                        frame,
                        (10 + index * 8, 24),
                        6,
                        (255, 255, 255),
                        -1,
                    )
                    writer.write(frame)
            finally:
                writer.release()

            cfg = AsciiConfig(width=20, color="truecolor")
            count = export_video(source, output, cfg, fps=10, font_size=8)
            self.assertEqual(count, 6)
            self.assertTrue(output.exists())

            cap = cv2.VideoCapture(str(output))
            try:
                self.assertTrue(cap.isOpened())
                ok, frame = cap.read()
                self.assertTrue(ok)
                self.assertGreater(frame.shape[0], 0)
                self.assertGreater(frame.shape[1], 0)
            finally:
                cap.release()


class CliTests(unittest.TestCase):
    def test_image_to_txt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            source = folder / "input.png"
            output = folder / "output.txt"
            Image.new("RGB", (64, 64), (90, 140, 210)).save(source)

            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "ascii_gen",
                    "image",
                    str(source),
                    "-w",
                    "20",
                    "-c",
                    "mono",
                    "-o",
                    str(output),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output.exists())
            self.assertTrue(output.read_text(encoding="utf-8").strip())

    def test_presets_command(self) -> None:
        result = subprocess.run(
            [sys.executable, "-m", "ascii_gen", "presets"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("standard", result.stdout)


if __name__ == "__main__":
    unittest.main()
