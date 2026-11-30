"""Ayudas comunes de las pruebas: convertir un SVG escrito en la prueba misma."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from py_svg2tikz import convert  # noqa: E402
from py_svg2tikz.options import Options  # noqa: E402


def svg(body: str, width=100, height=100, extra="") -> bytes:
    """A whole SVG document around BODY (viewBox the same as its size)."""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{width}" height="{height}" viewBox="0 0 {width} {height}" {extra}>{body}</svg>').encode()


def tikz(body: str, **options) -> str:
    """The TikZ of an SVG with BODY, with the options given (unit px-friendly: pt, 2 decimals)."""
    o = Options(**{"header": False, "precision": 3, "origin": "canvas", **options})
    code, _ = convert(svg(body), o)
    return code


def tikz_warn(body: str, **options):
    o = Options(**{"header": False, "precision": 3, "origin": "canvas", **options})
    return convert(svg(body), o)
