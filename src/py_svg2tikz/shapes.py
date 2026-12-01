"""Reconocimiento de figuras: lo que en el SVG es un trazado cualquiera pero en TikZ tiene una forma propia.

Un subtrazado cerrado de cuatro rectas alineadas con los ejes es un rectangle; si sus esquinas son cuartos de
círculo iguales, un rectangle con rounded corners; una curva cerrada que se mantiene sobre una elipse es un circle o
una ellipse. Antes se limpia: fuera los segmentos de largo cero, las cúbicas rectas pasan a rectas y las rectas
seguidas en la misma dirección se juntan. Los arcos que TikZ puede escribir (elipses con los ejes horizontales y
verticales) quedan como arc; los demás, como cúbicas.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .geometry import (Arc, Cubic, Line, Point, SubPath, canonical_ellipse, dist, point_line_distance, sample,
                       subpaths_bbox)


@dataclass
class Rect:
    p0: Point
    p1: Point
    radius: float = 0.0


@dataclass
class Ellipse:
    center: Point
    rx: float
    ry: float
    rotation: float = 0.0  # grados

    @property
    def is_circle(self) -> bool:
        return abs(self.rx - self.ry) <= 1e-9 + 1e-4 * self.rx


def clean(sp: SubPath, eps: float, merge: bool = True) -> SubPath:
    """SP without zero-length segments, with straight cubics as lines and (MERGE) collinear lines joined."""
    segs = []
    cur = sp.start
    swallowed: list = []  # los vértices que la última recta ya reemplaza (todos deben quedar cerca de ella)
    for s in sp.segments:
        if isinstance(s, Cubic):
            # Una cúbica cuyos controles están sobre la recta es una recta
            if (point_line_distance(s.c1, cur, s.end) <= eps and point_line_distance(s.c2, cur, s.end) <= eps
                    and _between(s.c1, cur, s.end, eps) and _between(s.c2, cur, s.end, eps)):
                s = Line(s.end)
        if isinstance(s, Line) and dist(cur, s.end) <= eps * 0.01:
            continue
        if isinstance(s, (Cubic, Arc)) and dist(cur, s.end) <= eps * 0.01 and _extent(cur, s) <= eps:
            continue
        if merge and isinstance(s, Line) and segs and isinstance(segs[-1], Line):
            prev_start = segs[-2].end if len(segs) > 1 else sp.start
            # Misma dirección: se junta con la anterior, si todos los vértices que la recta nueva reemplaza
            # quedan cerca de ella (comprobar solo el último dejaría que una curva suave se volviera una recta)
            trial = swallowed + [cur]
            if _forward(prev_start, cur, s.end) and all(point_line_distance(q, prev_start, s.end) <= eps * 0.1
                                                        for q in trial):
                segs[-1] = Line(s.end)
                swallowed = trial
                cur = s.end
                continue
        segs.append(s)
        swallowed = []
        cur = s.end
    out = SubPath(sp.start, segs, sp.closed)
    # Cerrado y con la última recta de vuelta al inicio: sobra (-- cycle la dibuja)
    if out.closed and segs and isinstance(segs[-1], Line) and dist(segs[-1].end, out.start) <= eps * 0.01:
        segs.pop()
    return out


def _extent(cur, s) -> float:
    pts = sample(SubPath(cur, [s]))
    return max(dist(cur, p) for p in pts)


def _between(p, a, b, eps) -> bool:
    """Whether P's projection falls on the segment AB (with some slack)."""
    ab = (b[0] - a[0], b[1] - a[1])
    n = ab[0] ** 2 + ab[1] ** 2
    if n < 1e-24:
        return dist(p, a) <= eps
    t = ((p[0] - a[0]) * ab[0] + (p[1] - a[1]) * ab[1]) / n
    return -1e-9 <= t <= 1 + 1e-9


def _forward(a, b, c) -> bool:
    return (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) > 0


def recognise(sp: SubPath, eps: float):
    """A Rect or an Ellipse if SP is one, else None."""
    if not sp.segments:
        return None
    closed = sp.closed or dist(sp.start, sp.end) <= eps * 0.01
    if not closed:
        return None
    if all(isinstance(s, Line) for s in sp.segments):
        return _rect(sp, eps)
    if all(isinstance(s, (Cubic, Arc)) for s in sp.segments):
        return _ellipse(sp, eps)
    return _rounded_rect(sp, eps)


def _rect(sp: SubPath, eps: float):
    pts = sp.points()
    if dist(pts[0], pts[-1]) <= eps * 0.01:
        pts = pts[:-1]
    if len(pts) != 4:
        return None
    kinds = []
    for i in range(4):
        a, b = pts[i], pts[(i + 1) % 4]
        horizontal = abs(a[1] - b[1]) <= eps
        vertical = abs(a[0] - b[0]) <= eps
        if horizontal == vertical:
            return None
        kinds.append(horizontal)
    # Los lados se alternan: horizontal, vertical...
    if any(kinds[i] == kinds[i + 1] for i in range(3)):
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return Rect((min(xs), min(ys)), (max(xs), max(ys)))


