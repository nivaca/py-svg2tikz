"""La simplificación (--simplify): las esquinas quedan, lo liso queda liso y sin ruido, nada se aparta más que la
tolerancia, un trazado cerrado no pierde puntas, los rectángulos calcados vuelven a ser rectangle, las órdenes
iguales se juntan (con cuidado) y las motas se van."""

import math
import random

import pytest
from conftest import ROOT, svg

from py_svg2tikz import convert
from py_svg2tikz.geometry import Line, SubPath, sample
from py_svg2tikz.options import Options
from py_svg2tikz.simplify import Params, _rdp, fit, simplify


def deviation(orig: SubPath, new: SubPath) -> float:
    """The farthest any point of ORIG lies from NEW."""
    a, b = sample(orig, 8), sample(new, 16)
    if new.closed:
        b = b + [b[0]]

    def d(q, u, v):
        dx, dy = v[0] - u[0], v[1] - u[1]
        n = dx * dx + dy * dy
        t = 0 if n == 0 else max(0, min(1, ((q[0] - u[0]) * dx + (q[1] - u[1]) * dy) / n))
        return math.dist(q, (u[0] + t * dx, u[1] + t * dy))

    return max(min(d(q, u, v) for u, v in zip(b, b[1:])) for q in a)


def noisy(points, steps, amp, seed=1, closed=True):
    random.seed(seed)
    out = []
    pairs = zip(points, points[1:] + points[:1]) if closed else zip(points, points[1:])
    for (x0, y0), (x1, y1) in pairs:
        for t in range(steps):
            out.append((x0 + (x1 - x0) * t / steps + random.uniform(-amp, amp),
                        y0 + (y1 - y0) * t / steps + random.uniform(-amp, amp)))
    return SubPath(out[0], [Line(p) for p in out[1:]], closed)


def test_corners_kept_and_noise_gone():
    star = [(50 + 40 * math.sin(2 * math.pi * k * 2 / 5), 50 - 40 * math.cos(2 * math.pi * k * 2 / 5)) for k in range(5)]
    sp = noisy(star, 12, 0.3)
    out = simplify(sp, Params(tol=2.0, fit=True, snap=True))
    # Cinco lados, cinco vértices: las puntas de la estrella
    assert len(out.segments) <= 6 and deviation(sp, out) <= 2.0 * 1.2


def test_smooth_curve_becomes_few_curves():
    random.seed(5)
    pts = [(t, 20 * math.sin(t / 15) + random.uniform(-0.3, 0.3)) for t in range(0, 200)]
    sp = SubPath(pts[0], [Line(p) for p in pts[1:]])
    out = simplify(sp, Params(tol=1.5, fit=True, snap=True))
    cubics = [x for x in out.segments if type(x).__name__ == "Cubic"]
    assert len(out.segments) <= 12 and len(cubics) >= len(out.segments) - 2
    assert deviation(sp, out) <= 1.5 * 1.2


def test_closed_path_keeps_its_spikes():
    # Una estrella de doce puntas poco hondas: la reducción de una figura cerrada no las pierde
    pts = []
    for k in range(24):
        a, r = math.pi * k / 12, (40 if k % 2 == 0 else 30)
        pts.append((r * math.cos(a), r * math.sin(a)))
    sp = SubPath(pts[0], [Line(p) for p in pts[1:]], True)
    assert len(_rdp(pts + [pts[0]], 2.0)) >= 24
    out = simplify(sp, Params(tol=2.0, fit=True, snap=True))
    assert deviation(sp, out) <= 2.0 * 1.05


def test_traced_square_is_a_rectangle_again():
    body = (f'<path d="M{" L".join(f"{x:.2f},{y:.2f}" for x, y in sample(noisy([(10, 10), (90, 10), (90, 70), (10, 70)], 15, 0.4), 1))}Z" '
            'fill="black"/>')
    out, _ = convert(svg(body), Options(header=False, simplify="high"))
    assert "rectangle" in out


def test_fit_follows_points():
    pts = [(math.cos(t / 20), math.sin(t / 20)) for t in range(63)]
    curves = fit(pts, 0.01)
    assert curves and len(curves) <= 6
    assert fit([(0, 0), (1, 1)], 0.1)[0].end == (1, 1)


def test_levels_shorten_and_notes_summarise():
    data = (ROOT / "docs" / "manual" / "simplify.svg").read_bytes()
    sizes = []
    for level in ("none", "low", "medium", "high", "extreme"):
        notes = []
        code, _ = convert(data, Options(header=False, simplify=level), notes=notes)
        sizes.append(len(code))
        assert bool(notes) == (level != "none")
    assert sizes == sorted(sizes, reverse=True)
    assert "segments" in notes[0] and "path commands" in notes[0]


def test_tolerance_and_despeckle_options():
    body = '<circle cx="50" cy="50" r="30"/>' + "".join(f'<circle cx="{x}" cy="90" r="0.5"/>' for x in (10, 20))
    out, _ = convert(svg(body), Options(header=False, despeckle="1%"))
    assert out.count("circle[") == 1
    out, _ = convert(svg(body), Options(header=False, simplify_tolerance="0.5mm"))
    assert out.count("circle[") == 3
    with pytest.raises(ValueError):
        Options(simplify_tolerance="lots").validate()
    with pytest.raises(ValueError):
        Options(corner_angle=200).validate()


def test_merging_commands():
    lines = "".join(f'<path d="M0,{y} H90" stroke="gray"/>' for y in (10, 20, 30))
    out, _ = convert(svg(lines), Options(header=False, simplify="low"))
    assert out.count("\\draw") == 1
    out, _ = convert(svg(lines), Options(header=False, simplify="low", merge_paths=False))
    assert out.count("\\draw") == 3
    # Transparencias, puntas de flecha y rellenos que se tocan no se juntan
    see = "".join(f'<path d="M0,{y} H90" stroke="gray" stroke-opacity="0.5"/>' for y in (10, 20))
    assert convert(svg(see), Options(header=False, simplify="low"))[0].count("\\draw") == 2
    touching = '<rect width="50" height="50" fill="red"/><rect x="25" y="25" width="50" height="50" fill="red"/>'
    assert convert(svg(touching), Options(header=False, simplify="low"))[0].count("\\fill") == 2
    apart = '<rect width="20" height="20" fill="red"/><rect x="40" width="20" height="20" fill="red"/>'
    assert convert(svg(apart), Options(header=False, simplify="low"))[0].count("\\fill") == 1
    # Una orden repetida se quita
    twice = '<path d="M0,10 H90" stroke="gray"/><path d="M0,10 H90" stroke="gray"/>'
    out = convert(svg(twice), Options(header=False, simplify="low"))[0]
    assert out.count("\\draw") == 1 and out.count(" -- ") == 1
