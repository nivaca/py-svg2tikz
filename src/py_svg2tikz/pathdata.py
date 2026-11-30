"""Lectura de los datos de un trazado (el atributo d) y de las transformaciones (el atributo transform).

Todos los comandos de SVG se llevan a coordenadas absolutas y a tres clases de segmento: rectas, cúbicas y arcos
elípticos. Las cuadráticas pasan a cúbicas sin pérdida; los arcos se guardan con su centro, que es lo que permite
después escribirlos como arc de TikZ.
"""

from __future__ import annotations

import math
import re

from .geometry import (Cubic, Line, Matrix, SubPath, arc_from_endpoints, rotate, scale, skew_x, skew_y,
                       translate)

_TOKEN = re.compile(r"([MmZzLlHhVvCcSsQqTtAa])|([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)")
_ARGS = {"m": 2, "z": 0, "l": 2, "h": 1, "v": 1, "c": 6, "s": 4, "q": 4, "t": 2, "a": 7}


class PathError(ValueError):
    pass


_FAST = re.compile(r"([MmZzLlHhVvCcSsQqTt])|([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)|([,\s]+)|(.)")


def _tokens(d: str) -> list:
    """Commands (str) and numbers (float). The flags of an arc may be written together ("a1 1 0 01 5 5")."""
    if "a" not in d and "A" not in d:
        # Sin arcos: una sola expresión regular basta (mucho más rápido)
        out = []
        for cmd, num, _, bad in _FAST.findall(d):
            if cmd:
                out.append(cmd)
            elif num:
                out.append(float(num))
            elif bad:
                if bad.isalpha():
                    raise PathError(f"unknown path command {bad!r}")
                raise PathError(f"bad path data near {bad!r}")
        return out
    return _slow_tokens(d)


def _slow_tokens(d: str) -> list:
    """The tokens of data with arcs, read character by character for their flags."""
    out: list = []
    i = 0
    arc_index = -1  # posición dentro de los argumentos de un arco, para leer sus banderas
    while i < len(d):
        ch = d[i]
        if ch.isspace() or ch == ",":
            i += 1
            continue
        if ch.isalpha():
            if ch not in "MmZzLlHhVvCcSsQqTtAa":
                raise PathError(f"unknown path command {ch!r}")
            out.append(ch)
            arc_index = 0 if ch in "Aa" else -1
            i += 1
            continue
        # Banderas del arco: un solo dígito, 0 o 1
        if arc_index in (3, 4) and ch in "01":
            out.append(float(ch))
            i += 1
            arc_index = (arc_index + 1) % 7
            continue
        m = _TOKEN.match(d, i)
        if not m or m.group(2) is None:
            raise PathError(f"bad path data near {d[i:i + 20]!r}")
        out.append(float(m.group(2)))
        i = m.end()
        if arc_index >= 0:
            arc_index = (arc_index + 1) % 7
    return out


def parse_path(d: str | None) -> list[SubPath]:
    """The subpaths of D, in the user space of the element (absolute coordinates)."""
    if not d:
        return []
    tokens = _tokens(d)
    subpaths: list[SubPath] = []
    current: SubPath | None = None
    x = y = 0.0
    start = (0.0, 0.0)
    last_ctrl = None  # último punto de control (para S y T) y su clase
    last_kind = ""
    i = 0
    cmd = None
    while i < len(tokens):
        if isinstance(tokens[i], str):
            cmd = tokens[i]
            i += 1
        elif cmd is None:
            raise PathError("path data does not start with a command")
        lower = cmd.lower()
        rel = cmd.islower()
        n = _ARGS[lower]
        if lower == "z":
            if current is not None:
                current.closed = True
                x, y = start
            current = None
            last_kind = ""
            cmd = None if i >= len(tokens) or isinstance(tokens[i], str) else cmd
            if cmd is not None:
                raise PathError("numbers after Z")
            continue
        args = tokens[i:i + n]
        if len(args) < n or any(isinstance(a, str) for a in args):
            raise PathError(f"command {cmd} needs {n} numbers")
        i += n
        # Un segmento tras Z sin M empieza en el punto inicial
        if current is None and lower != "m":
            current = SubPath((x, y))
            subpaths.append(current)
            start = (x, y)
        if lower == "m":
            x, y = (x + args[0], y + args[1]) if rel else (args[0], args[1])
            current = SubPath((x, y))
            subpaths.append(current)
            start = (x, y)
            # Los pares que siguen a M son rectas
            cmd = "l" if rel else "L"
            last_kind = ""
            continue
        if lower in "lhv":
            if lower == "l":
                x, y = (x + args[0], y + args[1]) if rel else (args[0], args[1])
            elif lower == "h":
                x = x + args[0] if rel else args[0]
            else:
                y = y + args[0] if rel else args[0]
            current.segments.append(Line((x, y)))
            last_kind = ""
        elif lower in "cs":
            if lower == "c":
                vals = [args[k] + (x if k % 2 == 0 else y) if rel else args[k] for k in range(6)]
                c1 = (vals[0], vals[1])
                c2, end = (vals[2], vals[3]), (vals[4], vals[5])
            else:
                vals = [args[k] + (x if k % 2 == 0 else y) if rel else args[k] for k in range(4)]
                # Reflejo del control anterior, si lo hubo
                c1 = (2 * x - last_ctrl[0], 2 * y - last_ctrl[1]) if last_kind == "c" else (x, y)
                c2, end = (vals[0], vals[1]), (vals[2], vals[3])
            current.segments.append(Cubic(c1, c2, end))
            last_ctrl, last_kind = c2, "c"
            x, y = end
        elif lower in "qt":
            if lower == "q":
                vals = [args[k] + (x if k % 2 == 0 else y) if rel else args[k] for k in range(4)]
                q, end = (vals[0], vals[1]), (vals[2], vals[3])
            else:
                end = (x + args[0], y + args[1]) if rel else (args[0], args[1])
                q = (2 * x - last_ctrl[0], 2 * y - last_ctrl[1]) if last_kind == "q" else (x, y)
            # La cuadrática como cúbica, exacta
            c1 = (x + 2 / 3 * (q[0] - x), y + 2 / 3 * (q[1] - y))
            c2 = (end[0] + 2 / 3 * (q[0] - end[0]), end[1] + 2 / 3 * (q[1] - end[1]))
            current.segments.append(Cubic(c1, c2, end))
            last_ctrl, last_kind = q, "q"
            x, y = end
        else:
            rx, ry, phi, large, sweep, ex, ey = args
            end = (x + ex, y + ey) if rel else (ex, ey)
            seg = arc_from_endpoints((x, y), rx, ry, phi, bool(large), bool(sweep), end)
            if seg is not None:
                current.segments.append(seg)
            x, y = end
            last_kind = ""
    return subpaths


