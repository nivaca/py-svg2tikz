"""Los programas de fuera: dónde se buscan (la ruta fijada, el PATH, las carpetas de TeX Live, el PATH de los
intérpretes de órdenes), la tabla [programs] del archivo de configuración y la ventana de Ajustes > Programas. Con una
carpeta de configuración propia: nunca la del usuario."""

import os
import stat
import sys

import pytest
from conftest import ROOT


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    return tmp_path


def fake_program(folder, name, text="#!/bin/sh\necho ok\n"):
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / name
    p.write_text(text)
    p.chmod(p.stat().st_mode | stat.S_IXUSR)
    return p


def test_a_path_set_wins_and_a_wrong_one_is_said(home, monkeypatch):
    from py_svg2tikz import programs

    tex = fake_program(home / "tex" / "bin", "lualatex")
    monkeypatch.setenv("PATH", "/nonexistent")
    assert programs.find("lualatex") is None
    assert "Settings > Programs" in programs.missing("lualatex")
    programs.save({"lualatex": str(tex), "nonsense": "x"})
    assert programs.chosen() == {"lualatex": str(tex)} and programs.find("lualatex") == str(tex)
    programs.save({"lualatex": str(home / "nowhere")})
    assert programs.find("lualatex") is None and "is not at" in programs.missing("lualatex")


def test_the_programs_table_doesnt_disturb_the_options(home, capsys):
    from py_svg2tikz import programs, settings
    from py_svg2tikz.cli import main

    settings.write({"unit": "mm"}, {"interface": "es"})
    programs.save({"inkscape": "/opt/inkscape"})
    data = settings.read()
    assert data["unit"] == "mm" and data["gui"]["interface"] == "es" and data["programs"]["inkscape"] == "/opt/inkscape"
    # La línea de comandos no la toma por una opción, y olvidar los valores propios la conserva
    svg = home / "a.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"><rect width="5" height="5"/></svg>')
    assert main([str(svg), "--no-header", "-q"]) == 0 and "x=1mm" in capsys.readouterr().out
    assert settings.reset_defaults() and "unit" not in settings.read()
    assert settings.read()["programs"] == {"inkscape": "/opt/inkscape"}


def test_the_search_widens(home, monkeypatch):
    from py_svg2tikz import searchpath

    tex = home / "texlive" / "2099" / "bin" / "x86_64-linux"
    fake_program(tex, "lualatex")
    monkeypatch.setattr(searchpath, "KNOWN", (str(home / "texlive" / "*" / "bin" / "*"),))
    monkeypatch.setenv("PATH", "/usr/bin")
    assert searchpath.add(searchpath.known()) == [str(tex)]
    assert os.environ["PATH"] == f"/usr/bin{os.pathsep}{tex}"
    assert searchpath.add([str(tex), "/no/such/folder"]) == []


def test_a_shell_is_asked_for_its_path(home, monkeypatch):
    from py_svg2tikz import searchpath

    extra = home / "from-shell"
    extra.mkdir()
    # Un intérprete de mentira que saluda y luego da su PATH entre las marcas
    shell = fake_program(home / "bin", "bash", "#!/bin/sh\necho hello\nprintf '\\n%s%s%s\\n' '@@PATH@@' '/usr/bin:"
                         + str(extra) + "' '@@PATH@@'\n")
    assert searchpath.ask(str(shell)) == ["/usr/bin", str(extra)]
    monkeypatch.setattr(searchpath, "_shells", lambda: [str(shell)])
    monkeypatch.setenv("PATH", "/usr/bin")
    assert searchpath.refresh() == [str(extra)] and str(extra) in searchpath.saved()


def test_the_programs_dialog(home, monkeypatch):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    from py_svg2tikz import programs
    from py_svg2tikz.gui.programs_dialog import ProgramsDialog

    tex = fake_program(home / "tex", "lualatex")
    dialog = ProgramsDialog()
    assert set(dialog.edits) == set(programs.PROGRAMS)
    dialog.edits["lualatex"].setText(str(tex))
    dialog.accept()
    assert programs.chosen() == {"lualatex": str(tex)}
    # (borrado aquí, mientras la aplicación existe: borrado al salir, después de ella, Qt a veces se cae)
    import shiboken6

    shiboken6.delete(dialog)
    app.processEvents()


def test_visual_prefers_inkscape(monkeypatch, tmp_path):
    """La línea de base de tests/test_visual.py se midió con Inkscape: es el que se elige, y rsvg-convert solo
    sin él (y entonces la comparación se salta)."""
    sys.path.insert(0, str(ROOT / "tools"))
    import visual

    monkeypatch.setattr(visual, "real_home", lambda: tmp_path)          # (sin la AppImage)
    which = {"inkscape": "/usr/bin/inkscape", "rsvg-convert": "/usr/bin/rsvg-convert"}
    monkeypatch.setattr(visual.shutil, "which", which.get)
    assert visual.renderer() == ["/usr/bin/inkscape"]
    assert visual.is_reference(visual.renderer())
    del which["inkscape"]
    assert visual.renderer() == ["rsvg-convert"]
    assert not visual.is_reference(visual.renderer())
    del which["rsvg-convert"]
    assert visual.renderer() is None and not visual.is_reference(None)
