"""Simplificación de trazados (--simplify): menos puntos y menos curvas, a cambio de una desviación pequeña.

Cada nivel tiene una tolerancia, proporcional al tamaño del dibujo (su diagonal). Dentro de ella:

- las rectas seguidas se reducen con el algoritmo de Ramer-Douglas-Peucker;
- las cúbicas casi rectas pasan a rectas;
- las cúbicas seguidas se juntan en una sola cuando una curva, con los mismos extremos y las mismas tangentes en
  ellos, pasa a menos de la tolerancia de todos sus puntos (ajuste por mínimos cuadrados de los dos brazos);
- en los niveles altos, los subtrazados más pequeños que la tolerancia (motas) desaparecen.

El reconocimiento de figuras usa también esa tolerancia, así que lo que es casi un círculo pasa a ser un círculo.
"""

from __future__ import annotations

import math

from .geometry import Cubic, Line, SubPath, bbox, cubic_point, dist, point_line_distance, sample

# Tolerancia (fracción de la diagonal del dibujo) y decimales máximos de cada nivel
LEVELS = {
    "none": (0.0, None),
    "low": (0.0005, None),
    "medium": (0.002, None),
    "high": (0.006, 2),
    "extreme": (0.015, 2),
}


def tolerance(level: str, diagonal: float) -> float:
    return LEVELS[level][0] * diagonal


def simplify(sp: SubPath, tol: float) -> SubPath:
    """SP with fewer segments, none of its points moved more than about TOL."""
    if tol <= 0 or not sp.segments:
        return sp
    segs = _straighten(sp, tol)
    segs = _lines(sp.start, segs, tol)
    segs = _merge_cubics(sp.start, segs, tol)
    return SubPath(sp.start, segs, sp.closed)


def is_speck(sp: SubPath, tol: float) -> bool:
    """Whether SP is smaller than the tolerance (a speck that the eye won't miss)."""
    box = bbox(sample(sp, 4))
    return box is not None and math.hypot(box[2] - box[0], box[3] - box[1]) < 2 * tol


def _straighten(sp: SubPath, tol: float) -> list:
    out = []
    cur = sp.start
    for s in sp.segments:
        if isinstance(s, Cubic) and max(point_line_distance(p, cur, s.end) for p in (s.c1, s.c2)) * 0.75 <= tol:
            # (la curva se aparta de la cuerda a lo sumo 3/4 de lo que se apartan sus controles)
            s = Line(s.end)
        out.append(s)
        cur = s.end
    return out


def _lines(start, segs: list, tol: float) -> list:
    """Runs of lines reduced with Ramer-Douglas-Peucker; curves stay as they are."""
    out: list = []
    run = [start]
    for s in segs:
        if isinstance(s, Line):
            run.append(s.end)
            continue
        out.extend(Line(p) for p in _rdp(run, tol)[1:])
        out.append(s)
        run = [s.end]
    out.extend(Line(p) for p in _rdp(run, tol)[1:])
    return out


def _rdp(points: list, tol: float) -> list:
    if len(points) < 3:
        return points
    a, b = points[0], points[-1]
    worst, index = -1.0, 0
    for i in range(1, len(points) - 1):
        d = point_line_distance(points[i], a, b) if dist(a, b) > 1e-15 else dist(points[i], a)
        if d > worst:
            worst, index = d, i
    if worst <= tol:
        return [a, b]
    left = _rdp(points[: index + 1], tol)
    return left[:-1] + _rdp(points[index:], tol)


def _merge_cubics(start, segs: list, tol: float) -> list:
    """Consecutive cubics joined into one while a single cubic still fits them."""
    out: list = []
    cur = start
    i = 0
    while i < len(segs):
        s = segs[i]
        if not isinstance(s, Cubic):
            out.append(s)
            cur = s.end
            i += 1
            continue
        best = s
        j = i + 1
        group = [s]
        while j < len(segs) and isinstance(segs[j], Cubic):
            trial = _fit(cur, group + [segs[j]], tol)
            if trial is None:
                break
            group.append(segs[j])
            best = trial
            j += 1
        out.append(best)
        cur = best.end
        i = j
    return out


def _fit(p0, group: list[Cubic], tol: float) -> Cubic | None:
    """One cubic for the curves of GROUP (starting at P0), or None if it strays more than TOL."""
    # Puntos de muestra de las curvas, con su parámetro por longitud de cuerda
    pts = [p0]
    cur = p0
    for c in group:
        pts.extend(cubic_point(cur, c.c1, c.c2, c.end, k / 8) for k in range(1, 9))
        cur = c.end
    p3 = cur
    t1 = _unit(group[0].c1, p0) or _unit(group[0].c2, p0)
    t2 = _unit(group[-1].c2, p3) or _unit(group[-1].c1, p3)
    if t1 is None or t2 is None:
        return None
    # Las tangentes deben seguir siendo continuas en las uniones (no se juntan esquinas)
    joint = p0
    for a, b in zip(group, group[1:]):
        joint = a.end
        u, v = _unit(a.c2, joint), _unit(b.c1, joint)
        if u is None or v is None or u[0] * v[0] + u[1] * v[1] > -0.995:
            return None
    lengths = [0.0]
    for a, b in zip(pts, pts[1:]):
        lengths.append(lengths[-1] + dist(a, b))
    total = lengths[-1]
    if total < 1e-15:
        return None
    ts = [x / total for x in lengths]
    # Mínimos cuadrados para los largos de los brazos (Schneider, "An algorithm for automatically fitting
    # digitized curves", Graphics Gems, 1990)
    c00 = c01 = c11 = x0 = x1 = 0.0
    for p, t in zip(pts, ts):
        b0, b1, b2, b3 = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
        a1 = (t1[0] * b1, t1[1] * b1)
        a2 = (t2[0] * b2, t2[1] * b2)
        c00 += a1[0] * a1[0] + a1[1] * a1[1]
        c01 += a1[0] * a2[0] + a1[1] * a2[1]
        c11 += a2[0] * a2[0] + a2[1] * a2[1]
        rest = (p[0] - (p0[0] * (b0 + b1) + p3[0] * (b2 + b3)), p[1] - (p0[1] * (b0 + b1) + p3[1] * (b2 + b3)))
        x0 += a1[0] * rest[0] + a1[1] * rest[1]
        x1 += a2[0] * rest[0] + a2[1] * rest[1]
    det = c00 * c11 - c01 * c01
    if abs(det) < 1e-18:
        return None
    alpha1 = (x0 * c11 - x1 * c01) / det
    alpha2 = (c00 * x1 - c01 * x0) / det
    if alpha1 <= 0 or alpha2 <= 0:
        return None
    c1 = (p0[0] + t1[0] * alpha1, p0[1] + t1[1] * alpha1)
    c2 = (p3[0] + t2[0] * alpha2, p3[1] + t2[1] * alpha2)
    # Comprobación: cada punto, cerca de la curva nueva
    curve = [cubic_point(p0, c1, c2, p3, k / 64) for k in range(65)]
    for p in pts:
        if min(dist(p, q) for q in curve) > tol:
            return None
    return Cubic(c1, c2, p3)


def _unit(p, origin):
    d = dist(p, origin)
    if d < 1e-12:
        return None
    return ((p[0] - origin[0]) / d, (p[1] - origin[1]) / d)

