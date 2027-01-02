"""Simplificación de trazados (--simplify): menos puntos, menos curvas y menos órdenes, sin que nada se mueva más
que una tolerancia.

Cada nivel tiene una tolerancia, una fracción de la diagonal del dibujo (--simplify-tolerance la da en una longitud
o en un porcentaje), y unas herramientas:

- las cúbicas casi rectas pasan a rectas, y las rectas casi horizontales o verticales se enderezan (así un
  rectángulo calcado un poco torcido vuelve a ser un rectangle);
- cada tramo liso (entre esquinas y arcos) se ajusta con curvas de Bézier: las poligonales densas (calcos, datos,
  trazos a mano) y las cadenas de cúbicas pasan a unas pocas curvas, por el método de Schneider (mínimos cuadrados,
  reparametrización de Newton y división en el punto peor); las esquinas, halladas con vecinos a cierta distancia
  para que el ruido no las invente, quedan esquinas;
- las poligonales que no se ajustan bien con curvas se reducen con Ramer-Douglas-Peucker;
- de cada tramo se queda la forma más barata (contando las coordenadas que escribe) de las que caben en la
  tolerancia: la original, la poligonal reducida o las curvas ajustadas;
- las motas (subtrazados más pequeños que --despeckle) desaparecen.

En tikz.py se juntan además las órdenes seguidas de opciones iguales en una sola y se quitan las repetidas
(sin transparencias ni puntas de flecha, y los rellenos solo si no se tocan). El reconocimiento de figuras usa la
misma tolerancia.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .geometry import Arc, Cubic, Line, Point, SubPath, bbox, cubic_point, dist, point_line_distance, sample


@dataclass(frozen=True)
class Level:
    tolerance: float  # fracción de la diagonal del dibujo
    decimals: int | None  # decimales máximos
    fit: bool  # ajustar curvas a los tramos lisos
    snap: bool  # enderezar las rectas casi horizontales o verticales
    merge: bool  # juntar órdenes seguidas iguales (y quitar las repetidas)
    speck: float  # tamaño de las motas que se quitan (fracción de la diagonal; 0: ninguna)


LEVELS = {
    "none": Level(0.0, None, False, False, False, 0.0),
    "low": Level(0.0005, None, False, False, True, 0.0),
    "medium": Level(0.002, None, True, True, True, 0.0),
    "high": Level(0.006, 2, True, True, True, 0.003),
    "extreme": Level(0.015, 2, True, True, True, 0.0075),
}


@dataclass
class Params:
    """What the simplification does, with its lengths already in output units."""

    tol: float = 0.0
    fit: bool = False
    snap: bool = False
    merge: bool = False
    speck: float = 0.0
    corner: float = 35.0  # grados: un giro mayor es una esquina
    smooth_bias: float = 3.0  # en un tramo liso, las curvas se prefieren mientras no cuesten más que esto veces
    reach: float = 0.0  # (lo pone simplify: a qué distancia se miran los vecinos de un punto)


def tolerance(level: str, diagonal: float) -> float:
    return LEVELS[level].tolerance * diagonal


def simplify(sp: SubPath, p: Params) -> SubPath:
    """SP with fewer segments, none of its points moved more than about P.tol."""
    tol = p.tol
    if tol <= 0 or not sp.segments:
        return sp
    segs = _straighten(sp, tol)
    start = sp.start
    # Los vecinos de un punto se miran a la escala de los puntos del trazado: tres veces su separación típica
    lengths = sorted(dist(a, b) for a, b in zip([start] + [x.end for x in segs], [x.end for x in segs]))
    typical = lengths[len(lengths) // 2] if lengths else tol
    p = Params(**{**p.__dict__, "reach": max(3 * typical, tol / 2)})
    out: list = []
    # Por tramos: lo que hay entre arcos y esquinas; dos tramos lisos que se encuentran en una esquina suave se
    # prueban juntos, por si una curva los cubre a los dos (la esquina era del dibujo ya limpiado, no del original)
    pending: tuple | None = None  # (comienzo, segmentos, resultado) del último tramo liso
    for kind, run_start, items in _runs(start, segs, p):
        if kind == "arc":
            if pending:
                out.extend(pending[2])
                pending = None
            out.extend(items)
            continue
        best = _best(run_start, items, p)
        if pending and p.fit and _join_turn(pending, items, p) < 2 * p.corner:
            joined = pending[1] + items
            together = _best(pending[0], joined, p)
            if _curves(together) and _cost(together) <= _cost(pending[2]) + _cost(best):
                pending = (pending[0], joined, together)
                continue
        if pending:
            out.extend(pending[2])
        pending = (run_start, items, best)
    if pending:
        out.extend(pending[2])
    # Lo de antes, sobre el trazado entero, por si sale más corto y no pierde curvas
    plain = _merge_cubics(start, _lines_rdp(start, segs, tol), tol)
    if _cost(plain) < _cost(out) and _curves(plain) >= _curves(out):
        out = plain
    out = _prune(start, out, sp.closed, tol / 2)
    start, out = _refine_corners(start, out, sp.closed, _dense(sp.start, segs), tol, p.corner)
    if p.snap:
        out = _snap(start, out, tol)
    return SubPath(start, out, sp.closed)


def _refine_corners(start: Point, segs: list, closed: bool, original: list[Point], tol: float, corner: float):
    """A polygon rebuilt from its true corners: the original points between two corners make one side, the
    line that best fits them is that side, and each corner goes where two such lines cross (a noisy sample is
    not where the corner is, and the vertices left along a straight side go). A side that isn't straight within
    TOL keeps its vertices. In a closed path the start is a corner like the others."""
    verts = [start] + [s.end for s in segs]
    if closed and dist(verts[-1], verts[0]) < 1e-12:
        verts = verts[:-1]
    m = len(verts)
    if m < 3 or not all(isinstance(s, Line) for s in segs):
        return start, segs
    # El punto original de cada vértice (en orden, buscando hacia adelante)
    idx = [0]
    j = 0
    for v in verts[1:]:
        best, best_k = math.inf, j
        for k in range(j, len(original)):
            d = dist(original[k], v)
            if d < best:
                best, best_k = d, k
            elif d > best + 4 * tol and k > best_k:
                break
        idx.append(best_k)
        j = best_k

    def turn(i):
        a, b, c = verts[i - 1], verts[i], verts[(i + 1) % m]
        u = math.atan2(b[1] - a[1], b[0] - a[0])
        w = math.atan2(c[1] - b[1], c[0] - b[0])
        return math.degrees(abs((w - u + math.pi) % (2 * math.pi) - math.pi))

    ends = range(m) if closed else range(1, m - 1)
    corners = [i for i in ends if turn(i) > corner]
    if not closed:
        corners = [0] + corners + [m - 1]
    if len(corners) < (3 if closed else 2):
        return start, segs

    def points_between(a, b):
        # Los puntos originales del vértice A al B (dando la vuelta, en un trazado cerrado)
        if b > a:
            return original[idx[a]:idx[b] + 1]
        return original[idx[a]:] + original[:idx[b] + 1]

    pairs = list(zip(corners, corners[1:] + ([corners[0]] if closed else [])))
    sides = []
    for a, b in pairs:
        pts = points_between(a, b)
        fit_line = _line_fit(pts) if len(pts) >= 3 else None
        if fit_line is not None and max(_line_distance(q, fit_line) for q in pts) > tol:
            fit_line = None
        sides.append(fit_line)
    new: list[Point] = []
    for n_side, (a, b) in enumerate(pairs):
        before = sides[n_side - 1] if (closed or n_side > 0) else None
        here = sides[n_side]
        x = _intersect(before, here) if before is not None and here is not None else None
        new.append(x if x is not None and dist(x, verts[a]) <= tol else verts[a])
        if here is None:
            # Un lado que no es recto conserva sus vértices
            k = (a + 1) % m
            while k != b:
                new.append(verts[k])
                k = (k + 1) % m
    if not closed:
        new.append(verts[-1])
    return new[0], [Line(v) for v in new[1:]]


def _line_distance(q: Point, line) -> float:
    (cx, cy), (dx, dy) = line
    return abs((q[0] - cx) * dy - (q[1] - cy) * dx)


def _line_fit(points: list[Point]):
    """The line that best fits POINTS (total least squares): its centre and unit direction."""
    cx = sum(q[0] for q in points) / len(points)
    cy = sum(q[1] for q in points) / len(points)
    sxx = sum((q[0] - cx) ** 2 for q in points)
    syy = sum((q[1] - cy) ** 2 for q in points)
    sxy = sum((q[0] - cx) * (q[1] - cy) for q in points)
    angle = 0.5 * math.atan2(2 * sxy, sxx - syy)
    return (cx, cy), (math.cos(angle), math.sin(angle))


def _intersect(l1, l2):
    (p, d), (q, e) = l1, l2
    den = d[0] * e[1] - d[1] * e[0]
    if abs(den) < 1e-12:
        return None
    t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / den
    return (p[0] + t * d[0], p[1] + t * d[1])


def _prune(start: Point, segs: list, closed: bool, tol: float) -> list:
    """Vertices between two lines removed where the line that replaces them stays within TOL of every point it
    takes the place of (the reduction can leave some, depending on where it first split); in a closed path, also
    the last vertex, whose next neighbour is the start. Each line remembers the points it has swallowed, so
    removals can't add up along a gentle curve."""
    out = list(segs)
    inner: list[list[Point]] = [[] for _ in out]  # los puntos que cada recta ya reemplaza

    def fits(a: Point, b: Point, points: list[Point]) -> bool:
        return all(_segment_distance(q, a, b) <= tol for q in points)

    changed = True
    while changed:
        changed = False
        i = 0
        while i < len(out):
            s = out[i]
            prev = out[i - 1].end if i > 0 else start
            if i + 1 < len(out):
                nxt = out[i + 1]
                if isinstance(s, Line) and isinstance(nxt, Line) and _ahead(prev, s.end, nxt.end):
                    covered = inner[i] + [s.end] + inner[i + 1]
                    if fits(prev, nxt.end, covered):
                        out[i + 1] = Line(nxt.end)
                        inner[i + 1] = covered
                        del out[i], inner[i]
                        changed = True
                        continue
            elif closed and isinstance(s, Line) and len(out) > 2 and _ahead(prev, s.end, start):
                # (el último vértice, sobre el lado que cierra el trazado: -- cycle lo dibuja)
                if fits(prev, start, inner[i] + [s.end]):
                    del out[i], inner[i]
                    changed = True
                    continue
            i += 1
    return out