def _ellipse(sp: SubPath, eps: float):
    segs = sp.segments
    if all(isinstance(s, Arc) for s in segs):
        first = segs[0]
        same = all(dist(s.center, first.center) <= eps and
                   all(abs(x - y) <= eps for x, y in zip(s.n, first.n)) for s in segs)
        total = sum(s.dt for s in segs)
        if same and abs(abs(total) - 2 * math.pi) < 1e-6 and all(s.dt * total > 0 for s in segs):
            rx, ry, psi, _, _ = canonical_ellipse(first.n)
            return _norm_ellipse(first.center, rx, ry, psi, eps)
        return None
    if len(segs) < 2:
        return None
    # La caja exacta da el centro y los radios; las muestras, la comprobación
    x0, y0, x1, y1 = subpaths_bbox([sp])
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    rx, ry = (x1 - x0) / 2, (y1 - y0) / 2
    pts = sample(sp, 12)
    if rx <= eps or ry <= eps:
        return None
    # Cada punto, sobre la elipse
    for x, y in pts:
        r = math.hypot((x - cx) / rx, (y - cy) / ry)
        if abs(r - 1) * min(rx, ry) > eps * 2:
            return None
    # Y una sola vuelta
    turn = 0.0
    prev = math.atan2(pts[0][1] - cy, pts[0][0] - cx)
    for x, y in pts[1:]:
        a = math.atan2(y - cy, x - cx)
        d = a - prev
        d = (d + math.pi) % (2 * math.pi) - math.pi
        turn += d
        prev = a
    if abs(abs(turn) - 2 * math.pi) > 0.05:
        return None
    return Ellipse((cx, cy), rx, ry, 0.0)


def _norm_ellipse(center, rx, ry, psi, eps):
    """An Ellipse with its rotation in (-90, 90], and none when it is a circle or turned by 90 degrees."""
    if abs(rx - ry) <= eps:
        return Ellipse(center, rx, ry, 0.0)
    psi = (psi + 90) % 180 - 90
    if abs(abs(psi) - 90) < 1e-6:
        return Ellipse(center, ry, rx, 0.0)
    if abs(psi) < 1e-6:
        psi = 0.0
    return Ellipse(center, rx, ry, psi)


def _rounded_rect(sp: SubPath, eps: float):
    segs = sp.segments
    curves = [i for i, s in enumerate(segs) if not isinstance(s, Line)]
    if len(curves) != 4:
        return None
    x0, y0, x1, y1 = subpaths_bbox([sp])
    radius = None
    starts = [sp.start] + [s.end for s in segs[:-1]]
    for i in curves:
        a, b = starts[i], segs[i].end
        r1, r2 = abs(a[0] - b[0]), abs(a[1] - b[1])
        if abs(r1 - r2) > eps:
            return None
        radius = r1 if radius is None else radius
        if abs(r1 - radius) > eps or radius <= eps:
            return None
        # El centro del cuarto de círculo, hacia dentro de la caja
        cx = x0 + radius if min(a[0], b[0]) <= x0 + eps else x1 - radius
        cy = y0 + radius if min(a[1], b[1]) <= y0 + eps else y1 - radius
        for p in sample(SubPath(a, [segs[i]]), 8):
            if abs(dist(p, (cx, cy)) - radius) > eps * 2:
                return None
    for i, s in enumerate(segs):
        if isinstance(s, Line):
            a, b = starts[i], s.end
            on_x = abs(a[0] - b[0]) <= eps and (abs(a[0] - x0) <= eps or abs(a[0] - x1) <= eps)
            on_y = abs(a[1] - b[1]) <= eps and (abs(a[1] - y0) <= eps or abs(a[1] - y1) <= eps)
            if not (on_x or on_y):
                return None
    return Rect((x0, y0), (x1, y1), radius)


def arc_angles(arc: Arc, eps_deg: float = 1e-6):
    """(start, end, x radius, y radius) in degrees for TikZ's arc, or None if its axes are turned."""
    rx, ry, psi, ts, sign = canonical_ellipse(arc.n)
    u0 = math.degrees(sign * (arc.t0 - ts))
    du = math.degrees(sign * arc.dt)
    if abs(rx - ry) <= 1e-9 + 1e-6 * rx:
        start = u0 + psi
        return _tidy(start), _tidy(start) + du, rx, rx
    p = psi % 360
    for target, swap, offset in ((0, False, 0), (360, False, 0), (180, False, 180), (90, True, 90),
                                 (270, True, -90)):
        if abs(p - target) < eps_deg * 1000:
            if swap:
                rx, ry = ry, rx
            start = u0 + offset
            return _tidy(start), _tidy(start) + du, rx, ry
    return None


def _tidy(angle: float) -> float:
    """The angle in (-180, 180]."""
    a = (angle + 180) % 360 - 180
    return 180.0 if a == -180 else a
