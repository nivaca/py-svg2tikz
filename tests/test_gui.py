"""La ventana, sin pantalla (QT_QPA_PLATFORM=offscreen): abrir un SVG, cambiar ajustes y ver cambiar el código,
guardar el TikZ y los valores propios (que la línea de comandos lee después), cambiar la lengua y, si hay LaTeX,
dibujar la vista previa. Con una carpeta de configuración propia: nunca la del usuario."""

from __future__ import annotations

import os
import shutil
import time

import pytest
from conftest import ROOT

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox  # noqa: E402

SHOWCASE = ROOT / "tests" / "data" / "showcase.svg"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    from py_svg2tikz import interface
    from py_svg2tikz.gui.window import Window

    interface.use(None)
    w = Window()
    # (sin vistas previas lentas, salvo en la prueba que las mira)
    w.auto_preview = False
    monkeypatch.setattr(w.worker, "draw_svg", lambda *a: None)
    yield w
    w.close()
    interface.use(None)


def wait(app, done, seconds=20.0):
    """Runs Qt's events until DONE() is true (or the time is up)."""
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        if done():
            return True
        time.sleep(0.02)
    return False


def converted(app, w, before=""):
    w.timer.stop()
    w.convert_now()
    assert wait(app, lambda: w.code and w.code != before), "no conversion"
    return w.code


def test_open_and_convert(app, window):
    window.load(SHOWCASE)
    code = converted(app, window)
    assert "\\begin{tikzpicture}" in code and "box/.style" in code
    assert window.windowTitle().startswith("showcase.svg")
    assert "lines" in window.size_label.text()
    assert window.recent[0] == str(SHOWCASE.resolve())


def test_settings_change_the_code(app, window):
    window.load(SHOWCASE)
    before = converted(app, window)
    unit = window.controls["unit"]
    assert isinstance(unit, QComboBox)
    unit.setCurrentIndex(unit.findData("mm"))
    after = converted(app, window, before)
    assert "x=1mm, y=1mm" in after
    styles = window.controls["no-styles"]
    assert isinstance(styles, QCheckBox) and styles.isChecked()
    styles.setChecked(False)  # (sin estilos con nombre: --no-styles)
    assert window.values["no-styles"] is True
    plain = converted(app, window, after)
    assert "/.style" not in plain.split("every node")[0] + plain.split("},", 1)[-1]


def test_save_tikz(app, window, tmp_path):
    window.load(SHOWCASE)
    converted(app, window)
    target = tmp_path / "out" / "showcase.tex"
    target.parent.mkdir()
    window.write(target)
    assert "\\begin{tikzpicture}" in target.read_text() and window.saved_to == target


def test_defaults_are_shared_with_the_command_line(app, window, tmp_path, capsys):
    from py_svg2tikz import settings
    from py_svg2tikz.cli import main

    window.changed("unit", "pt")
    window.changed("no-comments", True)
    window.save_defaults()
    data = settings.read()
    assert data["unit"] == "pt" and data["no-comments"] is True and data["gui"]["engine"] == "lualatex"
    # La línea de comandos los toma, y no se queja de la tabla [gui]
    assert main([str(SHOWCASE), "--no-header"]) == 0
    assert "x=1pt, y=1pt" in capsys.readouterr().out
    window.reset()
    assert window.values["unit"] == "cm"


def test_language(app, window):
    window.set_language("es")
    menus = [a.text() for a in window.menuBar().actions()]
    assert "&Archivo" in menus and "&Ajustes" in menus
    from py_svg2tikz import settings

    assert settings.gui()["interface"] == "es"
    window.set_language("en")
    assert "&File" in [a.text() for a in window.menuBar().actions()]


def test_bad_file(app, window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    bad = tmp_path / "bad.svg"
    bad.write_text("<svg")
    shown = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: shown.append(a))
    window.load(bad)
    window.timer.stop()
    assert wait(app, lambda: "could not be converted" in window.statusBar().currentMessage())
    window.load(tmp_path / "missing.svg")
    assert shown


@pytest.mark.skipif(not shutil.which("lualatex"), reason="needs lualatex")
def test_preview_is_drawn(app, window):
    window.auto_preview = True
    window.load(SHOWCASE)
    converted(app, window)
    assert wait(app, lambda: not window.tikz_view.image.isNull(), 120), window.tikz_view.text()


def test_options_round_trip():
    from py_svg2tikz.gui import options as opt

    values = opt.defaults()
    values.update(unit="mm", precision="2", simplify="medium", width="8cm")
    o = opt.options(values)
    assert (o.unit, o.precision, o.simplify) == ("mm", 2, "medium") and o.width == pytest.approx(80)
    assert opt.from_config(opt.to_config(values)) == values
    values["width"] = "8 furlongs"
    with pytest.raises(ValueError):
        opt.options(values)