def _segment_distance(q: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    t = 0.0 if n < 1e-24 else max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / n))
    return dist(q, (a[0] + t * dx, a[1] + t * dy))


def _ahead(a: Point, b: Point, c: Point) -> bool:
    """Whether B lies between A and C (going on, not turning back)."""
    return (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) > 0


def _join_turn(pending: tuple, items: list, p: Params) -> float:
    """How much the way turns where a run ends and the next starts."""
    first = _dense(pending[0], pending[1], p.tol)
    pts = first + _dense(first[-1], items, p.tol)[1:]
    return _turn(pts, len(first) - 1, p.reach)


def _curves(segs: list) -> int:
    return sum(1 for x in segs if isinstance(x, Cubic))


def _lines_rdp(start: Point, segs: list, tol: float) -> list:
    """Runs of lines reduced with Ramer-Douglas-Peucker over the whole path; curves and arcs stay as they are."""
    out: list = []
    run = [start]
    for x in segs:
        if isinstance(x, Line):
            run.append(x.end)
            continue
        out.extend(Line(q) for q in _rdp(run, tol)[1:])
        out.append(x)
        run = [x.end]
    out.extend(Line(q) for q in _rdp(run, tol)[1:])
    return out


def is_speck(sp: SubPath, size: float) -> bool:
    """Whether SP is smaller than SIZE (a speck the eye won't miss)."""
    box = bbox(sample(sp, 4))
    return box is not None and math.hypot(box[2] - box[0], box[3] - box[1]) < size


