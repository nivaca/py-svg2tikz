"""La línea de órdenes: salida estándar, -o, -d, --code-only, --check, avisos, errores y la entrada estándar."""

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
    assert capsys.readouterr().out == "\\fill[fill={rgb,255:red,255;green,0;blue,0}] (0,2.381) rectangle (0.265,2.646);\n"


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
