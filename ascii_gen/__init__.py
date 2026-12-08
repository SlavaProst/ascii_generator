"""ASCII-генератор изображений и видео."""

from .core import (
    COLOR_MODES,
    DEFAULT_RAMP,
    RAMPS,
    STYLES,
    AsciiConfig,
    AsciiFrame,
    make_frame,
    resolve_ramp,
)
from .render import render_ansi, render_html, render_text

__version__ = "1.0.0"

__all__ = [
    "AsciiConfig",
    "AsciiFrame",
    "COLOR_MODES",
    "DEFAULT_RAMP",
    "RAMPS",
    "STYLES",
    "make_frame",
    "render_ansi",
    "render_html",
    "render_text",
    "resolve_ramp",
    "__version__",
]
