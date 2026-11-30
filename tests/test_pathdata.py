"""Pruebas de la lectura de d y de transform: comandos relativos, implícitos, banderas juntas, cuadráticas."""

import pytest
from conftest import ROOT  # noqa: F401

from py_svg2tikz.geometry import Arc, Cubic, Line
from py_svg2tikz.pathdata import PathError, parse_path, parse_transform


def test_relative_and_implicit_lines():
    (sp,) = parse_path("m10 10 20 0 0 20 h-20 z")
    assert sp.start == (10, 10)
    assert [s.end for s in sp.segments] == [(30, 10), (30, 30), (10, 30)]
    assert sp.closed


def test_numbers_without_separators():
    (sp,) = parse_path("M1.5.5L-1-2")
    assert sp.start == (1.5, 0.5)
    assert sp.segments[0].end == (-1, -2)


def test_packed_arc_flags():
    (sp,) = parse_path("M0 0a5 5 0 1010 0")
    assert isinstance(sp.segments[0], Arc)
    assert sp.segments[0].end == (10, 0)


def test_smooth_curves_reflect_the_control_point():
    (sp,) = parse_path("M0 0 C 0 10 10 10 10 0 S 20 -10 20 0")
    c = sp.segments[1]
    assert isinstance(c, Cubic) and c.c1 == pytest.approx((10, -10))


def test_quadratic_becomes_an_exact_cubic():
    (sp,) = parse_path("M0 0 Q 3 6 6 0")
    c = sp.segments[0]
    assert c.c1 == pytest.approx((2, 4)) and c.c2 == pytest.approx((4, 4))


def test_segment_after_close_starts_at_subpath_start():
    subs = parse_path("M5 5 L 10 5 Z L 5 10")
    assert len(subs) == 2 and subs[1].start == (5, 5) and isinstance(subs[1].segments[0], Line)


def test_bad_data_raises():
    with pytest.raises(PathError):
        parse_path("M 0 0 L 1")


def test_transform_list():
    m = parse_transform("translate(10,20) scale(2) rotate(90)")
    assert m.apply((1, 0)) == pytest.approx((10, 22))
    assert parse_transform("matrix(1 0 0 1 5 6)").apply((0, 0)) == (5, 6)
    assert parse_transform("rotate(180 5 5)").apply((0, 0)) == pytest.approx((10, 10))