# --------------------------------------------------------------------- pasos


def _straighten(sp: SubPath, tol: float) -> list:
    out = []
    cur = sp.start
    for s in sp.segments:
        if isinstance(s, Cubic) and max(point_line_distance(q, cur, s.end) for q in (s.c1, s.c2)) * 0.75 <= tol:
            # (la curva se aparta de la cuerda a lo sumo 3/4 de lo que se apartan sus controles)
            s = Line(s.end)
        out.append(s)
        cur = s.end
    return out


SNAP = math.tan(math.radians(2))  # cuánto puede apartarse de un eje una recta que se endereza


def _snap(start: Point, segs: list, tol: float) -> list:
    """Lines nearly horizontal or vertical made exactly so, once the path is reduced. A vertex moves only if it
    stays within TOL of where it was (so small moves can't add up along a chain of segments)."""
    out = []
    cur = start
    for i, s in enumerate(segs):
        if isinstance(s, Line):
            end = s.end
            dx, dy = end[0] - cur[0], end[1] - cur[1]
            # (solo lo que se aparta del eje unos dos grados: un lado torcido, no un lado inclinado a propósito)
            if dy and abs(dy) <= SNAP * abs(dx):
                end = (end[0], cur[1])
            elif dx and abs(dx) <= SNAP * abs(dy):
                end = (cur[0], end[1])
            # (el vértice siguiente es el comienzo del segmento que sigue: si ese es una curva, no se mueve)
            nxt = segs[i + 1] if i + 1 < len(segs) else None
            if dist(end, s.end) <= tol and not isinstance(nxt, (Cubic, Arc)):
                s = Line(end)
        # Dos rectas seguidas en la misma dirección, ya enderezadas, son una
        if isinstance(s, Line) and out and isinstance(out[-1], Line):
            prev_start = out[-2].end if len(out) > 1 else start
            if point_line_distance(cur, prev_start, s.end) <= 1e-12 * (1 + dist(prev_start, s.end)) and \
                    (cur[0] - prev_start[0]) * (s.end[0] - cur[0]) + (cur[1] - prev_start[1]) * (s.end[1] - cur[1]) > 0:
                out[-1] = s
                cur = s.end
                continue
        out.append(s)
        cur = s.end
    return out


