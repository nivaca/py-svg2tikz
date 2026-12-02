"""De TikZ a SVG: el documento que se arma para el código, las opciones y sus conjuntos, la línea de comandos (que va
sola a esta dirección con archivos de LaTeX) y, si están LaTeX y dvisvgm, la conversión misma y su ventana. Con una
carpeta de configuración propia: nunca la del usuario."""

import os

import pytest
from conftest import ROOT

from py_svg2tikz import tikz2svg
from py_svg2tikz.tikz2svg import ReverseOptions

needs_tex = pytest.mark.skipif(not tikz2svg.available(), reason="needs LuaLaTeX and dvisvgm")


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))


def test_the_document_made_for_the_code():
    o = ReverseOptions(libraries="calc, decorations.pathmorphing", preamble="\\usepackage{amssymb}", border=3)
    # Solo órdenes: van en un tikzpicture, en un standalone con el controlador dvisvgm
    doc = tikz2svg.document("% Needs: \\usepackage{xcolor} \\usetikzlibrary{shapes.geometric}\n\\draw (0,0) -- (1,1);",
                            o)
    assert doc.startswith("\\def\\pgfsysdriver{pgfsys-dvisvgm.def}")
    assert "\\documentclass[tikz,dvisvgm,border=3pt]{standalone}" in doc and "\\usepackage{xcolor}" in doc
    assert "shapes.geometric" in doc and "decorations.pathmorphing" in doc and "arrows.meta" in doc
    assert "\\begin{tikzpicture}\n% Needs" in doc and "\\usepackage{amssymb}" in doc
    # Un tikzpicture no se envuelve otra vez; un documento entero queda como está
    assert tikz2svg.document("\\begin{tikzpicture}\\end{tikzpicture}", o).count("\\begin{tikzpicture}") == 1
    whole = "\\documentclass{article}\\usepackage{tikz}\\begin{document}\\tikz\\draw(0,0)--(1,0);\\end{document}"
    assert tikz2svg.document(whole, o) == "\\def\\pgfsysdriver{pgfsys-dvisvgm.def}\n" + whole


def test_options_presets_and_defaults():
    names = set(tikz2svg.presets())
    assert {"web", "inkscape", "text", "large"} <= names
    web = tikz2svg.load_preset("web", ReverseOptions())
    assert (web.text, web.precision) == ("paths", 2)
    tikz2svg.save_preset("mine", ReverseOptions(zoom=3, engine="pdflatex"))
    assert tikz2svg.load_preset("mine").zoom == 3 and not tikz2svg.presets()["mine"][1]
    tikz2svg.delete_preset("mine")
    with pytest.raises(ValueError):
        tikz2svg.delete_preset("web")
    tikz2svg.save_defaults(ReverseOptions(border=5))
    assert tikz2svg.defaults().border == 5
    from py_svg2tikz import settings

    assert settings.read()["tikz2svg"] == {"border": 5.0}
    with pytest.raises(ValueError):
        tikz2svg.from_table({"zoom": "big"})
    with pytest.raises(ValueError):
        ReverseOptions(engine="tex").validate()


def test_the_command_line_takes_this_direction_by_itself():
    from py_svg2tikz.cli import wants_svg

    assert wants_svg(["fig.tex"]) and wants_svg(["fig.tikz", "-o", "fig.svg"]) and wants_svg(["--to-svg", "-"])
    assert not wants_svg(["fig.svg", "-o", "fig.tex"]) and not wants_svg(["fig.svg"])
    assert tikz2svg.main(["--list-presets"]) == 0


@needs_tex
def test_tikz_becomes_svg(tmp_path, capsys):
    # Solo órdenes: un dibujo, con su título
    svgs = tikz2svg.convert("\\draw[blue, ->] (0,0) -- (2,1) node[above] {$x^2$};", ReverseOptions(title="A test"))
    assert len(svgs) == 1 and svgs[0].lstrip().startswith("<?xml") and "<title>A test</title>" in svgs[0]
    two = tmp_path / "two.tex"
    two.write_text("\\begin{tikzpicture}\\draw (0,0) -- (1,0);\\end{tikzpicture}\n"
                   "\\begin{tikzpicture}\\draw (0,0) circle (1);\\end{tikzpicture}\n")
    from py_svg2tikz.cli import main

    assert main([str(two), "-o", str(tmp_path / "out.svg"), "-q"]) == 0
    assert (tmp_path / "out-1.svg").is_file() and (tmp_path / "out-2.svg").is_file()
    bad = tmp_path / "bad.tex"
    bad.write_text("\\draw (0,0) -- (1,1) \\undefinedthing;")
    assert main([str(bad), "-o", str(tmp_path / "bad.svg")]) == 1
    assert "Undefined control sequence" in capsys.readouterr().err


@needs_tex
def test_round_trip_from_svg():
    from py_svg2tikz import convert

    code, _ = convert((ROOT / "tests" / "data" / "showcase.svg").read_bytes())
    svg = tikz2svg.convert(code, ReverseOptions(text="fonts"))[0]
    assert "<path" in svg and "@font-face" in svg


def test_the_window(tmp_path):
    """The same window, in the direction of TikZ to SVG: a .tex file sets it."""
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import time

    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    from py_svg2tikz.gui.window import Window

    tex = tmp_path / "fig.tex"
    tex.write_text("\\draw[blue] (0,0) circle (1);")
    w = Window(str(tex))
    page = w.reverse
    assert w.mode == "tikz2svg" and w.stack.currentWidget() is page and "fig.tex" in w.windowTitle()
    assert "circle" in page.editor.toPlainText() and not page.delete_button.isEnabled()
    page.use_preset("large")
    assert page.zoom.value() == 2 and page.read().zoom == 2
    if tikz2svg.available():
        end = time.time() + 60
        while time.time() < end and not page.svgs:
            app.processEvents()
            time.sleep(0.05)
        assert page.svgs and "<svg" in page.code_view.toPlainText()
        assert page.write(tmp_path / "out.svg")[0].read_text().count("<svg") == 1
    w.close()
    import shiboken6

    shiboken6.delete(w)
    app.processEvents()
