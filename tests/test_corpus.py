"""Los SVG de prueba (los de svg2tikz de xyz2tex, en data/svg2tikz/, y data/showcase.svg): todos se convierten con
cada nivel de --simplify y, si lualatex está instalado, el resultado compila. Las compilaciones van a la vez."""

import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from conftest import ROOT

from py_svg2tikz import convert
from py_svg2tikz.cli import ImageWriter
from py_svg2tikz.document import read_file
from py_svg2tikz.options import Options

DATA = ROOT / "tests" / "data"
# (con los ejemplos de examples/, que están hechos para ser difíciles)
FILES = sorted(DATA.rglob("*.svg")) + sorted((ROOT / "examples").glob("*.svg"))


def test_there_is_a_corpus():
    assert len(FILES) > 25


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
@pytest.mark.parametrize("level", ["none", "medium", "extreme"])
def test_converts(path, level, tmp_path):
    code, _ = convert(read_file(path), Options(simplify=level, standalone=True), str(path),
                      ImageWriter(tmp_path, path.stem, tmp_path))
    assert code.count("\\begin{tikzpicture}") == 1 and code.rstrip().endswith("\\end{document}")


@pytest.mark.skipif(not shutil.which("lualatex"), reason="needs lualatex")
@pytest.mark.parametrize("options", [{}, {"simplify": "high", "text": "ignore", "unit": "mm"},
                                     {"styles": False, "colors": "inline", "pics": False},
                                     {"color_model": "cmyk", "color_filter": "sepia", "mirror": "horizontal",
                                      "rotate": 30, "colors": "smart"},
                                     {"color_model": "gray", "colors": "inline", "skew_x": 15, "hue": 90}],
                         ids=["default", "high", "plain", "cmyk-turned", "gray-skewed"])
def test_compiles(options):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)

        def build(path: Path):
            folder = tmp / path.stem
            folder.mkdir()
            code, _ = convert(read_file(path), Options(standalone=True, **options), str(path),
                              ImageWriter(folder, path.stem, folder))
            (folder / "doc.tex").write_text(code, encoding="utf-8")
            done = subprocess.run(["lualatex", "-interaction=nonstopmode", "-halt-on-error", "doc.tex"],
                                  cwd=folder, capture_output=True, text=True, errors="replace", timeout=300)
            return path.name, done.returncode, done.stdout[-1500:]

        with ThreadPoolExecutor() as pool:
            failed = [r for r in pool.map(build, FILES) if r[1] != 0]
        assert not failed, "\n\n".join(f"{n}:\n{log}" for n, _, log in failed)