def test_colour_and_transformation_settings(app, window):
    window.load(SHOWCASE)
    before = converted(app, window)
    mirror = window.controls["mirror"]
    mirror.setCurrentIndex(mirror.findData("vertical"))
    window.controls["color-model"].setCurrentIndex(window.controls["color-model"].findData("cmyk"))
    after = converted(app, window, before)
    assert "{cmyk}" in after and after != before
    from py_svg2tikz.gui import options as opt

    assert opt.from_config({"replace-color": ["red=navy", "blue=black"]})["replace-color"] == "red=navy, blue=black"


def test_presets_in_the_window(app, window, monkeypatch):
    from PySide6.QtWidgets import QInputDialog, QMessageBox

    from py_svg2tikz import settings

    window.use_preset("print-cmyk")
    assert window.values["color-model"] == "cmyk" and window.values["unit"] == "cm"
    assert window.preset_box.currentData() == "print-cmyk"
    window.changed("unit", "mm")
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("mine", True))
    window.save_preset()
    saved = (settings.presets_dir() / "mine.toml").read_text()
    assert 'unit = "mm"' in saved and 'color-model = "cmyk"' in saved
    assert window.preset == "mine" and window.user_preset()
    window.reset()
    assert window.values == __import__("py_svg2tikz.gui.options", fromlist=["x"]).defaults()
    window.use_preset("mine")
    assert window.values["unit"] == "mm"
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    window.delete_preset()
    assert "mine" not in settings.presets() and window.preset is None
    # Olvidar los valores guardados
    window.changed("unit", "pt")
    window.save_defaults()
    window.forget_defaults()
    assert "unit" not in settings.read() and window.values["unit"] == "cm"


FLOWCHART = ROOT / "examples" / "03-flowchart.svg"


def test_a_click_converts_one_element(app, window):
    from py_svg2tikz.pick import pick

    data = FLOWCHART.read_bytes()
    ident, box = pick(data, 0.5, 0.1)
    assert ident == "start" and 0.3 < box[0] < 0.5 < box[2] < 0.7
    assert pick(data, 0.01, 0.99) is None
    window.load(FLOWCHART)
    whole = converted(app, window)
    window.pick(0.5, 0.1)
    assert window.values["id"] == "start" and window.controls["id"].text() == "start"
    one = converted(app, window, whole)
    assert len(one) < len(whole) / 3
    # Esc: otra vez el dibujo entero; y lo elegido nunca se guarda
    window.pick(0.5, 0.1)
    from py_svg2tikz.gui import options as opt

    assert "id" not in opt.to_config(window.values)
    window.whole_drawing()
    assert window.values["id"] == ""


def test_the_code_can_be_edited(app, window, tmp_path):
    window.load(SHOWCASE)
    code = converted(app, window)
    window.code_view.setPlainText(code + "% mine\n")
    assert window.edited and window.revert_button.isEnabled()
    assert window.current_code().endswith("% mine\n")
    target = tmp_path / "edited.tex"
    window.write(target)
    assert target.read_text().endswith("% mine\n")
    window.revert_code()
    assert not window.edited and window.current_code() == code


def test_convert_a_folder(app, window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    shown = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: shown.append(a))
    for name in ("a.svg", "b.svg"):
        shutil.copy(SHOWCASE, tmp_path / name)
    (tmp_path / "bad.svg").write_text("<svg")
    results = []
    window.worker.signals.batch_done.connect(results.append)
    from py_svg2tikz.gui import options as opt

    window.worker.convert_batch(sorted(tmp_path.glob("*.svg")), opt.options(window.values))
    assert wait(app, lambda: results)
    done = {name: error for name, _w, error in results[0]}
    assert done["a.svg"] == "" and done["b.svg"] == "" and done["bad.svg"]
    assert (tmp_path / "a.tex").read_text().startswith("%") and not (tmp_path / "bad.tex").exists()
    # (y la ventana lo dice: dos de tres)
    assert wait(app, lambda: shown) and "2 of 3" in shown[0][2]


def test_views_zoom_and_fit(app, window):
    from PySide6.QtGui import QImage

    image = QImage(200, 100, QImage.Format.Format_RGB32)
    window.tikz_view.show_image(image)
    window.tikz_view.zoom(2)
    assert not window.tikz_view.fitted
    window.fit_views()
    assert window.tikz_view.fitted
    window.tikz_view.show_message("hello")
    assert window.tikz_view.text() == "hello" and window.tikz_view.image.isNull()


def test_views_stay_sharp(app, window):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage

    view = window.tikz_view
    assert view.pixmap.transformationMode() == Qt.TransformationMode.SmoothTransformation
    view.resize(400, 300)
    view.show_image(QImage(200, 100, QImage.Format.Format_RGB32))
    asked = []
    view.wants.connect(asked.append)
    view.zoom(4)
    assert wait(app, lambda: asked, 3) and asked[-1] > 200
    # Una imagen más nítida del mismo dibujo: la escena no cambia de tamaño, ni la marca de lugar
    view.set_mark((0.5, 0.5, 1, 1))
    view.show_image(QImage(800, 400, QImage.Format.Format_RGB32), same=True)
    assert view.scene().sceneRect().width() == 200 and view.pixmap.scale() == 0.25
    assert view.mark.rect().x() == 100
    # Otro dibujo: otra escena
    view.show_image(QImage(300, 300, QImage.Format.Format_RGB32))
    assert view.scene().sceneRect().width() == 300