def _runs(start: Point, segs: list, p: Params):
    """Splits the segments into runs: arcs alone, and stretches of lines and cubics between corners."""
    # Todos los puntos del trazado, y dónde termina cada segmento entre ellos: para mirar a ambos lados de una
    # unión tan lejos como haga falta, pasando por los segmentos vecinos
    pts = [start]
    ends = []
    cur = start
    for s in segs:
        pts.extend(_dense(cur, [s], p.tol)[1:])
        ends.append(len(pts) - 1)
        cur = s.end
    run: list = []
    run_start = start
    cur = start
    for i, s in enumerate(segs):
        if isinstance(s, Arc):
            if run:
                yield "smooth", run_start, run
            yield "arc", cur, [s]
            run, run_start = [], s.end
            cur = s.end
            continue
        if run and not isinstance(segs[i - 1], Arc):
            j = ends[i - 1]
            # Una esquina gira lo mismo mirada de cerca y de un poco más lejos; el ruido gira solo de cerca, y una
            # curva lisa gira más cuanto más lejos se mira (más o menos el doble con el doble de distancia)
            near, far = _turn(pts, j, p.reach), _turn(pts, j, 2 * p.reach)
            if near > p.corner and far > p.corner and near >= 0.75 * far:
                yield "smooth", run_start, run
                run, run_start = [], cur
        run.append(s)
        cur = s.end
    if run:
        yield "smooth", run_start, run


