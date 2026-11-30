"""Pruebas de la geometría: matrices, arcos de SVG con su centro, elipses transformadas y su escritura como arc."""

import math

import pytest
from conftest import ROOT  # noqa: F401

from py_svg2tikz.geometry import (Matrix, arc_from_endpoints, canonical_ellipse, rotate, scale, translate)
from py_svg2tikz.shapes import arc_angles


def close(p, q, eps=1e-9):
    return abs(p[0] - q[0]) < eps and abs(p[1] - q[1]) < eps


def test_matrix_order_and_inverse():
    m = translate(10, 5) @ rotate(90) @ scale(2)
    assert close(m.apply((1, 0)), (10, 7))
    assert close(m.inverse().apply(m.apply((3, -4))), (3, -4))
    assert m.is_similarity()
    assert not (scale(1, 2)).is_similarity()


def test_arc_center_and_ends():
    arc = arc_from_endpoints((0, 0), 10, 10, 0, False, True, (20, 0))
    assert close(arc.center, (10, 0))
    assert close(arc.point(arc.t0), (0, 0))
    assert close(arc.point(arc.t0 + arc.dt), (20, 0))
    assert abs(abs(arc.dt) - math.pi) < 1e-9


def test_arc_radii_too_small_are_scaled_up():
    arc = arc_from_endpoints((0, 0), 1, 1, 0, False, True, (10, 0))
    rx, ry, *_ = canonical_ellipse(arc.n)
    assert abs(rx - 5) < 1e-9 and abs(ry - 5) < 1e-9


def test_large_arc_flag_takes_the_long_way():
    small = arc_from_endpoints((0, 0), 10, 10, 0, False, True, (10, 10))
    large = arc_from_endpoints((0, 0), 10, 10, 0, True, True, (10, 10))
    assert abs(small.dt) < math.pi < abs(large.dt)


@pytest.mark.parametrize("m", [Matrix(), Matrix(1, 0, 0, -1, 0, 0), rotate(37) @ scale(2, 0.5)])
def test_transformed_arc_keeps_its_points(m):
    arc = arc_from_endpoints((3, 1), 7, 4, 20, True, False, (9, 6))
    t = arc.transformed(m)
    for k in range(9):
        s = arc.t0 + arc.dt * k / 8
        assert close(t.point(s), m.apply(arc.point(s)), 1e-7)


def test_cubics_follow_the_arc():
    arc = arc_from_endpoints((0, 0), 5, 3, 0, True, True, (5, 3)).transformed(rotate(15))
    from py_svg2tikz.geometry import cubic_point

    cur = arc.point(arc.t0)
    for c in arc.to_cubics():
        mid = cubic_point(cur, c.c1, c.c2, c.end, 0.5)
        rx, ry, psi, ts, sign = canonical_ellipse(arc.n)
        # The midpoint lies on the ellipse
        r = Matrix(*_inv_axes(arc)).apply((mid[0] - arc.center[0], mid[1] - arc.center[1]))
        assert abs(math.hypot(*r) - 1) < 1e-3
        cur = c.end


def _inv_axes(arc):
    n11, n21, n12, n22 = arc.n
    inv = Matrix(n11, n21, n12, n22, 0, 0).inverse()
    return inv.a, inv.b, inv.c, inv.d, 0, 0


def test_arc_angles_after_the_y_flip():
    # Un cuarto de círculo en SVG (y hacia abajo), visto con y hacia arriba
    arc = arc_from_endpoints((10, 0), 10, 10, 0, False, True, (0, 10)).transformed(Matrix(1, 0, 0, -1, 0, 0))
    a0, a1, rx, ry = arc_angles(arc)
    assert rx == pytest.approx(10) and ry == pytest.approx(10)
    assert a0 == pytest.approx(0, abs=1e-6) and a1 == pytest.approx(-90, abs=1e-6)


def test_arc_angles_none_for_turned_ellipse():
    arc = arc_from_endpoints((0, 0), 10, 4, 30, False, True, (10, 5))
    assert arc_angles(arc) is None


def test_exact_bbox_of_curves_and_arcs():
    from py_svg2tikz.geometry import SubPath, subpaths_bbox
    from py_svg2tikz.pathdata import ellipse, parse_path

    # Una cúbica cuyo punto más alto (y = 0.75) no es ninguno de sus puntos de control
    box = subpaths_bbox(parse_path("M0 0 C 0 1 1 1 1 0"))
    assert box == pytest.approx((0, 0, 1, 0.75))
    box = subpaths_bbox(transform := ellipse(5, 5, 3, 2))
    assert box == pytest.approx((2, 3, 8, 7))
    turned = [SubPath(sp.start, [s.transformed(rotate(45)) for s in sp.segments]) for sp in transform]
    a = 3 * 3 / 2 + 2 * 2 / 2
    box = subpaths_bbox([SubPath(rotate(45).apply(sp.start), sp.segments) for sp in turned])
    cx, cy = rotate(45).apply((5, 5))
    assert box == pytest.approx((cx - a ** 0.5, cy - a ** 0.5, cx + a ** 0.5, cy + a ** 0.5))
