"""--text path: las letras como contornos, con fontTools y fc-match (se salta si faltan)."""

import pytest
from conftest import tikz_warn

from py_svg2tikz import fonts

pytestmark = pytest.mark.skipif(not fonts.available(), reason="needs fontTools and fc-match")


def test_text_as_outlines():
    out, warnings = tikz_warn('<text x="10" y="50" font-family="sans-serif" font-size="20" fill="blue">Hi</text>',
                              text="path")
    assert "\\node" not in out and "\\fill[blue]" in out and ".. controls" in out or "--" in out
    assert not warnings


def test_anchor_moves_the_outline():
    start, _ = tikz_warn('<text x="50" y="50">Wide</text>', text="path", origin="svg")
    end, _ = tikz_warn('<text x="50" y="50" text-anchor="end">Wide</text>', text="path", origin="svg")
    first = start.split("\\fill")[1].split(")")[0]
    assert first != end.split("\\fill")[1].split(")")[0]