def _turn(pts: list[Point], j: int, reach: float) -> float:
    """How much the way turns at point J, in degrees, measured to the points at least REACH away on each side."""
    here = pts[j]
    reach = max(reach, 1e-12)
    back = pts[0]
    for k in range(j - 1, -1, -1):
        if dist(pts[k], here) >= reach:
            back = pts[k]
            break
    ahead = pts[-1]
    for k in range(j + 1, len(pts)):
        if dist(pts[k], here) >= reach:
            ahead = pts[k]
            break
    if dist(back, here) < 1e-15 or dist(ahead, here) < 1e-15:
        return 0.0
    a = math.atan2(here[1] - back[1], here[0] - back[0])
    b = math.atan2(ahead[1] - here[1], ahead[0] - here[0])
    return math.degrees(abs((b - a + math.pi) % (2 * math.pi) - math.pi))


def _dense(start: Point, segs: list, tol: float = 0.0) -> list[Point]:
    """The points of the segments: eight samples of each cubic, and on lines longer than four tolerances some
    points between their ends too (so a curve fitted to them can't bow away from a long straight edge)."""
    pts = [start]
    cur = start
    for s in segs:
        if isinstance(s, Cubic):
            pts.extend(cubic_point(cur, s.c1, s.c2, s.end, k / 8) for k in range(1, 9))
        else:
            length = dist(cur, s.end)
            n = min(16, int(length / (4 * tol))) if tol > 0 else 0
            for k in range(1, n):
                pts.append((cur[0] + (s.end[0] - cur[0]) * k / n, cur[1] + (s.end[1] - cur[1]) * k / n))
            pts.append(s.end)
        cur = s.end
    return pts


def _cost(segs: list) -> int:
    """What the segments cost in the code: the points they write."""
    return sum(3 if isinstance(s, Cubic) else 1 for s in segs)


