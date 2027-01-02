"""Los valores propios y los conjuntos de ajustes: olvidar los guardados sin tocar los de la ventana, los conjuntos
del programa (todos válidos), guardar, usar, encadenar y borrar los del usuario, en la línea de comandos. Con una
carpeta de configuración propia: nunca la del usuario."""

import pytest
from conftest import svg

from py_svg2tikz import settings
from py_svg2tikz.cli import load_config, main, parser


@pytest.fixture(autouse=True)
def own_config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))


@pytest.fixture
def drawing(tmp_path):
    p = tmp_path / "a.svg"
    p.write_bytes(svg('<rect width="10" height="10" fill="red"/>'))
    return str(p)


def test_builtin_presets_are_valid():
    found = settings.presets()
    assert {"compact", "faithful", "print-cmyk", "grayscale", "document-fonts"} <= set(found)
    for name, (path, builtin) in found.items():
        assert builtin and settings.preset_description(path)
        assert load_config(parser(), path)


def test_reset_defaults_keeps_the_window_table():
    settings.write({"unit": "mm"}, {"interface": "es"})
    assert settings.reset_defaults()
    assert settings.read() == {"gui": {"interface": "es"}}
    assert not settings.reset_defaults()
    settings.write({"unit": "mm"}, {})
    assert settings.reset_defaults() and not settings.path().exists()


def test_save_use_and_delete(drawing, capsys):
    assert main(["--save-preset", "mine", "--unit", "mm", "--color-filter", "invert", "--jobs", "2"]) == 0
    text = (settings.presets_dir() / "mine.toml").read_text()
    assert 'unit = "mm"' in text and 'color-filter = "invert"' in text and "jobs" not in text
    capsys.readouterr()
    assert main([drawing, "--preset", "mine", "--no-header"]) == 0
    out = capsys.readouterr().out
    assert "x=1mm" in out and "\\fill[cyan]" in out
    # La línea de comandos va sobre el conjunto
    main([drawing, "--preset", "mine", "--unit", "pt", "--no-header"])
    assert "x=1pt" in capsys.readouterr().out
    main(["--list-presets"])
    listing = capsys.readouterr().out
    assert "mine\t(" in listing and "compact\t(built in)" in listing
    assert main(["--delete-preset", "mine"]) == 0 and "mine" not in settings.presets()


def test_a_preset_takes_the_place_of_the_saved_defaults(drawing, capsys):
    settings.write({"unit": "in", "no-header": True}, {})
    main([drawing])
    assert "x=1in" in capsys.readouterr().out
    main([drawing, "--preset", "print-cmyk"])
    out = capsys.readouterr().out
    assert "x=1in" not in out and out.startswith("% Converted")
    # Varios, uno tras otro
    main([drawing, "--preset", "compact", "--preset", "grayscale", "--no-header"])
    out = capsys.readouterr().out
    assert "\\fill[" in out and "{gray}" in out or "gray" in out


def test_bad_uses(drawing, capsys):
    assert main(["--delete-preset", "compact"]) == 2
    assert "cannot be deleted" in capsys.readouterr().err
    assert main([drawing, "--preset", "nothing"]) == 2
    assert "no preset called" in capsys.readouterr().err
    assert main(["--save-preset", "bad/name"]) == 2
    assert main([]) == 2
    assert main(["--reset-defaults"]) == 0


def test_preset_from_a_file(tmp_path, drawing, capsys):
    f = tmp_path / "team.toml"
    f.write_text('unit = "bp"\n')
    assert main([drawing, "--preset", str(f), "--no-header"]) == 0
    assert "x=1bp" in capsys.readouterr().out
