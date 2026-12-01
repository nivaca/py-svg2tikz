"""Las deformaciones que no son afines: perspectiva, onda y abombado del dibujo entero.

Una transformación afín lleva rectas a rectas y cúbicas a cúbicas; estas no. Así que cada segmento se corta en
trozos cortos (un cuadragésimo de la diagonal del lienzo, como mucho), y de cada trozo se llevan los extremos por
la deformación y los puntos de control por su derivada en esos extremos: f(p0) + J(p0)·(c1 − p0). La cúbica que
sale tiene la posición y la tangente exactas en los extremos, y se aparta muy poco en medio. Con la perspectiva
(una homografía, que lleva rectas a rectas) las rectas siguen siendo rectas.

Todo va en el espacio de salida, respecto del lienzo: (−1, −1) es su esquina de abajo a la izquierda y (1, 1) la
de arriba a la derecha.
"""

from __future__ import annotations

import math

from .geometry import Arc, Cubic, Line, SubPath, bbox, dist
from .model import Gradient, ImageItem, Item, PathItem, Pattern, PicUse, Scope, TextItem

PIECES = 40  # trozos por diagonal del lienzo


def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    """A·x = b, by Gaussian elimination with pivoting (8 unknowns at most)."""
    n = len(b)
    m = [row[:] + [v] for row, v in zip(a, b)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        m[col], m[piv] = m[piv], m[col]
        for r in range(n):
            if r != col and m[col][col]:
                f = m[r][col] / m[col][col]
                for c in range(col, n + 1):
                    m[r][c] -= f * m[col][c]
    return [m[i][n] / m[i][i] for i in range(n)]


def homography(src, dst) -> list[float]:
    """The 3×3 projective map (h11..h32, h33 = 1) that takes the four points SRC to DST."""
    a, b = [], []
    for (x, y), (u, v) in zip(src, dst):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        b.append(u)
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b.append(v)
    return _solve(a, b) + [1.0]


class Distortion:
    """A map of the plane (in output space), set by the options, around the canvas BOX."""

    def __init__(self, box, perspective: float = 0.0, wave: tuple = (0.0, 1.0), bulge: float = 0.0):
        x0, y0, x1, y1 = box
        self.cx, self.cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.hw, self.hh = max((x1 - x0) / 2, 1e-9), max((y1 - y0) / 2, 1e-9)
        self.diagonal = math.hypot(x1 - x0, y1 - y0)
        self.h = None
        if perspective:
            # El borde de arriba se estrecha (o, con un valor negativo, el de abajo)
            k = 1 - abs(perspective)
            top, bottom = (k, 1.0) if perspective > 0 else (1.0, k)
            self.h = homography([(-1, -1), (1, -1), (1, 1), (-1, 1)],
                                [(-bottom, -1), (bottom, -1), (top, 1), (-top, 1)])
        self.wave = wave if wave and wave[0] else None
        self.bulge = bulge
        # Las rectas quedan rectas solo con la perspectiva
        self.straight = not self.wave and not self.bulge

    def unit(self, p):
        return (p[0] - self.cx) / self.hw, (p[1] - self.cy) / self.hh

    def __call__(self, p):
        u, v = self.unit(p)
        if self.bulge:
            r = math.hypot(u, v)
            if r < 1:
                # Dentro del óvalo inscrito: r' = r·(1 + F·(1 − r)²), que agranda el centro 1 + F veces, crece
                # siempre (no dobla el dibujo) y empalma con el borde, que queda, con la misma derivada
                k = 1 + self.bulge * (1 - r) ** 2
                u, v = u * k, v * k
        if self.h is not None:
            h = self.h
            w = h[6] * u + h[7] * v + h[8]
            u, v = (h[0] * u + h[1] * v + h[2]) / w, (h[3] * u + h[4] * v + h[5]) / w
        if self.wave:
            amp, length = self.wave
            v += 2 * amp * math.sin(math.pi * (u + 1) / max(length, 1e-6))
        return self.cx + u * self.hw, self.cy + v * self.hh

    def jacobian(self, p):
        """The derivative at P, by central differences."""
        e = self.diagonal * 1e-5
        ax, ay = self((p[0] + e, p[1]))
        bx, by = self((p[0] - e, p[1]))
        cx, cy = self((p[0], p[1] + e))
        dx, dy = self((p[0], p[1] - e))
        return ((ax - bx) / (2 * e), (cx - dx) / (2 * e), (ay - by) / (2 * e), (cy - dy) / (2 * e))

    def vector(self, p, d):
        j = self.jacobian(p)
        return (j[0] * d[0] + j[1] * d[1], j[2] * d[0] + j[3] * d[1])

    # ------------------------------------------------------------- geometría

    def subpath(self, sp: SubPath) -> SubPath:
        step = self.diagonal / PIECES
        out = []
        cur = sp.start
        for s in sp.segments:
            if isinstance(s, Arc):
                pieces = s.to_cubics()
            elif isinstance(s, Line) and self.straight:
                out.append(Line(self(s.end)))
                cur = s.end
                continue
            elif isinstance(s, Line):
                a, b = cur, s.end
                pieces = [Cubic((a[0] + (b[0] - a[0]) / 3, a[1] + (b[1] - a[1]) / 3),
                                (a[0] + 2 * (b[0] - a[0]) / 3, a[1] + 2 * (b[1] - a[1]) / 3), b)]
            else:
                pieces = [s]
            for c in pieces:
                length = dist(cur, c.c1) + dist(c.c1, c.c2) + dist(c.c2, c.end)
                n = max(1, math.ceil(length / step))
                for q in split(cur, c, n):
                    out.append(self.cubic(cur, q))
                    cur = q.end
            cur = s.end
        return SubPath(self(sp.start), out, sp.closed)

    def cubic(self, p0, c: Cubic) -> Cubic:
        a, b = self(p0), self(c.end)
        d1 = self.vector(p0, (c.c1[0] - p0[0], c.c1[1] - p0[1]))
        d2 = self.vector(c.end, (c.c2[0] - c.end[0], c.c2[1] - c.end[1]))
        return Cubic((a[0] + d1[0], a[1] + d1[1]), (b[0] + d2[0], b[1] + d2[1]), b)

    def subpaths(self, sps):
        return [self.subpath(sp) for sp in sps]

    def angle(self, p, degrees: float) -> float:
        """Where a direction at P (an angle) points after the map."""
        r = math.radians(degrees)
        d = self.vector(p, (math.cos(r), math.sin(r)))
        return math.degrees(math.atan2(d[1], d[0]))

    # ------------------------------------------------------------- lo dibujado

    def items(self, items: list[Item], warn) -> list[Item]:
        for it in items:
            self.item(it, warn)
        return items

    def item(self, it: Item, warn):
        if isinstance(it, PathItem):
            it.subpaths = self.subpaths(it.subpaths)
            for attr in ("fill", "stroke"):
                paint = getattr(it.style, attr)
                if isinstance(paint, Gradient):
                    paint.p1, paint.p2 = self(paint.p1), self(paint.p2)
                    if paint.p3:
                        paint.p3 = self(paint.p3)
                    if paint.focus:
                        paint.focus = self(paint.focus)
                elif isinstance(paint, Pattern):
                    a, b, c, d, e, f = paint.cm
                    e, f = self((e, f))
                    setattr(it.style, attr, Pattern(paint.key + "|distorted", paint.items, paint.width,
                                                     paint.height, (a, b, c, d, e, f)))
        elif isinstance(it, Scope):
            self.items(it.children, warn)
            if it.clip:
                it.clip = self.subpaths(it.clip)
            if it.mask:
                self.items(it.mask.items, warn)
                x0, y0, x1, y1 = it.mask.region
                it.mask.region = bbox([self(p) for p in ((x0, y0), (x1, y0), (x0, y1), (x1, y1))])
        elif isinstance(it, TextItem):
            if it.path:
                it.path = self.subpaths(it.path)
            else:
                it.rotation = self.angle(it.pos, it.rotation)
            it.pos = self(it.pos)
        elif isinstance(it, ImageItem):
            warn("images are moved by the distortion, not distorted")
            it.pos = self(it.pos)
        elif isinstance(it, PicUse):
            it.pos = self(it.pos)


def split(p0, c: Cubic, n: int) -> list[Cubic]:
    """The cubic from P0 cut into N equal parts of its parameter (de Casteljau)."""
    out = []
    cur = (p0, c.c1, c.c2, c.end)
    for k in range(n, 0, -1):
        t = 1 / k
        a, b, cc, d = cur
        ab = _lerp(a, b, t)
        bc = _lerp(b, cc, t)
        cd = _lerp(cc, d, t)
        abc = _lerp(ab, bc, t)
        bcd = _lerp(bc, cd, t)
        m = _lerp(abc, bcd, t)
        out.append(Cubic(ab, abc, m))
        cur = (m, bcd, cd, d)
    return out


def _lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
