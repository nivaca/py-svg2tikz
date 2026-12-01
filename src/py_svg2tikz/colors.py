"""Colores: lectura de los de SVG y CSS (nombres, #rgb, rgb(), hsl()) y nombres para xcolor.

Un color que coincide con uno de los colores básicos de xcolor se escribe con ese nombre (red, teal...). Los demás
se definen con \\definecolor: con su nombre de CSS si lo tienen (steelblue), o con su código (cFF8800).
"""

from __future__ import annotations

import colorsys
import re
from dataclasses import dataclass

# Los 147 nombres de CSS, con su valor
_CSS = """aliceblue f0f8ff antiquewhite faebd7 aqua 00ffff aquamarine 7fffd4 azure f0ffff beige f5f5dc bisque ffe4c4
black 000000 blanchedalmond ffebcd blue 0000ff blueviolet 8a2be2 brown a52a2a burlywood deb887 cadetblue 5f9ea0
chartreuse 7fff00 chocolate d2691e coral ff7f50 cornflowerblue 6495ed cornsilk fff8dc crimson dc143c cyan 00ffff
darkblue 00008b darkcyan 008b8b darkgoldenrod b8860b darkgray a9a9a9 darkgreen 006400 darkgrey a9a9a9 darkkhaki bdb76b
darkmagenta 8b008b darkolivegreen 556b2f darkorange ff8c00 darkorchid 9932cc darkred 8b0000 darksalmon e9967a
darkseagreen 8fbc8f darkslateblue 483d8b darkslategray 2f4f4f darkslategrey 2f4f4f darkturquoise 00ced1
darkviolet 9400d3 deeppink ff1493 deepskyblue 00bfff dimgray 696969 dimgrey 696969 dodgerblue 1e90ff firebrick b22222
floralwhite fffaf0 forestgreen 228b22 fuchsia ff00ff gainsboro dcdcdc ghostwhite f8f8ff gold ffd700 goldenrod daa520
gray 808080 grey 808080 green 008000 greenyellow adff2f honeydew f0fff0 hotpink ff69b4 indianred cd5c5c indigo 4b0082
ivory fffff0 khaki f0e68c lavender e6e6fa lavenderblush fff0f5 lawngreen 7cfc00 lemonchiffon fffacd lightblue add8e6
lightcoral f08080 lightcyan e0ffff lightgoldenrodyellow fafad2 lightgray d3d3d3 lightgreen 90ee90 lightgrey d3d3d3
lightpink ffb6c1 lightsalmon ffa07a lightseagreen 20b2aa lightskyblue 87cefa lightslategray 778899
lightslategrey 778899 lightsteelblue b0c4de lightyellow ffffe0 lime 00ff00 limegreen 32cd32 linen faf0e6
magenta ff00ff maroon 800000 mediumaquamarine 66cdaa mediumblue 0000cd mediumorchid ba55d3 mediumpurple 9370db
mediumseagreen 3cb371 mediumslateblue 7b68ee mediumspringgreen 00fa9a mediumturquoise 48d1cc mediumvioletred c71585
midnightblue 191970 mintcream f5fffa mistyrose ffe4e1 moccasin ffe4b5 navajowhite ffdead navy 000080 oldlace fdf5e6
olive 808000 olivedrab 6b8e23 orange ffa500 orangered ff4500 orchid da70d6 palegoldenrod eee8aa palegreen 98fb98
paleturquoise afeeee palevioletred db7093 papayawhip ffefd5 peachpuff ffdab9 peru cd853f pink ffc0cb plum dda0dd
powderblue b0e0e6 purple 800080 rebeccapurple 663399 red ff0000 rosybrown bc8f8f royalblue 4169e1 saddlebrown 8b4513
salmon fa8072 sandybrown f4a460 seagreen 2e8b57 seashell fff5ee sienna a0522d silver c0c0c0 skyblue 87ceeb
slateblue 6a5acd slategray 708090 slategrey 708090 snow fffafa springgreen 00ff7f steelblue 4682b4 tan d2b48c
teal 008080 thistle d8bfd8 tomato ff6347 turquoise 40e0d0 violet ee82ee wheat f5deb3 white ffffff whitesmoke f5f5f5
yellow ffff00 yellowgreen 9acd32"""
CSS_COLORS: dict[str, str] = dict(zip(_CSS.split()[::2], _CSS.split()[1::2]))

