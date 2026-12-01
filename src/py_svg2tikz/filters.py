"""Los filtros de SVG que TikZ puede imitar: las sombras (feDropShadow, o la cadena de Inkscape) y el desenfoque.

TikZ no desenfoca. Un desenfoque gaussiano se imita con capas: la figura repetida con un contorno cada vez más
ancho, del color de la figura (o de la sombra) y poco opaco; donde se juntan todas, el color es casi pleno, y hacia
fuera se va aclarando. Todo en un scope con transparency group, para que la opacidad de la sombra valga para el
conjunto. Una sombra es eso mismo, movido, debajo de la figura; un desenfoque, eso en lugar de la figura. Los
demás filtros se dejan fuera, con un aviso.
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass

from .colors import BLACK, Color, parse_color
from .geometry import Matrix, transform_subpaths, translate
from .model import Gradient, Item, PathItem, Pattern, Scope

LAYERS = 8  # capas del desenfoque: más, más suave y más código
REACH = 2.5  # hasta dónde llega, en desviaciones típicas


@dataclass
class Effect:
    kind: str  # shadow, blur
    dx: float = 0.0  # en unidades del usuario
    dy: float = 0.0
    std: float = 0.0  # desviación típica del desenfoque, en unidades del usuario
    color: Color | None = None  # el de la sombra (None: el de la figura)
    opacity: float = 1.0


def local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _num(v, default=0.0) -> float:
    try:
        return float(str(v).split()[0].split(",")[0])
    except (ValueError, IndexError, AttributeError):
        return default


def parse(el) -> Effect | None:
    """What a <filter> does, if it is a shadow or a blur; None otherwise."""
    prims = [c for c in el if local(c.tag).startswith("fe")]
    tags = [local(c.tag) for c in prims]
    if not prims:
        return None

    def flood(e, color_key="flood-color", opacity_key="flood-opacity"):
        style = dict(kv.split(":", 1) for kv in (e.get("style") or "").split(";") if ":" in kv)
        style = {k.strip(): v.strip() for k, v in style.items()}
        c = parse_color(e.get(color_key) or style.get(color_key) or "black")
        op = _num(e.get(opacity_key) or style.get(opacity_key) or 1, 1.0)
        return (c[0] if c else BLACK), op * (c[1] if c else 1.0)

    if tags == ["feDropShadow"]:
        e = prims[0]
        color, op = flood(e)
        return Effect("shadow", _num(e.get("dx"), 2.0), _num(e.get("dy"), 2.0), _num(e.get("stdDeviation"), 2.0),
                      color, op)
    blur = next((p for p in prims if local(p.tag) == "feGaussianBlur"), None)
    offset = next((p for p in prims if local(p.tag) == "feOffset"), None)
    # La fuente se vuelve a poner encima: una sombra
    source_again = any(local(p.tag) in ("feMerge", "feComposite", "feBlend") and (
        p.get("in") == "SourceGraphic" or p.get("in2") == "SourceGraphic"
        or any(n.get("in") == "SourceGraphic" for n in p)) for p in prims[1:])
    if blur is not None and (offset is not None or source_again) and source_again:
        color, op = BLACK, 1.0
        fl = next((p for p in prims if local(p.tag) == "feFlood"), None)
        if fl is not None:
            color, op = flood(fl)
        matrix = next((p for p in prims if local(p.tag) == "feColorMatrix"), None)
        if matrix is not None:
            vals = [_num(v) for v in (matrix.get("values") or "").replace(",", " ").split()]
            if len(vals) == 20:
                # (la fila del alfa: cuánto queda de la opacidad de la fuente)
                op *= max(0.0, min(1.0, vals[18]))
                color = Color(*(max(0.0, min(1.0, vals[i * 5 + 4])) for i in range(3)))
        dx = _num(offset.get("dx")) if offset is not None else 0.0
        dy = _num(offset.get("dy")) if offset is not None else 0.0
        return Effect("shadow", dx, dy, _num(blur.get("stdDeviation")), color, op)
    if tags == ["feGaussianBlur"] and prims[0].get("in", "SourceGraphic") in ("SourceGraphic", ""):
        return Effect("blur", std=_num(prims[0].get("stdDeviation")))
    return None


def paths(items) -> list[PathItem]:
    out = []
    for it in items:
        if isinstance(it, PathItem):
            out.append(it)
        elif isinstance(it, Scope):
            out.extend(paths(it.children))
    return out


def alphas(n: int = LAYERS) -> list[float]:
    """The opacity of each layer, from the widest to the narrowest, so that where k layers overlap the colour is
    as dense as a Gaussian blur's tail there (erfc: whole at the edge, nothing at REACH deviations)."""
    target = [math.erfc((j - 0.5) / n * REACH / math.sqrt(2)) for j in range(1, n + 1)]  # banda j, de dentro afuera
    out = []
    below = 0.0  # lo que ya cubren las capas más anchas
    for c in reversed(target):
        a = 1 - (1 - c) / (1 - below) if below < 1 else 0.0
        out.append(max(0.0, min(1.0, a)))
        below = c
    return out


def layers(it: PathItem, color: Color | None, radius_pt: float, shift: tuple, m_out: Matrix) -> list[Item]:
    """IT blurred by RADIUS_PT, as layers of growing outline, in COLOR (None: its own), moved by SHIFT; the last
    one is the figure itself, whole."""
    st = it.style
    own = st.fill if st.fill is not None else st.stroke
    if isinstance(own, (Gradient, Pattern)):
        own = own.average()
    paint = color or own
    if paint is None:
        return []
    subs = transform_subpaths(it.subpaths, translate(*shift)) if shift != (0, 0) else it.subpaths
    out = []
    base = st.line_width if st.stroke is not None else 0.0
    for j, a in enumerate(alphas() + [1.0]):
        s = copy.copy(st)
        s.fill = paint if st.fill is not None else None
        s.stroke = paint
        s.fill_opacity = s.stroke_opacity = round(a, 3)
        s.opacity = 1.0
        s.line_width = base + 2 * radius_pt * (LAYERS - j) / LAYERS
        if s.line_width <= 0:
            s.stroke = None
        s.join, s.cap, s.dash, s.start, s.end = "round", "round", None, None, None
        out.append(PathItem(subpaths=subs, style=s))
    return out


def apply(effect: Effect, items: list[Item], m: Matrix, pt_per_unit: float) -> list[Item]:
    """ITEMS with EFFECT: a shadow under them, or blurred in their place (text and images stay as they are)."""
    radius = REACH * effect.std * m.scale * pt_per_unit  # pt
    shift = m.apply_vector((effect.dx, effect.dy))
    blurred: list[Item] = []
    for it in paths(items):
        blurred.extend(layers(it, effect.color, radius, shift, m))
    if not blurred:
        return items
    group = Scope(children=blurred, opacity=min(effect.opacity, 0.999))
    if effect.kind == "shadow":
        return [group] + items
    # Desenfoque: las figuras, en capas; lo demás, igual
    rest = [it for it in items if not isinstance(it, (PathItem, Scope))]
    group.opacity = 0.999  # (transparency group: las capas no se suman con lo de debajo)
    return [group] + rest
