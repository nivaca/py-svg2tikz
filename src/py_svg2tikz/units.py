"""Longitudes y números de SVG: lectura de "12.5mm", "3e-2", listas de números y conversiones entre unidades."""

from __future__ import annotations

import re

# Píxeles (unidades de usuario) por unidad, a 96 por pulgada, como en CSS
PX_PER = {
    "": 1.0, "px": 1.0, "pt": 96 / 72, "pc": 16.0, "in": 96.0, "cm": 96 / 2.54, "mm": 96 / 25.4,
    "q": 96 / 101.6, "bp": 96 / 72,
}
# TeX points per unit (1 in = 72.27 pt)
PT_PER = {"pt": 1.0, "bp": 72.27 / 72, "mm": 72.27 / 25.4, "cm": 72.27 / 2.54, "in": 72.27, "px": 72.27 / 96}

NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
LENGTH = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*([a-zA-Z%]*)\s*$")


def numbers(text: str | None) -> list[float]:
    """Every number in TEXT, as SVG writes them (1.5.5 is 1.5 and .5; 1-2 is 1 and -2)."""
    return [float(m) for m in NUMBER.findall(text or "")]


def length(text: str | None, default: float | None = None, percent_of: float | None = None,
           font_size: float = 16.0) -> float | None:
    """A length in user units (px). Percentages need PERCENT_OF; em and ex use FONT_SIZE."""
    if text is None:
        return default
    m = LENGTH.match(str(text))
    if not m:
        return default
    value, unit = float(m.group(1)), m.group(2).lower()
    if unit == "%":
        return default if percent_of is None else value * percent_of / 100
    if unit == "em":
        return value * font_size
    if unit == "ex":
        return value * font_size / 2
    if unit in PX_PER:
        return value * PX_PER[unit]
    return default


def fmt(value: float, precision: int = 3) -> str:
    """A number for TikZ: rounded, without trailing zeros, without "-0"."""
    text = f"{value:.{precision}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in ("-0", ""):
        text = "0"
    return text


def parse_dimension(text: str) -> tuple[float, str]:
    """A TeX dimension given on the command line (8cm, 30mm, 2in, 100pt): (value, unit)."""
    m = re.match(r"^\s*(\d+\.?\d*|\.\d+)\s*(pt|bp|mm|cm|in|px)\s*$", text)
    if not m:
        raise ValueError(f"not a length: {text!r} (use pt, bp, mm, cm, in or px)")
    return float(m.group(1)), m.group(2)