# Base colours of xcolor, always defined (values in hex, from xcolor.sty)
XCOLOR_BASE = {
    "000000": "black", "ffffff": "white", "ff0000": "red", "00ff00": "green", "0000ff": "blue",
    "00ffff": "cyan", "ff00ff": "magenta", "ffff00": "yellow", "808080": "gray", "404040": "darkgray",
    "bfbfbf": "lightgray", "bf8040": "brown", "bfff00": "lime", "808000": "olive", "ff8000": "orange",
    "ffbfbf": "pink", "bf0040": "purple", "008080": "teal", "800080": "violet",
}
_XCOLOR_NAMES = set(XCOLOR_BASE.values())
# Un nombre de CSS por valor (el primero de la lista, sin las variantes "grey")
_CSS_BY_HEX: dict[str, str] = {}
for _name, _hex in CSS_COLORS.items():
    if "grey" not in _name:
        _CSS_BY_HEX.setdefault(_hex, _name)


@dataclass(frozen=True)
class Color:
    r: float
    g: float
    b: float

    @property
    def hex(self) -> str:
        return "".join(f"{round(max(0.0, min(1.0, v)) * 255):02x}" for v in (self.r, self.g, self.b))

    @classmethod
    def from_hex(cls, h: str) -> Color:
        return cls(int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255)

    def mix(self, other: Color, t: float) -> Color:
        return Color(self.r + (other.r - self.r) * t, self.g + (other.g - self.g) * t,
                     self.b + (other.b - self.b) * t)


BLACK = Color(0, 0, 0)

_FUNC = re.compile(r"^(rgba?|hsla?)\(\s*([^)]*)\)$")


def _channel(text: str, scale: float) -> float:
    text = text.strip()
    if text.endswith("%"):
        return float(text[:-1]) / 100
    return float(text) / scale


def parse_color(text: str | None) -> tuple[Color, float] | None:
    """(colour, alpha) of a CSS colour, or None if TEXT is not one (none, url(...), garbage)."""
    if not text:
        return None
    t = text.strip().lower()
    if t in CSS_COLORS:
        return Color.from_hex(CSS_COLORS[t]), 1.0
    if t == "transparent":
        return BLACK, 0.0
    if t.startswith("#"):
        h = t[1:]
        if len(h) in (3, 4):
            h = "".join(ch * 2 for ch in h)
        if len(h) not in (6, 8) or not re.fullmatch(r"[0-9a-f]+", h):
            return None
        alpha = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
        return Color.from_hex(h[:6]), alpha
    m = _FUNC.match(t)
    if not m:
        return None
    # Admite comas o espacios, y "/ alfa" (CSS Color 4)
    parts = [p for p in re.split(r"[\s,/]+", m.group(2)) if p]
    try:
        if m.group(1).startswith("rgb"):
            if len(parts) < 3:
                return None
            r, g, b = (_channel(p, 255) for p in parts[:3])
            color = Color(r, g, b)
        else:
            if len(parts) < 3:
                return None
            hue = float(re.sub("deg$", "", parts[0])) / 360 % 1
            s, light = _channel(parts[1], 100), _channel(parts[2], 100)
            color = Color(*colorsys.hls_to_rgb(hue, light, s))
        alpha = _channel(parts[3], 1) if len(parts) > 3 else 1.0
    except ValueError:
        return None
    return Color(*(max(0.0, min(1.0, v)) for v in (color.r, color.g, color.b))), max(0.0, min(1.0, alpha))


MODELS = ("HTML", "rgb", "RGB", "cmyk", "gray")
FILTERS = ("none", "grayscale", "sepia", "invert", "monochrome")


def luma(c: Color) -> float:
    """The brightness of C as the eye sees it (Rec. 709 weights)."""
    return 0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b


def cmyk(c: Color) -> tuple[float, float, float, float]:
    """C in CMYK, by the usual naive conversion (as xcolor does it): no colour profile."""
    k = 1 - max(c.r, c.g, c.b)
    if k >= 1 - 1e-12:
        return 0.0, 0.0, 0.0, 1.0
    return ((1 - c.r - k) / (1 - k), (1 - c.g - k) / (1 - k), (1 - c.b - k) / (1 - k), k)


def _f(v: float) -> str:
    """A component between 0 and 1, with up to four decimals."""
    text = f"{max(0.0, min(1.0, v)):.4f}".rstrip("0").rstrip(".")
    return text or "0"


def spec(c: Color, model: str) -> str:
    """C as the values of \\definecolor in MODEL (HTML: 4682B4; rgb: 0.2745,0.5098,0.7059; cmyk...)."""
    if model == "HTML":
        return c.hex.upper()
    if model == "RGB":
        return ",".join(str(int(c.hex[i:i + 2], 16)) for i in (0, 2, 4))
    if model == "cmyk":
        return ",".join(_f(v) for v in cmyk(c))
    if model == "gray":
        return _f(luma(c))
    return ",".join(_f(v) for v in (c.r, c.g, c.b))


def inline(c: Color, model: str) -> str:
    """C written in an option, without \\definecolor (an expression of xcolor)."""
    if model == "cmyk":
        cy, m, y, k = cmyk(c)
        return f"{{cmyk,1:cyan,{_f(cy)};magenta,{_f(m)};yellow,{_f(y)};black,{_f(k)}}}"
    if model == "gray":
        return f"{{gray,1:white,{_f(luma(c))}}}"
    r, g, b = (int(c.hex[i:i + 2], 16) for i in (0, 2, 4))
    return f"{{rgb,255:red,{r};green,{g};blue,{b}}}"


