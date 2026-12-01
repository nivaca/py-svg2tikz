"""Texto como contornos (--text path): las letras se dibujan con las curvas de la fuente, con fontTools.

La fuente se busca con fc-match (fontconfig), por familia, peso y estilo. Si fontTools no está instalado, o no hay
fc-match, o la fuente no se encuentra, el texto vuelve a ser un nodo de TikZ y se avisa.
"""

from __future__ import annotations

import subprocess
from functools import lru_cache

from .geometry import Cubic, Line, SubPath, transform_subpaths
from .model import PathItem, Scope
from .text import is_bold, is_italic

try:  # fontTools es opcional
    from fontTools.pens.basePen import BasePen
    from fontTools.ttLib import TTFont
except ImportError:  # pragma: no cover - depende del sistema
    TTFont = None
    BasePen = object

_GENERIC = {"serif": "serif", "sans-serif": "sans-serif", "sans": "sans-serif", "monospace": "monospace",
            "cursive": "cursive", "fantasy": "fantasy", "system-ui": "sans-serif"}


def available() -> bool:
    from .programs import find

    return TTFont is not None and find("fc-match") is not None


@lru_cache(maxsize=64)
def font_file(family: str, bold: bool, italic: bool) -> str | None:
    """The file of the font fontconfig chooses for FAMILY (its first name)."""
    names = [n.strip().strip("'\"") for n in (family or "sans-serif").split(",") if n.strip()]
    name = _GENERIC.get(names[0].lower(), names[0]) if names else "sans-serif"
    pattern = f"{name}:weight={'bold' if bold else 'regular'}:slant={'italic' if italic else 'roman'}"
    try:
        from .programs import find

        out = subprocess.run([find("fc-match") or "fc-match", "-f", "%{file}", pattern], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    path = out.stdout.strip()
    return path if out.returncode == 0 and path else None


@lru_cache(maxsize=16)
def load(path: str):
    # Fuentes en colecciones (.ttc): la primera
    return TTFont(path, fontNumber=0, lazy=True)


class _Recorder(BasePen):
    """Collects a glyph's outline as subpaths, already scaled and placed."""

    def __init__(self, glyphset, place):
        super().__init__(glyphset)
        self.place = place
        self.subpaths: list[SubPath] = []
        self.cur = None

    def _moveTo(self, p):
        self.cur = SubPath(self.place(p))
        self.subpaths.append(self.cur)

    def _lineTo(self, p):
        self.cur.segments.append(Line(self.place(p)))

    def _curveToOne(self, p1, p2, p3):
        self.cur.segments.append(Cubic(self.place(p1), self.place(p2), self.place(p3)))

    def _qCurveToOne(self, p1, p2):
        # Cuadrática a cúbica
        p0 = self._getCurrentPoint()
        c1 = (p0[0] + 2 / 3 * (p1[0] - p0[0]), p0[1] + 2 / 3 * (p1[1] - p0[1]))
        c2 = (p2[0] + 2 / 3 * (p1[0] - p2[0]), p2[1] + 2 / 3 * (p1[1] - p2[1]))
        self.cur.segments.append(Cubic(self.place(c1), self.place(c2), self.place(p2)))

    def _closePath(self):
        if self.cur is not None:
            self.cur.closed = True
            self.cur = None

    _endPath = _closePath


def outline_chunk(builder, pos, runs, base):
    """The runs of a chunk of text as filled paths, or None to set it as a node instead."""
    r = builder.r
    if not available():
        r.warn("--text path needs fontTools and fc-match: text set as nodes instead")
        return None
    x, y = pos
    pieces = []  # (subpaths en espacio de usuario, estilo)
    for text, st in runs:
        path = font_file(st.get("font-family", ""), is_bold(st), is_italic(st))
        if not path:
            r.warn(f"no font found for {st.get('font-family', 'sans-serif')!r}: text set as a node")
            return None
        try:
            font = load(path)
            cmap = font.getBestCmap() or {}
            glyphs = font.getGlyphSet()
            upm = font["head"].unitsPerEm
            hmtx = font["hmtx"]
        except Exception:  # noqa: BLE001 - fuentes dañadas o de formato raro
            r.warn(f"the font {path} could not be read: text set as a node")
            return None
        size = st["_font_px"]
        s = size / upm
        if st.get("baseline-shift") in ("super", "sub"):
            # Índices: más pequeños y desplazados
            s *= 0.7
            dy = -0.35 * size if st["baseline-shift"] == "super" else 0.15 * size
        else:
            dy = 0.0
        subs: list[SubPath] = []
        for ch in text:
            name = cmap.get(ord(ch), ".notdef")
            if name not in glyphs:
                name = ".notdef"
            ox = x

            def place(p, ox=ox, s=s, dy=dy):
                return (ox + p[0] * s, y + dy - p[1] * s)

            pen = _Recorder(glyphs, place)
            glyphs[name].draw(pen)
            subs.extend(sp for sp in pen.subpaths if sp.segments)
            x += hmtx[name][0] * s
        pieces.append((subs, st))
    advance = x - pos[0]
    anchor = base.get("text-anchor", "start")
    shift = {"middle": advance / 2, "end": advance}.get(anchor, 0.0)
    from .geometry import translate

    m = builder.m @ translate(-shift, 0)
    items = []
    for subs, st in pieces:
        if not subs:
            continue
        style = builder.outline_style(st)
        if style.fill is None:
            continue
        style.even_odd = False
        items.append(PathItem(subpaths=transform_subpaths(subs, m), style=style))
    if not items:
        return Scope(children=[])
    return items[0] if len(items) == 1 else Scope(children=items)
