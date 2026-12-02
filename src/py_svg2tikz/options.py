"""Las opciones de una conversión, con sus valores por omisión (los mismos que da la línea de comandos)."""

from __future__ import annotations

import re
from dataclasses import dataclass

# Una lista de transformaciones de SVG: matrix(...), translate(...), etc., separadas por espacios o comas
_TRANSFORM_OK = re.compile(r"((matrix|translate|scale|rotate|skewX|skewY)\s*\([^()]*\)[\s,]*)+")

UNITS = ("cm", "mm", "pt", "bp", "in")
# Unidades de salida por píxel de SVG (96 por pulgada)
UNIT_PER_PX = {"cm": 2.54 / 96, "mm": 25.4 / 96, "in": 1 / 96, "pt": 72.27 / 96, "bp": 72 / 96}


@dataclass
class Options:
    unit: str = "cm"
    precision: int | None = None  # None: según el tamaño del dibujo
    scale: float = 1.0
    width: float | None = None  # tamaño buscado, en la unidad de salida
    height: float | None = None
    origin: str | None = None  # canvas, drawing, center, svg (None: drawing, o canvas con keep_canvas)
    bbox: str | None = None  # drawing, canvas, clip (None: drawing, o canvas con keep_canvas)
    keep_canvas: bool = False  # el lienzo del SVG, con sus márgenes, en lugar de solo lo dibujado
    shapes: bool = True
    simplify: str = "none"  # none, low, medium, high, extreme
    simplify_tolerance: str = ""  # en lugar de la del nivel: una longitud (0.5mm) o un porcentaje (0.3%)
    corner_angle: float = 35.0  # grados: un giro mayor es una esquina, que el ajuste de curvas respeta
    despeckle: str = ""  # quitar las motas menores que esto (longitud o porcentaje; vacío: según el nivel)
    fit_curves: bool = True  # ajustar curvas a los tramos lisos (en los niveles que lo hacen)
    merge_paths: bool = True  # juntar órdenes seguidas iguales (en los niveles que lo hacen)
    styles: bool = True
    style_threshold: int = 3
    hoist: bool = True
    text: str = "node"  # node, path, ignore
    text_mode: str = "math"  # math, escape, raw
    text_mode_attribute: str | None = None  # atributo que cambia el modo en un elemento y sus hijos
    unicode: str = "latex"  # latex: griegas y símbolos como órdenes de LaTeX; keep: como están
    subsup: str = "text"  # text (\\textsuperscript) o math ($^{...}$)
    font_size: str = "exact"  # exact, latex, none
    fonts: str = "map"  # map, none
    gradients: str = "shade"  # shade, flat, ignore
    patterns: str = "tile"  # tile (un patrón de TikZ con el contenido del SVG), flat (un color)
    filters: str = "approximate"  # approximate (sombras y desenfoques, en capas), ignore
    overlays: str = "none"  # none, accumulate (capa k desde la diapositiva k), single (solo en la k)
    masks: str = "fade"  # fade (una atenuación de TikZ hecha con el contenido de la máscara), ignore
    markers: str = "auto"  # auto (puntas donde tienen la forma del marcador), arrows, shapes, ignore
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
    picture_options: str = ""  # opciones más para el tikzpicture
    # Colores: modelo de salida y cambios (filtro, ajustes, reemplazos)
    color_model: str = "HTML"  # HTML, rgb, RGB, cmyk, gray
    color_filter: str = "none"  # none, grayscale, sepia, invert, monochrome
    brightness: float = 1.0
    contrast: float = 1.0
    saturation: float = 1.0
    hue: float = 0.0  # grados
    replace_colors: tuple = ()  # textos "red=navy" (varios por texto, con comas)
    # Geometría: se aplica a todo el dibujo, alrededor del centro del lienzo, antes de reconocer figuras
    mirror: str = "none"  # none, horizontal, vertical, both
    rotate: float = 0.0  # grados, en sentido antihorario
    skew_x: float = 0.0  # grados
    skew_y: float = 0.0
    stretch_x: float = 1.0
    stretch_y: float = 1.0
    transform: str = ""  # una lista de transformaciones de SVG
    # Deformaciones que no son afines (distort.py), después de las de arriba
    perspective: float = 0.0  # de -0.95 a 0.95: cuánto se estrecha el borde de arriba (negativo: el de abajo)
    wave: float = 0.0  # amplitud de la onda, en partes de la altura del lienzo
    wave_length: float = 1.0  # su largo, en partes del ancho del lienzo
    bulge: float = 0.0  # de -0.95 a 0.95: hacia fuera desde el centro (negativo: hacia dentro)

    @property
    def distorted(self) -> bool:
        return bool(self.perspective or self.wave or self.bulge)

    def __post_init__(self):
        # Por omisión el dibujo se recorta a lo que tiene; keep_canvas conserva el lienzo del SVG
        if self.origin is None:
            self.origin = "canvas" if self.keep_canvas else "drawing"
        if self.bbox is None:
            self.bbox = "canvas" if self.keep_canvas else "drawing"

    def validate(self) -> Options:
        """Checks every value (raises ValueError, saying which and what it may be), and returns self."""
        choices = {
            "unit": UNITS, "origin": ("canvas", "drawing", "center", "svg"), "bbox": ("drawing", "canvas", "clip"),
            "simplify": ("none", "low", "medium", "high", "extreme"), "text": ("node", "path", "ignore"),
            "text_mode": ("math", "escape", "raw"), "subsup": ("text", "math"),
            "font_size": ("exact", "latex", "none"), "fonts": ("map", "none"),
            "gradients": ("shade", "flat", "ignore"), "markers": ("auto", "arrows", "shapes", "ignore"),
            "images": ("include", "ignore"), "colors": ("smart", "inline"),
            "color_model": ("HTML", "rgb", "RGB", "cmyk", "gray"),
            "color_filter": ("none", "grayscale", "sepia", "invert", "monochrome"),
            "mirror": ("none", "horizontal", "vertical", "both"), "unicode": ("latex", "keep"),
            "patterns": ("tile", "flat"), "masks": ("fade", "ignore"), "overlays": ("none", "accumulate", "single"),
            "filters": ("approximate", "ignore"),
        }
        for name, allowed in choices.items():
            if getattr(self, name) not in allowed:
                raise ValueError(f"{name} must be one of {', '.join(allowed)}, not {getattr(self, name)!r}")
        if self.precision is not None and not (isinstance(self.precision, int) and 0 <= self.precision <= 10):
            raise ValueError("precision must be None (automatic) or a number of decimals from 0 to 10")
        for name in ("scale", "tolerance"):
            if not getattr(self, name) > 0:
                raise ValueError(f"{name} must be greater than 0")
        for name in ("width", "height"):
            value = getattr(self, name)
            if value is not None and not value > 0:
                raise ValueError(f"{name} must be greater than 0")
        for name in ("brightness", "contrast", "stretch_x", "stretch_y"):
            if not getattr(self, name) > 0:
                raise ValueError(f"{name} must be greater than 0")
        if not 0 <= self.saturation <= 10:
            raise ValueError("saturation must be between 0 and 10")
        for name in ("skew_x", "skew_y"):
            if not -89 <= getattr(self, name) <= 89:
                raise ValueError(f"{name} must be between -89 and 89 degrees")
        for name in ("perspective", "bulge"):
            if not -0.95 <= getattr(self, name) <= 0.95:
                raise ValueError(f"{name} must be between -0.95 and 0.95")
        if not -1 <= self.wave <= 1 or not self.wave_length > 0:
            raise ValueError("wave must be between -1 and 1, and its length greater than 0")
        from .colors import parse_replacements

        parse_replacements(self.replace_colors)
        if self.transform:
            from .pathdata import parse_transform

            if not _TRANSFORM_OK.fullmatch(self.transform.strip()):
                raise ValueError(f"not an SVG transform list: {self.transform!r}")
            if abs(parse_transform(self.transform).det) < 1e-12:
                raise ValueError("the transform flattens the drawing (its determinant is 0)")
        for name in ("simplify_tolerance", "despeckle"):
            text = getattr(self, name).strip()
            if text:
                try:
                    value = float(text[:-1]) if text.endswith("%") else None
                    if value is None:
                        from .units import parse_dimension

                        value = parse_dimension(text)[0]
                except ValueError:
                    raise ValueError(f"{name} must be a length (0.5mm, 1pt) or a percentage (0.3%), not "
                                     f"{text!r}") from None
                if value <= 0:
                    raise ValueError(f"{name} must be greater than 0")
        if not 1 <= self.corner_angle <= 179:
            raise ValueError("corner_angle must be between 1 and 179 degrees")
        if self.style_threshold < 2:
            raise ValueError("style_threshold must be 2 or more")
        return self