class ColorTransform:
    """Changes every colour of the drawing: replaced colours first, then hue, saturation, brightness and
    contrast, then a filter (grayscale, sepia, invert, monochrome)."""

    def __init__(self, filter: str = "none", brightness: float = 1.0, contrast: float = 1.0,
                 saturation: float = 1.0, hue: float = 0.0, replace: dict[str, Color] | None = None):
        self.filter = filter
        self.brightness = brightness
        self.contrast = contrast
        self.saturation = saturation
        self.hue = hue
        self.replace = replace or {}

    @property
    def active(self) -> bool:
        return bool(self.filter != "none" or self.brightness != 1 or self.contrast != 1 or self.saturation != 1
                    or self.hue % 360 or self.replace)

    def __call__(self, c: Color) -> Color:
        if c.hex in self.replace:
            c = self.replace[c.hex]
        if self.hue % 360 or self.saturation != 1:
            h, light, sat = colorsys.rgb_to_hls(c.r, c.g, c.b)
            h = (h + self.hue / 360) % 1
            sat = max(0.0, min(1.0, sat * self.saturation))
            c = Color(*colorsys.hls_to_rgb(h, light, sat))
        if self.brightness != 1:
            c = Color(*(v * self.brightness for v in (c.r, c.g, c.b)))
        if self.contrast != 1:
            c = Color(*((v - 0.5) * self.contrast + 0.5 for v in (c.r, c.g, c.b)))
        f = self.filter
        if f == "grayscale":
            y = luma(_clamp(c))
            c = Color(y, y, y)
        elif f == "sepia":
            r, g, b = _clamp(c).r, _clamp(c).g, _clamp(c).b
            # La matriz de sepia de los filtros de CSS
            c = Color(0.393 * r + 0.769 * g + 0.189 * b, 0.349 * r + 0.686 * g + 0.168 * b,
                      0.272 * r + 0.534 * g + 0.131 * b)
        elif f == "invert":
            c = _clamp(c)
            c = Color(1 - c.r, 1 - c.g, 1 - c.b)
        elif f == "monochrome":
            # Blanco lo claro, negro lo demás
            c = Color(1, 1, 1) if luma(_clamp(c)) >= 0.5 else Color(0, 0, 0)
        return _clamp(c)


def _clamp(c: Color) -> Color:
    return Color(*(max(0.0, min(1.0, v)) for v in (c.r, c.g, c.b)))


def parse_replacements(texts) -> dict[str, Color]:
    """{hex: colour} from items like "red=navy" or "#ff0000=#000080", several per text, separated by commas or
    spaces (raises ValueError)."""
    import re

    out: dict[str, Color] = {}
    for text in texts or ():
        for item in re.split(r"[,\s]+", str(text).strip()):
            if not item:
                continue
            if "=" not in item:
                raise ValueError(f"not a replacement: {item!r} (use FROM=TO, as red=navy)")
            a, b = item.split("=", 1)
            ca, cb = parse_color(a), parse_color(b)
            if ca is None or cb is None:
                raise ValueError(f"not a colour: {a if ca is None else b!r}")
            out[ca[0].hex] = cb[0]
    return out


class ColorNames:
    """Gives each colour a name for xcolor, and remembers which ones need \\definecolor."""

    def __init__(self, mode: str = "smart", model: str = "HTML"):
        self.mode = mode
        self.model = model
        self.defined: dict[str, Color] = {}  # nombre -> color, en orden de aparición

    def name(self, color: Color) -> str:
        h = color.hex
        if self.mode == "inline":
            # Sin \\definecolor: el color escrito en la opción misma
            return inline(color, self.model)
        # Los nombres de base de xcolor (blue, purple...) valen solo en RGB: no pasan por \definecolor, así que en
        # gris o en CMYK quedarían de color; ahí cada color se define con el modelo pedido
        if self.mode == "smart" and h in XCOLOR_BASE and self.model not in ("gray", "cmyk"):
            return XCOLOR_BASE[h]
        name = None
        if self.mode == "smart" and h in _CSS_BY_HEX:
            css = _CSS_BY_HEX[h]
            # Un nombre de CSS que xcolor usa con otro valor (green, orange...) lleva prefijo
            name = f"svg{css}" if css in _XCOLOR_NAMES else css
        if name is None:
            name = f"c{h.upper()}"
        self.defined.setdefault(name, Color.from_hex(h))
        return name

    def definitions(self) -> list[str]:
        return [f"\\definecolor{{{n}}}{{{self.model}}}{{{spec(c, self.model)}}}" for n, c in self.defined.items()]
