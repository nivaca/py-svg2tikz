"""Las comprobaciones a ojo, hechas a máquina: cada SVG de examples/ y de tests/data/ (y algunos con simplificación o
transformaciones) se dibuja con Inkscape (o rsvg-convert) y su TikZ con LuaLaTeX, y la diferencia entre las dos
imágenes (tools/visual.py) no puede ser peor que la guardada en tests/data/visual-baseline.toml más un margen. Se
salta si falta alguno de esos programas."""

import sys
import tomllib

import pytest
from conftest import ROOT

sys.path.insert(0, str(ROOT / "tools"))
import visual  # noqa: E402

pytestmark = pytest.mark.skipif(not visual.available(),
                                reason="needs rsvg-convert or Inkscape, lualatex, pdftoppm and ImageMagick")


def test_every_case_has_a_baseline():
    baseline = tomllib.loads(visual.BASELINE.read_text(encoding="utf-8"))
    missing = [visual.key(n, o) for n, o in visual.cases() if visual.key(n, o) not in baseline]
    assert not missing, f"no baseline for {missing} (tools/visual.py --baseline)"


@pytest.mark.skipif(not visual.is_reference(visual.renderer()),
                    reason="the baseline was measured with Inkscape; rsvg-convert draws some SVGs otherwise")
def test_drawings_look_like_their_svg():
    baseline = tomllib.loads(visual.BASELINE.read_text(encoding="utf-8"))
    items = [(n, o) for n, o in visual.cases() if visual.key(n, o) in baseline]
    found = visual.measure(items)
    worse = {k: (v, baseline[k]) for k, v in found.items() if v is None or v > visual.limit(baseline[k])}
    assert not worse, "drawings that got worse (score, baseline): " + ", ".join(
        f"{k}: {v if v is None else round(v, 4)} > {b}" for k, (v, b) in worse.items())
