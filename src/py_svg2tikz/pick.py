"""Qué elemento del SVG hay en un punto del dibujo: para elegir con el ratón, en la ventana, lo que se convierte.

El SVG se lee como para convertirlo, con el lienzo entero, y se busca de arriba abajo (del último dibujado al
primero) la figura que contiene el punto: dentro de su relleno, o cerca de su trazo. Se devuelve el id del
elemento más interno que la dibuja y que tiene id (los que no lo tienen no se pueden pedir con --id), con su caja.
"""

from __future__ import annotations

import math

from .geometry import sample, union_bbox
from .model import PathItem, Scope, TextItem
from .options import Options
from .units import PT_PER


def flatten(items, inherited: str = ""):
    """(item, the id that draws it) of every item, in drawing order."""
    for it in items:
        source = it.source or inherited
        if isinstance(it, Scope):
            yield from flatten(it.children, source)
        else:
            yield it, source


def _inside(pt, polys, even_odd: bool) -> bool:
    """Whether PT is inside the polygons (the winding rule, or even-odd)."""
    x, y = pt
    winding = 0
    crossings = 0
    for poly in polys:
        for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
            if (y0 <= y) != (y1 <= y):
                t = (y - y0) / (y1 - y0)
                if x0 + t * (x1 - x0) > x:
                    crossings += 1
                    winding += 1 if y1 > y0 else -1
    return crossings % 2 == 1 if even_odd else winding != 0


def _near(pt, polys, closed: list[bool], reach: float) -> bool:
    for poly, c in zip(polys, closed):
        pairs = list(zip(poly, poly[1:] + (poly[:1] if c else [])))
        for a, b in pairs:
            dx, dy = b[0] - a[0], b[1] - a[1]
            n = dx * dx + dy * dy
            t = 0.0 if n == 0 else max(0.0, min(1.0, ((pt[0] - a[0]) * dx + (pt[1] - a[1]) * dy) / n))
            if math.dist(pt, (a[0] + t * dx, a[1] + t * dy)) <= reach:
                return True
    return False


def hit(it, pt, tol: float, unit: str) -> bool:
    if isinstance(it, PathItem):
        polys = [sample(sp, 12) for sp in it.subpaths]
        if it.style.fill is not None and _inside(pt, polys, it.style.even_odd):
            return True
        if it.style.stroke is not None:
            reach = it.style.line_width / PT_PER[unit] / 2 + tol
            return _near(pt, polys, [sp.closed for sp in it.subpaths], reach)
        return False
    if isinstance(it, TextItem) and not it.path:
        # (una caja aproximada: media eme por letra)
        size = it.size / PT_PER[unit]
        width = sum(len(r.text) for r in it.runs) * size * 0.5
        x0 = it.pos[0] - {"middle": width / 2, "end": width}.get(it.anchor, 0.0)
        return x0 - tol <= pt[0] <= x0 + width + tol and it.pos[1] - size * 0.3 - tol <= pt[1] <= it.pos[1] + size
    box = it.bbox()
    return bool(box) and box[0] - tol <= pt[0] <= box[2] + tol and box[1] - tol <= pt[1] <= box[3] + tol


def pick(data: bytes, fx: float, fy: float):
    """(id, box) of the element drawn at (FX, FY), fractions of the canvas from its top left corner; the box in
    the same fractions (x0, y0, x1, y1). None if nothing with an id is there."""
    from .document import Reader, parse_svg

    o = Options(keep_canvas=True, masks="ignore", filters="ignore", images="ignore").validate()
    drawing = Reader(parse_svg(data), o).read()
    c = drawing.canvas
    if not c or c[2] <= c[0] or c[3] <= c[1]:
        return None
    w, h = c[2] - c[0], c[3] - c[1]
    pt = (c[0] + fx * w, c[3] - fy * h)
    tol = 0.006 * math.hypot(w, h)
    found = list(flatten(drawing.items))
    for it, source in reversed(found):
        if source and hit(it, pt, tol, o.unit):
            box = union_bbox(i.bbox() for i, s in found if s == source)
            if not box:
                return source, None
            return source, ((box[0] - c[0]) / w, (c[3] - box[3]) / h, (box[2] - c[0]) / w, (c[3] - box[1]) / h)
    return None
