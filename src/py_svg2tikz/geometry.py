"""Geometría básica: matrices afines, puntos y los segmentos de un trazado ya llevados al espacio de salida.

Un trazado (Path) es una lista de subtrazados; cada subtrazado empieza en un punto y sigue con segmentos rectos,
curvas cúbicas de Bézier o arcos elípticos. Los arcos se guardan con su centro y una matriz 2x2 (N) tal que el
punto de parámetro t es centro + N·(cos t, sin t): así una transformación afín cualquiera los conserva exactos.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

Point = tuple[float, float]


# --------------------------------------------------------------------- matrices


@dataclass(frozen=True)
class Matrix:
    """Affine matrix in SVG order: x' = a x + c y + e, y' = b x + d y + f."""

    a: float = 1.0
    b: float = 0.0
    c: float = 0.0
    d: float = 1.0
    e: float = 0.0
    f: float = 0.0

    def __matmul__(self, o: Matrix) -> Matrix:
        # self @ o: primero o, luego self
        return Matrix(
            self.a * o.a + self.c * o.b,
            self.b * o.a + self.d * o.b,
            self.a * o.c + self.c * o.d,
            self.b * o.c + self.d * o.d,
            self.a * o.e + self.c * o.f + self.e,
            self.b * o.e + self.d * o.f + self.f,
        )

    def apply(self, p: Point) -> Point:
        x, y = p
        return (self.a * x + self.c * y + self.e, self.b * x + self.d * y + self.f)

    def apply_vector(self, v: Point) -> Point:
        # Sin traslación: para direcciones
        x, y = v
        return (self.a * x + self.c * y, self.b * x + self.d * y)

    @property
    def det(self) -> float:
        return self.a * self.d - self.b * self.c

    def inverse(self) -> Matrix:
        det = self.det
        if abs(det) < 1e-300:
            raise ZeroDivisionError("singular matrix")
        a, b, c, d = self.d / det, -self.b / det, -self.c / det, self.a / det
        return Matrix(a, b, c, d, -(a * self.e + c * self.f), -(b * self.e + d * self.f))

    def linear(self) -> Matrix:
        """The same matrix without its translation."""
        return Matrix(self.a, self.b, self.c, self.d, 0.0, 0.0)

    @property
    def scale(self) -> float:
        """Mean scale factor (square root of |det|), used for line widths and font sizes."""
        return math.sqrt(abs(self.det))

    def is_translation(self, eps: float = 1e-9) -> bool:
        return (abs(self.a - 1) < eps and abs(self.d - 1) < eps
                and abs(self.b) < eps and abs(self.c) < eps)

    def same_linear(self, o: Matrix, eps: float = 1e-9) -> bool:
        return all(abs(x - y) < eps for x, y in
                   ((self.a, o.a), (self.b, o.b), (self.c, o.c), (self.d, o.d)))

    def is_similarity(self, eps: float = 1e-6) -> bool:
        """Rotation, uniform scale and maybe a mirror: angles are kept."""
        n1 = math.hypot(self.a, self.b)
        n2 = math.hypot(self.c, self.d)
        dot = self.a * self.c + self.b * self.d
        return abs(n1 - n2) <= eps * max(n1, n2, 1e-12) and abs(dot) <= eps * max(n1 * n2, 1e-12)

    def rotation_deg(self) -> float:
        """Angle that the x axis takes (in degrees, counter-clockwise)."""
        return math.degrees(math.atan2(self.b, self.a))


IDENTITY = Matrix()


def translate(tx: float, ty: float = 0.0) -> Matrix:
    return Matrix(1, 0, 0, 1, tx, ty)


def scale(sx: float, sy: float | None = None) -> Matrix:
    return Matrix(sx, 0, 0, sx if sy is None else sy, 0, 0)


def rotate(deg: float, cx: float = 0.0, cy: float = 0.0) -> Matrix:
    r = math.radians(deg)
    m = Matrix(math.cos(r), math.sin(r), -math.sin(r), math.cos(r), 0, 0)
    if cx or cy:
        # Rotación alrededor de (cx, cy)
        return translate(cx, cy) @ m @ translate(-cx, -cy)
    return m


def skew_x(deg: float) -> Matrix:
    return Matrix(1, 0, math.tan(math.radians(deg)), 1, 0, 0)


def skew_y(deg: float) -> Matrix:
    return Matrix(1, math.tan(math.radians(deg)), 0, 1, 0, 0)


# --------------------------------------------------------------------- segmentos


@dataclass
class Line:
    end: Point


@dataclass
class Cubic:
    c1: Point
    c2: Point
    end: Point


@dataclass
class Arc:
    """Elliptical arc: point(t) = center + N·(cos t, sin t), t from t0 to t0 + dt (radians)."""

    center: Point
    n: tuple[float, float, float, float]  # (n11, n21, n12, n22): columnas n1=(n11,n21), n2=(n12,n22)
    t0: float
    dt: float
    end: Point

    def point(self, t: float) -> Point:
        n11, n21, n12, n22 = self.n
        ct, st = math.cos(t), math.sin(t)
        return (self.center[0] + n11 * ct + n12 * st, self.center[1] + n21 * ct + n22 * st)

    def transformed(self, m: Matrix) -> Arc:
        n11, n21, n12, n22 = self.n
        a, b, c, d = m.a, m.b, m.c, m.d
        n = (a * n11 + c * n21, b * n11 + d * n21, a * n12 + c * n22, b * n12 + d * n22)
        return Arc(m.apply(self.center), n, self.t0, self.dt, m.apply(self.end))

    def to_cubics(self) -> list[Cubic]:
        """The arc as cubic Béziers, one per quarter turn at most."""
        pieces = max(1, math.ceil(abs(self.dt) / (math.pi / 2) - 1e-9))
        step = self.dt / pieces
        k = 4.0 / 3.0 * math.tan(step / 4.0)
        n11, n21, n12, n22 = self.n
        out = []
        t = self.t0
        for i in range(pieces):
            t1 = t + step
            # Puntos y tangentes en el círculo unidad, llevados por N
            p0 = (math.cos(t), math.sin(t))
            p1 = (math.cos(t1), math.sin(t1))
            u0 = (p0[0] - k * p0[1], p0[1] + k * p0[0])
            u1 = (p1[0] + k * p1[1], p1[1] - k * p1[0])

            def m(q: Point) -> Point:
                return (self.center[0] + n11 * q[0] + n12 * q[1], self.center[1] + n21 * q[0] + n22 * q[1])

            end = self.end if i == pieces - 1 else m(p1)
            out.append(Cubic(m(u0), m(u1), end))
            t = t1
        return out


def canonical_ellipse(n: tuple[float, float, float, float]) -> tuple[float, float, float, float, int]:
    """Writes N·(cos t, sin t) as R(psi)·diag(rx, ry)·(cos u, sin u), with u = sign·(t - t*).

    Returns (rx, ry, psi in degrees, t* in radians, sign). rx >= ry >= 0.
    """
    n11, n21, n12, n22 = n
    p = n11 * n11 + n21 * n21
    q = n12 * n12 + n22 * n22
    dot = n11 * n12 + n21 * n22
    # Ángulo t* donde |N·(cos t, sin t)| es máximo: el semieje mayor
    ts = 0.5 * math.atan2(2 * dot, p - q)
    ax = (n11 * math.cos(ts) + n12 * math.sin(ts), n21 * math.cos(ts) + n22 * math.sin(ts))
    bx = (-n11 * math.sin(ts) + n12 * math.cos(ts), -n21 * math.sin(ts) + n22 * math.cos(ts))
    rx = math.hypot(*ax)
    ry = math.hypot(*bx)
    if ry > rx:  # (no debería pasar, pero por si acaso)
        ts += math.pi / 2
        ax, bx = bx, (-ax[0], -ax[1])
        rx, ry = ry, rx
    psi = math.degrees(math.atan2(ax[1], ax[0]))
    sign = 1 if ax[0] * bx[1] - ax[1] * bx[0] >= 0 else -1
    return rx, ry, psi, ts, sign


@dataclass
class SubPath:
    start: Point
    segments: list = field(default_factory=list)
    closed: bool = False

    def points(self) -> list[Point]:
        """Start and end points of every segment."""
        return [self.start] + [s.end for s in self.segments]

    @property
    def end(self) -> Point:
        return self.segments[-1].end if self.segments else self.start


def transform_subpaths(subpaths: list[SubPath], m: Matrix) -> list[SubPath]:
    out = []
    for sp in subpaths:
        segs = []
        for s in sp.segments:
            if isinstance(s, Line):
                segs.append(Line(m.apply(s.end)))
            elif isinstance(s, Cubic):
                segs.append(Cubic(m.apply(s.c1), m.apply(s.c2), m.apply(s.end)))
            else:
                segs.append(s.transformed(m))
        out.append(SubPath(m.apply(sp.start), segs, sp.closed))
    return out


# --------------------------------------------------------------------- medidas


def dist(p: Point, q: Point) -> float:
    return math.hypot(p[0] - q[0], p[1] - q[1])


def cubic_point(p0: Point, c1: Point, c2: Point, p3: Point, t: float) -> Point:
    u = 1 - t
    return (u ** 3 * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t ** 3 * p3[0],
            u ** 3 * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t ** 3 * p3[1])


def sample(sp: SubPath, per_segment: int = 8) -> list[Point]:
    """Points along a subpath (ends included), to measure or recognise it."""
    pts = [sp.start]
    cur = sp.start
    for s in sp.segments:
        if isinstance(s, Line):
            pts.append(s.end)
        elif isinstance(s, Cubic):
            pts.extend(cubic_point(cur, s.c1, s.c2, s.end, i / per_segment) for i in range(1, per_segment + 1))
        else:
            n = max(per_segment, int(abs(s.dt) / (math.pi / 16)) + 1)
            pts.extend(s.point(s.t0 + s.dt * i / n) for i in range(1, n))
            pts.append(s.end)
        cur = s.end
    return pts


def bbox(points) -> tuple[float, float, float, float] | None:
    """(xmin, ymin, xmax, ymax) of the points, or None if there are none."""
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def union_bbox(boxes):
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def subpaths_bbox(subpaths: list[SubPath]):
    """The exact bounding box of the subpaths (curves by their extremes, not by samples)."""
    xmin = ymin = math.inf
    xmax = ymax = -math.inf
    for sp in subpaths:
        cur = sp.start
        xs, ys = [cur[0]], [cur[1]]
        for s in sp.segments:
            if isinstance(s, Line):
                xs.append(s.end[0])
                ys.append(s.end[1])
            elif isinstance(s, Cubic):
                for t in _cubic_extremes(cur, s) or ():
                    p = cubic_point(cur, s.c1, s.c2, s.end, t)
                    xs.append(p[0])
                    ys.append(p[1])
                xs.append(s.end[0])
                ys.append(s.end[1])
            else:
                for p in _arc_extremes(s):
                    xs.append(p[0])
                    ys.append(p[1])
                xs.append(s.end[0])
                ys.append(s.end[1])
            cur = s.end
        xmin, xmax = min(xmin, min(xs)), max(xmax, max(xs))
        ymin, ymax = min(ymin, min(ys)), max(ymax, max(ys))
    if xmin == math.inf:
        return None
    return xmin, ymin, xmax, ymax


def _cubic_extremes(p0: Point, s: Cubic) -> list[float]:
    """The parameters in (0, 1) where the cubic turns back in x or in y."""
    out = []
    for i in (0, 1):
        a0, a1, a2, a3 = p0[i], s.c1[i], s.c2[i], s.end[i]
        # (Si los controles están entre los extremos, la curva no se sale: nada que buscar)
        if min(a0, a3) <= min(a1, a2) and max(a1, a2) <= max(a0, a3):
            continue
        # La derivada, dividida por 3: a t² + b t + c
        a = -a0 + 3 * a1 - 3 * a2 + a3
        b = 2 * (a0 - 2 * a1 + a2)
        c = a1 - a0
        if abs(a) < 1e-15:
            if abs(b) > 1e-15:
                out.append(-c / b)
            continue
        disc = b * b - 4 * a * c
        if disc < 0:
            continue
        r = math.sqrt(disc)
        out += [(-b + r) / (2 * a), (-b - r) / (2 * a)]
    return [t for t in out if 0 < t < 1]


def _arc_extremes(s: Arc) -> list[Point]:
    """The points of the arc where it turns back in x or in y."""
    n11, n21, n12, n22 = s.n
    lo, hi = sorted((s.t0, s.t0 + s.dt))
    out = []
    for base in (math.atan2(n12, n11), math.atan2(n22, n21)):
        # Cada eje tiene dos extremos, a media vuelta; se buscan dentro del tramo del arco
        k = math.ceil((lo - base) / math.pi)
        t = base + k * math.pi
        while t <= hi:
            out.append(s.point(t))
            t += math.pi
    return out


def point_line_distance(p: Point, a: Point, b: Point) -> float:
    """Distance from P to the straight line through A and B."""
    length = dist(a, b)
    if length < 1e-15:
        return dist(p, a)
    return abs((b[0] - a[0]) * (a[1] - p[1]) - (a[0] - p[0]) * (b[1] - a[1])) / length


def arc_from_endpoints(p0: Point, rx: float, ry: float, phi_deg: float, large: bool, sweep: bool,
                       p1: Point) -> Arc | Line | None:
    """An SVG arc (endpoint form) as an Arc in the same space (SVG 1.1, F.6.5 and F.6.6).

    Returns a Line when a radius is zero, and None when both ends coincide (the arc is left out).
    """
    if dist(p0, p1) < 1e-12:
        return None
    rx, ry = abs(rx), abs(ry)
    if rx < 1e-12 or ry < 1e-12:
        return Line(p1)
    phi = math.radians(phi_deg % 360)
    cp, sp = math.cos(phi), math.sin(phi)
    dx2, dy2 = (p0[0] - p1[0]) / 2, (p0[1] - p1[1]) / 2
    x1p = cp * dx2 + sp * dy2
    y1p = -sp * dx2 + cp * dy2
    # Si los radios no alcanzan, se agrandan (F.6.6)
    lam = (x1p / rx) ** 2 + (y1p / ry) ** 2
    if lam > 1:
        s = math.sqrt(lam)
        rx, ry = rx * s, ry * s
    num = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    coef = math.sqrt(max(0.0, num / den)) if den else 0.0
    if large == sweep:
        coef = -coef
    cxp = coef * rx * y1p / ry
    cyp = -coef * ry * x1p / rx
    cx = cp * cxp - sp * cyp + (p0[0] + p1[0]) / 2
    cy = sp * cxp + cp * cyp + (p0[1] + p1[1]) / 2

    def angle(ux, uy, vx, vy):
        return math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)

    t0 = angle(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dt = angle((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    # El sentido lo dice la bandera de barrido
    if not sweep and dt > 0:
        dt -= 2 * math.pi
    elif sweep and dt < 0:
        dt += 2 * math.pi
    n = (rx * cp, rx * sp, -ry * sp, ry * cp)
    return Arc((cx, cy), n, t0, dt, p1)