@pytest.mark.skipif(not shutil.which("lualatex"), reason="needs lualatex")
def test_preview_is_drawn_again_sharper(app, window):
    window.auto_preview = True
    window.load(SHOWCASE)
    converted(app, window)
    assert wait(app, lambda: not window.tikz_view.image.isNull(), 120)
    first = window.tikz_view.image.width()
    window.sharper_tikz(first * 3)
    assert wait(app, lambda: window.tikz_view.image.width() == first * 3, 60)


def test_the_settings_panel_is_never_cut(app, window):
    from PySide6.QtCore import Qt

    window.resize(1300, 800)
    window.show()
    app.processEvents()
    main = window.stack.widget(0)
    scroll = main.widget(0)
    assert scroll.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    # Arrastrado hasta el borde: el panel se queda en lo que necesita, con todo a la vista
    main.setSizes([10, 1290])
    app.processEvents()
    assert scroll.width() >= scroll.minimumWidth() > 0
    assert window.panel.width() >= window.panel.minimumSizeHint().width()
    assert not main.isCollapsible(0)


def test_the_drawings_stay_when_the_window_is_rebuilt(app, window):
    from PySide6.QtGui import QImage

    window.load(SHOWCASE)
    converted(app, window)
    picture = QImage(300, 200, QImage.Format.Format_RGB32)
    window.on_svg_drawn(window.svg_number, picture, "Inkscape")
    window.tikz_shown = QImage(310, 200, QImage.Format.Format_RGB32)
    # Otro conjunto de ajustes, otra lengua: la ventana se rehace, y los dibujos siguen ahí
    window.use_preset("")
    assert window.svg_view.image.width() == 300 and "Inkscape" in window.svg_title.text()
    assert window.tikz_view.image.width() == 310
    window.set_language("es")
    assert window.svg_view.image.width() == 300 and "Inkscape" in window.svg_title.text()
    window.set_language("en")


def test_sections_open_and_close(app, window):
    from py_svg2tikz import settings
    from py_svg2tikz.gui import options as opt

    # La primera vez, todas cerradas
    assert set(window.sections) == {title for title, _ in opt.GROUPS}
    assert not any(s.is_open() for s in window.sections.values())
    assert window.sections["Transformations"].body.isHidden()
    # Se abren dos y se cierra una de ellas: queda guardado, y la ventana rehecha (o una nueva) lo respeta
    window.sections["Transformations"].set_open(True)
    window.sections["Colours"].set_open(True)
    window.sections["Colours"].set_open(False)
    assert "Transformations" not in settings.gui()["closed"] and "Colours" in settings.gui()["closed"]
    window.set_language("es")
    assert window.sections["Transformations"].is_open() and not window.sections["Colours"].is_open()
    window.set_language("en")
    from py_svg2tikz.gui.window import Window

    other = Window()
    assert [t for t, s in other.sections.items() if s.is_open()] == ["Transformations"]
    other.close()


def test_no_gaps_between_sections(app, window):
    """Opened sections sit right under the previous ones (rows whose height depended on the width made the
    scroll area measure the panel wrong, and the rest showed as gaps)."""
    window.resize(1300, 700)
    window.show()
    for title in ("Shapes and styles", "Text"):
        window.sections[title].set_open(True)
    for _ in range(10):
        app.processEvents()
    assert not window.panel.hasHeightForWidth()
    secs = list(window.sections.values())
    for a, b in zip(secs, secs[1:]):
        assert b.y() - (a.y() + a.height()) <= 12


def test_one_window_two_directions(app, window):
    from py_svg2tikz import settings

    # Cambiar de dirección cambia lo que la ventana muestra, sin abrir otra
    assert window.mode == "svg2tikz" and window.stack.currentIndex() == 0
    assert window.engine_box.isVisibleTo(window) or not window.isVisible()
    window.switch_mode()
    assert window.mode == "tikz2svg" and window.stack.currentWidget() is window.reverse
    assert not window.a_save.isEnabled() and window.a_open.isEnabled() and window.a_reverse.isChecked()
    assert window.mode_box.currentData() == "tikz2svg" and settings.gui()["mode"] == "tikz2svg"
    # Rehecha (otra lengua), el panel de TikZ conserva su código
    window.reverse.editor.setPlainText("\\draw (0,0) -- (1,1);")
    window.set_language("es")
    assert window.mode == "tikz2svg" and window.reverse.editor.toPlainText() == "\\draw (0,0) -- (1,1);"
    window.set_language("en")
    window.mode_box.setCurrentIndex(window.mode_box.findData("svg2tikz"))
    assert window.mode == "svg2tikz" and window.a_save.isEnabled()