_TRANSFORM = re.compile(r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]*)\)")


def parse_transform(text: str | None) -> Matrix:
    """The matrix of a transform list ("translate(10) rotate(30 5 5)"). Unknown parts are skipped."""
    m = Matrix()
    if not text:
        return m
    from .units import numbers

    for name, args in _TRANSFORM.findall(text):
        v = numbers(args)
        if name == "matrix" and len(v) == 6:
            t = Matrix(*v)
        elif name == "translate" and v:
            t = translate(v[0], v[1] if len(v) > 1 else 0.0)
        elif name == "scale" and v:
            t = scale(v[0], v[1] if len(v) > 1 else None)
        elif name == "rotate" and v:
            t = rotate(v[0], v[1], v[2]) if len(v) >= 3 else rotate(v[0])
        elif name == "skewX" and v:
            t = skew_x(v[0])
        elif name == "skewY" and v:
            t = skew_y(v[0])
        else:
            continue
        m = m @ t
    return m


def polygon(points: list[float], closed: bool) -> list[SubPath]:
    """A polyline or polygon from its list of coordinates."""
    pts = list(zip(points[0::2], points[1::2]))
    if not pts:
        return []
    return [SubPath(pts[0], [Line(p) for p in pts[1:]], closed)]


def rect(x: float, y: float, w: float, h: float, rx: float, ry: float) -> list[SubPath]:
    """A rectangle, with its corners rounded by arcs when rx and ry are given."""
    if w <= 0 or h <= 0:
        return []
    rx, ry = min(rx, w / 2), min(ry, h / 2)
    if rx <= 0 or ry <= 0:
        return [SubPath((x, y), [Line((x + w, y)), Line((x + w, y + h)), Line((x, y + h))], True)]
    sp = SubPath((x + rx, y))
    segs = sp.segments
    # Cada esquina es un cuarto de elipse
    corners = [((x + w - rx, y), (x + w, y + ry)), ((x + w, y + h - ry), (x + w - rx, y + h)),
               ((x + rx, y + h), (x, y + h - ry)), ((x, y + ry), (x + rx, y))]
    for line_end, arc_end in corners:
        if abs(line_end[0] - (segs[-1].end if segs else sp.start)[0]) > 1e-12 or \
                abs(line_end[1] - (segs[-1].end if segs else sp.start)[1]) > 1e-12:
            segs.append(Line(line_end))
        segs.append(arc_from_endpoints(line_end, rx, ry, 0, False, True, arc_end))
    sp.closed = True
    return [sp]


def ellipse(cx: float, cy: float, rx: float, ry: float) -> list[SubPath]:
    """A whole ellipse, as two half arcs."""
    if rx <= 0 or ry <= 0:
        return []
    from .geometry import Arc

    n = (rx, 0.0, 0.0, ry)
    a1 = Arc((cx, cy), n, 0.0, math.pi, (cx - rx, cy))
    a2 = Arc((cx, cy), n, math.pi, math.pi, (cx + rx, cy))
    return [SubPath((cx + rx, cy), [a1, a2], True)]