def _best(start: Point, segs: list, p: Params) -> list:
    """The cheapest way to write the run within the tolerance: as it is, reduced, or fitted with curves."""
    options = [segs]
    if all(isinstance(s, Line) for s in segs):
        options.append([Line(q) for q in _rdp([start] + [s.end for s in segs], p.tol)[1:]])
    else:
        # (una cadena de cúbicas: primero lo que ya se sabía, juntar las que siguen lisas)
        options.append(_merge_cubics(start, segs, p.tol))
    cheapest = min(options, key=_cost)
    if p.fit and len(segs) >= 2:
        pts = _dense(start, segs, p.tol)
        fitted = fit(pts, p.tol, reach=p.reach) if len(pts) >= 4 else None
        if fitted is not None:
            # (las curvas casi rectas del ajuste, rectas: un lado con ruido es un lado)
            fitted = _straighten(SubPath(start, fitted), p.tol)
        # Un tramo liso se queda liso: sus curvas se prefieren si salen más baratas, o si de verdad lo resumen
        # (a lo sumo la mitad de curvas que rectas) sin costar mucho más; las que siguen el ruido, no
        if fitted is not None:
            lines = sum(1 for x in cheapest if isinstance(x, Line)) or 1
            if _cost(fitted) <= _cost(cheapest) or (
                    lines >= 2 and len(fitted) <= lines // 2 and _cost(fitted) <= p.smooth_bias * _cost(cheapest)):
                return fitted
    return cheapest


# --------------------------------------------------------------------- Ramer-Douglas-Peucker


def _rdp(points: list, tol: float) -> list:
    if len(points) < 3:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    # (sin recursión: las poligonales de miles de puntos no agotan la pila)
    while stack:
        i, j = stack.pop()
        a, b = points[i], points[j]
        worst, index = -1.0, i
        # Una cuerda más corta que la tolerancia (un trazado cerrado, que vuelve a su comienzo) no da dirección:
        # se mide la distancia al punto, y así se parte primero por el punto más lejano
        degenerate = dist(a, b) <= tol
        for k in range(i + 1, j):
            d = dist(points[k], a) if degenerate else point_line_distance(points[k], a, b)
            if d > worst:
                worst, index = d, k
        if worst > tol:
            keep[index] = True
            stack.append((i, index))
            stack.append((index, j))
    return [q for q, k in zip(points, keep) if k]


# --------------------------------------------------------------------- ajuste de curvas (Schneider)


def fit(points: list[Point], tol: float, max_depth: int = 12, reach: float | None = None) -> list | None:
    """Cubic Béziers through POINTS (an ordered, smooth run) that pass within TOL of each, or None.

    Philip J. Schneider, "An Algorithm for Automatically Fitting Digitized Curves", Graphics Gems (1990): chord-
    length parameters, the two control arms by least squares with the end tangents fixed, a few Newton steps to
    improve the parameters, and a split at the worst point (with a common tangent there) when that is not enough.
    """
    pts = _dedupe(points, tol * 1e-3)
    if len(pts) < 2:
        return None
    if len(pts) == 2:
        return [Line(pts[1])]
    reach = 2 * tol if reach is None else reach
    t1 = _tangent(pts, 0, +1, reach)
    t2 = _tangent(pts, len(pts) - 1, -1, reach)
    if t1 is None or t2 is None:
        return None
    out: list = []
    if not _fit(pts, t1, t2, tol, out, max_depth, reach):
        return None
    return out


def _dedupe(points, eps):
    out = [points[0]]
    for q in points[1:]:
        if dist(q, out[-1]) > eps:
            out.append(q)
    return out


def _tangent(pts, i, step, reach):
    """The unit tangent at point I looking along STEP, from a point REACH away (noise does not turn it)."""
    here = pts[i]
    j = i + step
    reach = max(reach, 1e-12)
    while 0 <= j < len(pts) and dist(pts[j], here) < reach:
        j += step
    j = max(0, min(len(pts) - 1, j))
    d = dist(pts[j], here)
    if d < 1e-15:
        return None
    return ((pts[j][0] - here[0]) / d, (pts[j][1] - here[1]) / d)


def _fit(pts, t1, t2, tol, out, depth, reach) -> bool:
    if len(pts) == 2:
        d = dist(pts[0], pts[1]) / 3
        out.append(Cubic((pts[0][0] + t1[0] * d, pts[0][1] + t1[1] * d),
                         (pts[1][0] + t2[0] * d, pts[1][1] + t2[1] * d), pts[1]))
        return True
    u = _chord(pts)
    curve = _generate(pts, u, t1, t2)
    err, split = _max_error(pts, curve, u)
    if err <= tol:
        out.append(Cubic(curve[1], curve[2], curve[3]))
        return True
    # Cerca: unos pasos de Newton para afinar los parámetros
    if err <= tol * 4:
        for _ in range(6):
            u = [_newton(curve, q, t) for q, t in zip(pts, u)]
            curve = _generate(pts, u, t1, t2)
            err, split = _max_error(pts, curve, u)
            if err <= tol:
                out.append(Cubic(curve[1], curve[2], curve[3]))
                return True
    if depth <= 0:
        return False
    split = max(1, min(len(pts) - 2, split))
    # Tangente común en el punto de división, de vecinos a cierta distancia (los de al lado son ruido)
    back = _tangent(pts, split, -1, reach)
    ahead = _tangent(pts, split, +1, reach)
    if back is None or ahead is None:
        return False
    tc = (back[0] - ahead[0], back[1] - ahead[1])
    n = math.hypot(*tc)
    if n < 1e-15:
        return False
    tc = (tc[0] / n, tc[1] / n)
    return (_fit(pts[:split + 1], t1, tc, tol, out, depth - 1, reach)
            and _fit(pts[split:], (-tc[0], -tc[1]), t2, tol, out, depth - 1, reach))


def _chord(pts) -> list[float]:
    u = [0.0]
    for a, b in zip(pts, pts[1:]):
        u.append(u[-1] + dist(a, b))
    total = u[-1] or 1.0
    return [x / total for x in u]


def _generate(pts, u, t1, t2):
    """The cubic (p0, c1, c2, p3) with the given end tangents that best fits PTS at parameters U."""
    p0, p3 = pts[0], pts[-1]
    c00 = c01 = c11 = x0 = x1 = 0.0
    for q, t in zip(pts, u):
        b0, b1, b2, b3 = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
        a1 = (t1[0] * b1, t1[1] * b1)
        a2 = (t2[0] * b2, t2[1] * b2)
        c00 += a1[0] * a1[0] + a1[1] * a1[1]
        c01 += a1[0] * a2[0] + a1[1] * a2[1]
        c11 += a2[0] * a2[0] + a2[1] * a2[1]
        rest = (q[0] - (p0[0] * (b0 + b1) + p3[0] * (b2 + b3)), q[1] - (p0[1] * (b0 + b1) + p3[1] * (b2 + b3)))
        x0 += a1[0] * rest[0] + a1[1] * rest[1]
        x1 += a2[0] * rest[0] + a2[1] * rest[1]
    det = c00 * c11 - c01 * c01
    seg = dist(p0, p3)
    alpha1 = alpha2 = 0.0
    if abs(det) > 1e-18:
        alpha1 = (x0 * c11 - x1 * c01) / det
        alpha2 = (c00 * x1 - c01 * x0) / det
    # Brazos inválidos (negativos o diminutos): el tercio de la cuerda, como Schneider
    eps = 1e-6 * seg
    if alpha1 < eps or alpha2 < eps:
        alpha1 = alpha2 = seg / 3
    return (p0, (p0[0] + t1[0] * alpha1, p0[1] + t1[1] * alpha1),
            (p3[0] + t2[0] * alpha2, p3[1] + t2[1] * alpha2), p3)


def _max_error(pts, curve, u) -> tuple[float, int]:
    worst, index = 0.0, len(pts) // 2
    for i, (q, t) in enumerate(zip(pts, u)):
        d = dist(cubic_point(*curve, t), q)
        if d > worst:
            worst, index = d, i
    return worst, index


def _newton(curve, q, t) -> float:
    """One Newton step for the parameter of the point of CURVE nearest Q."""
    p0, p1, p2, p3 = curve
    pt = cubic_point(p0, p1, p2, p3, t)
    d1 = [(3 * (p1[i] - p0[i]), 3 * (p2[i] - p1[i]), 3 * (p3[i] - p2[i])) for i in (0, 1)]
    d2 = [(2 * (d1[i][1] - d1[i][0]), 2 * (d1[i][2] - d1[i][1])) for i in (0, 1)]
    s = 1 - t
    q1 = [d1[i][0] * s * s + 2 * d1[i][1] * s * t + d1[i][2] * t * t for i in (0, 1)]
    q2 = [d2[i][0] * s + d2[i][1] * t for i in (0, 1)]
    num = (pt[0] - q[0]) * q1[0] + (pt[1] - q[1]) * q1[1]
    den = q1[0] ** 2 + q1[1] ** 2 + (pt[0] - q[0]) * q2[0] + (pt[1] - q[1]) * q2[1]
    if abs(den) < 1e-18:
        return t
    return min(1.0, max(0.0, t - num / den))


# --------------------------------------------------------------------- cúbicas seguidas


def _merge_cubics(start, segs: list, tol: float) -> list:
    """Consecutive cubics joined into one while a single cubic with the same ends and end tangents fits them."""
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
            trial = _fit_group(cur, group + [segs[j]], tol)
            if trial is None:
                break
            group.append(segs[j])
            best = trial
            j += 1
        out.append(best)
        cur = best.end
        i = j
    return out


def _fit_group(p0, group: list[Cubic], tol: float) -> Cubic | None:
    pts = _dense(p0, group)
    t1 = _unit(group[0].c1, p0) or _unit(group[0].c2, p0)
    p3 = group[-1].end
    t2 = _unit(group[-1].c2, p3) or _unit(group[-1].c1, p3)
    if t1 is None or t2 is None:
        return None
    u = _chord(pts)
    curve = _generate(pts, u, t1, t2)
    for _ in range(4):
        u = [_newton(curve, q, t) for q, t in zip(pts, u)]
        curve = _generate(pts, u, t1, t2)
    err, _ = _max_error(pts, curve, u)
    if err > tol:
        return None
    return Cubic(curve[1], curve[2], curve[3])


def _unit(q, origin):
    d = dist(q, origin)
    if d < 1e-12:
        return None
    return ((q[0] - origin[0]) / d, (q[1] - origin[1]) / d)
