"""La línea de comandos: salida estándar, -o, -d, --code-only, --check, avisos, errores y la entrada estándar."""

import io
import shutil
import subprocess
import sys

import pytest
from conftest import ROOT, svg

from py_svg2tikz import __version__
from py_svg2tikz.cli import main


def write(tmp_path, name="a.svg", body='<rect width="10" height="10" fill="red"/>'):
    p = tmp_path / name
    p.write_bytes(svg(body))
    return p


def test_stdout(tmp_path, capsys):
    assert main([str(write(tmp_path))]) == 0
    out = capsys.readouterr().out
    assert out.startswith("% Converted from a.svg by py-svg2tikz") and "\\fill[red]" in out


def test_output_file_and_dir(tmp_path):
    a, b = write(tmp_path), write(tmp_path, "b.svg")
    assert main([str(a), "-o", str(tmp_path / "x.tex")]) == 0
    assert "\\begin{tikzpicture}" in (tmp_path / "x.tex").read_text()
    assert main([str(a), str(b), "-d", str(tmp_path / "out"), "-q"]) == 0
    assert (tmp_path / "out" / "a.tex").is_file() and (tmp_path / "out" / "b.tex").is_file()
    assert main([str(a), str(b), "-o", "x.tex"]) == 2


def test_code_only(tmp_path, capsys):
    main([str(write(tmp_path)), "--code-only"])
    assert capsys.readouterr().out == "\\fill[fill={rgb,255:red,255;green,0;blue,0}] (0,0) rectangle (0.265,0.265);\n"


def test_warnings_and_errors(tmp_path, capsys):
    p = write(tmp_path, body='<rect width="5" height="5" filter="url(#x)"/>')
    main([str(p)])
    assert "warning: filters" in capsys.readouterr().err
    main([str(p), "-q"])
    assert capsys.readouterr().err == ""
    bad = tmp_path / "bad.svg"
    bad.write_text("<svg")
    assert main([str(bad)]) == 1
    assert main([str(tmp_path / "missing.svg")]) == 1
    assert main([str(p), "--width", "8 furlongs"]) == 2


def test_svgz_and_stdin(tmp_path, monkeypatch, capsys):
    import gzip

    z = tmp_path / "z.svgz"
    z.write_bytes(gzip.compress(svg('<circle r="5" cx="5" cy="5"/>')))
    main([str(z)])
    assert "circle[radius" in capsys.readouterr().out
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(svg('<rect width="1" height="1"/>'))))
    main(["-"])
    assert "rectangle" in capsys.readouterr().out


def test_embedded_image_written_beside(tmp_path):
    import base64

    png = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4"
           b"\x89\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99=\x1d\x00\x00\x00\x00IEND"
           b"\xaeB`\x82")
    body = f'<image x="0" y="0" width="20" height="20" href="data:image/png;base64,{base64.b64encode(png).decode()}"/>'
    p = write(tmp_path, body=body)
    out = tmp_path / "fig" / "pic.tex"
    assert main([str(p), "-o", str(out)]) == 0
    assert (tmp_path / "fig" / "pic-image1.png").read_bytes() == png
    assert "\\includegraphics[width=0.529cm, height=0.529cm]{pic-image1.png}" in out.read_text()


@pytest.mark.skipif(not shutil.which("lualatex"), reason="needs lualatex")
def test_check(tmp_path, capsys):
    assert main([str(write(tmp_path)), "--check", "-o", str(tmp_path / "o.tex")]) == 0
    assert "lualatex: OK" in capsys.readouterr().err
    p = write(tmp_path, "t.svg", '<text x="1" y="9">\\undefinedmacro</text>')
    assert main([str(p), "--check", "--texmode", "raw", "-o", str(tmp_path / "t.tex")]) == 3
    assert "Undefined control sequence" in capsys.readouterr().err


def test_version_and_module():
    done = subprocess.run([sys.executable, "-m", "py_svg2tikz", "--version"], capture_output=True, text=True,
                          env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"})
    assert done.stdout.strip() == f"py-svg2tikz {__version__}"


def test_output_dir_keeps_inputs_of_the_same_name(tmp_path):
    for d in ("16", "32"):
        (tmp_path / d).mkdir()
        write(tmp_path / d, "icon.svg")
    out = tmp_path / "out"
    assert main([str(tmp_path / "16" / "icon.svg"), str(tmp_path / "32" / "icon.svg"), "-d", str(out), "-q"]) == 0
    assert sorted(p.name for p in out.iterdir()) == ["16_icon.tex", "32_icon.tex"]


def test_parallel_jobs_keep_the_order(tmp_path, capsys):
    files = [str(write(tmp_path, f"f{i}.svg")) for i in range(6)]
    assert main(files + ["-j", "3", "-d", str(tmp_path / "o")]) == 0
    err = capsys.readouterr().err.splitlines()
    assert [line.split(" -> ")[0] for line in err] == files


def test_config_file(tmp_path, capsys, monkeypatch):
    conf = tmp_path / "c.toml"
    conf.write_text('unit = "mm"\nno-header = true\nprecision = "auto"\nsimplify = "low"\n')
    p = write(tmp_path)
    assert main([str(p), "--config", str(conf)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("\\begin{tikzpicture}[x=1mm, y=1mm]")
    # La línea de comandos manda sobre el archivo
    main([str(p), "--config", str(conf), "-u", "pt"])
    assert "x=1pt" in capsys.readouterr().out
    # El de ~/.config, solo si existe; --no-config lo deja de lado
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    (tmp_path / "xdg" / "py-svg2tikz").mkdir(parents=True)
    (tmp_path / "xdg" / "py-svg2tikz" / "config.toml").write_text('unit = "in"\n')
    main([str(p)])
    assert "x=1in" in capsys.readouterr().out
    main([str(p), "--no-config"])
    assert "x=1in" not in capsys.readouterr().out


def test_bad_config(tmp_path, capsys):
    conf = tmp_path / "c.toml"
    p = write(tmp_path)
    for text, said in (('colour = "red"', "unknown option"), ('unit = "furlong"', "must be one of"),
                       ("no-styles = 3", "true or false"), ("unit = ", "c.toml")):
        conf.write_text(text)
        assert main([str(p), "--config", str(conf)]) == 2
        assert said in capsys.readouterr().err


def test_keep_canvas(tmp_path, capsys):
    p = write(tmp_path, body='<rect x="50" y="50" width="10" height="10"/>')
    main([str(p), "--no-header"])
    assert "(0,0) rectangle (0.265,0.265)" in capsys.readouterr().out
    main([str(p), "--no-header", "--keep-canvas"])
    out = capsys.readouterr().out
    assert "\\useasboundingbox (0,0) rectangle (2.646,2.646);" in out and "(1.323,1.058)" in out


def test_replace_color_in_config_and_command_line(tmp_path, capsys):
    p = write(tmp_path)
    conf = tmp_path / "c.toml"
    conf.write_text('replace-color = ["red=navy"]\ncolor-model = "RGB"\n')
    assert main([str(p), "--config", str(conf), "--no-header"]) == 0
    assert "\\fill[navy]" in capsys.readouterr().out
    assert main([str(p), "--no-config", "--no-header", "--replace-color", "red=#123456", "--color-model", "RGB"]) == 0
    assert "\\definecolor{c123456}{RGB}{18,52,86}" in capsys.readouterr().out
