"""Las opciones de una conversión, con sus valores por omisión (los mismos que da la línea de órdenes)."""

from __future__ import annotations

from dataclasses import dataclass

UNITS = ("cm", "mm", "pt", "bp", "in")
# Unidades de salida por píxel de SVG (96 por pulgada)
UNIT_PER_PX = {"cm": 2.54 / 96, "mm": 25.4 / 96, "in": 1 / 96, "pt": 72.27 / 96, "bp": 72 / 96}


@dataclass
class Options:
    unit: str = "cm"
    precision: int = 3
    scale: float = 1.0
    width: float | None = None  # tamaño buscado, en la unidad de salida
    height: float | None = None
    origin: str = "canvas"  # canvas, drawing, center, svg
    bbox: str = "drawing"  # drawing, canvas, clip
    shapes: bool = True
    simplify: str = "none"  # none, low, medium, high, extreme
    styles: bool = True
    style_threshold: int = 3
    hoist: bool = True
    text: str = "node"  # node, path, ignore
    text_mode: str = "math"  # math, escape, raw
    text_mode_attribute: str | None = None  # atributo que cambia el modo en un elemento y sus hijos
    subsup: str = "text"  # text (\\textsuperscript) o math ($^{...}$)
    font_size: str = "exact"  # exact, latex, none
    fonts: str = "map"  # map, none
    gradients: str = "shade"  # shade, flat, ignore
    markers: str = "arrows"  # arrows, ignore
    images: str = "include"  # include, ignore
    image_dir: str | None = None
    image_prefix: str = "image"
    pics: bool = True
    comments: bool = True
    colors: str = "smart"  # smart, inline
    scale_lines: bool = True
    scale_text: bool = True
    only_id: str | None = None
    tolerance: float = 1e-3
    standalone: bool = False
    header: bool = True
    wrap: int = 100
