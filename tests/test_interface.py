"""La lengua de la ventana: cada texto que el código traduce (tr, ntr, N_) está en locale/es.xml, y nada más; las
traducciones tienen las mismas partes ({path}...) que el inglés."""

import sys

from conftest import ROOT

sys.path.insert(0, str(ROOT / "tools"))
import texts  # noqa: E402

from py_svg2tikz import interface  # noqa: E402


def test_every_text_translated_and_nothing_else():
    assert texts.main([]) == 0


def test_translation_used():
    assert interface.use("es")
    assert interface.tr("Converting…") == "Convirtiendo…"
    assert interface.tr("Saved {path}", path="a.tex") == "Guardado a.tex"
    assert not interface.use("xx") and interface.code() == "en"
    assert interface.tr("Converting…") == "Converting…"
    interface.use(None)
