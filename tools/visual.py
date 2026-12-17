#!/usr/bin/env python3
"""Compara a máquina un SVG con su TikZ: los dibuja a los dos del mismo tamaño y mide cuánto difieren.

    uv run python tools/visual.py [ARCHIVO.svg ...] [-- OPCIONES DE py-svg2tikz]
    uv run python tools/visual.py --baseline

Sin archivos, mide todos los de examples/ y tests/data/. El SVG lo dibuja Inkscape (o, sin él, rsvg-convert); el TikZ, LuaLaTeX
(un documento standalone sin borde, con el lienzo del SVG, así que las dos imágenes tienen el mismo encuadre). El
texto se quita de los dos antes (las letras de LaTeX no son las del SVG, y eso no es un error). Las dos imágenes se
suavizan un poco (el suavizado de bordes de cada programa es distinto) y se mide la diferencia como un número entre
0 (iguales) y 1: la raíz del error cuadrático medio de ImageMagick. --baseline mide todos los casos (cada dibujo tal
cual, y algunos con simplificación o transformaciones) y guarda los valores en tests/data/visual-baseline.toml;
tests/test_visual.py falla cuando uno empeora.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
WIDTH = 360  # píxeles: basta para ver formas, y es rápido
TEXT = {"text", "flowRoot"}


def real_home() -> Path:
    """The user's home folder, from the account (the test runner gives each test a $HOME of its own)."""
    import os
    import pwd

    try:
        return Path(pwd.getpwuid(os.getuid()).pw_dir)
    except (KeyError, ImportError):
        return Path.home()


def renderer() -> list[str] | None:
    """The command that draws an SVG to PNG (before the file name), or None: Inkscape, the reference of
    tests/data/visual-baseline.toml, and rsvg-convert only when there is no Inkscape."""
    # Inkscape primero: con él se midió la línea de base, y sigue SVG 2 (el width y el height de un <symbol>,
    # que rsvg-convert 2.63 no respeta: symbol_and_use.svg salía con círculos cinco veces más grandes)
    # (la AppImage antes que un inkscape del PATH, que puede ser un guion que busca la AppImage por $HOME)
    appimage = real_home() / "AppImages" / "inkscape.appimage"
    inkscape = str(appimage) if appimage.is_file() else shutil.which("inkscape")
    if inkscape:
        return [inkscape]
    return ["rsvg-convert"] if shutil.which("rsvg-convert") else None


def is_reference(command: list[str] | None) -> bool:
    """Whether COMMAND is the program the baseline was measured with (Inkscape): another one draws some SVGs
    otherwise, and its scores can't be compared with the baseline."""
    return bool(command) and "inkscape" in Path(command[0]).name.lower()


def available() -> bool:
    return bool(renderer() and shutil.which("lualatex") and shutil.which("pdftoppm") and shutil.which("magick"))


def without_text(svg: Path, out: Path) -> Path:
    """A copy of SVG without its text elements (and with the images it refers to by absolute paths, since the
    copy is elsewhere)."""
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    tree = ET.parse(svg)
    for el in tree.iter():
        for attr in ("href", "{http://www.w3.org/1999/xlink}href"):
            ref = el.get(attr)
            if ref and not ref.startswith(("#", "data:", "/")) and "://" not in ref:
                el.set(attr, str((svg.parent / ref).resolve()))
    for parent in tree.iter():
        for child in list(parent):
            tag = child.tag.rsplit("}", 1)[-1] if isinstance(child.tag, str) else ""
            if tag in TEXT:
                parent.remove(child)
    tree.write(out, encoding="utf-8", xml_declaration=True)
    return out


CACHE = ROOT / "build" / "visual-cache"


def draw_svg(svg: Path, png: Path) -> bool:
    """The SVG drawn to PNG, from the cache when the same SVG was drawn before by the same program (only the TikZ
    side changes with the code: the SVG side is the slow one)."""
    import hashlib

    command = renderer()
    if command is None:
        return False
    digest = hashlib.sha256(svg.read_bytes() + f"{command[0]}|{WIDTH}".encode()).hexdigest()
    cached = CACHE / f"{digest}.png"
    if cached.is_file():
        shutil.copyfile(cached, png)
        return True
    if not _draw_svg(svg, png, command):
        return False
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = cached.with_suffix(f".{os.getpid()}.tmp")
    shutil.copyfile(png, tmp)
    tmp.replace(cached)
    return True


def _draw_svg(svg: Path, png: Path, command: list[str]) -> bool:
    if Path(command[0]).name == "rsvg-convert":
        args = command + ["-w", str(WIDTH), "-b", "white", "-o", str(png), str(svg)]
    else:
        args = command + [str(svg), "--export-type=png", f"--export-filename={png}", f"--export-width={WIDTH}",
                          "--export-background=white", "--export-background-opacity=1"]
    return subprocess.run(args, capture_output=True, timeout=300).returncode == 0 and png.is_file()


def draw_tikz(svg: Path, png: Path, options: list[str], work: Path) -> bool:
    from py_svg2tikz.cli import main

    tex = work / "doc.tex"
    if main([str(svg), "--no-config", "-q", "-o", str(tex), "--keep-canvas", "--text", "ignore",
             *options]) != 0:
        return False
    body = tex.read_text(encoding="utf-8")
    doc = ("\\documentclass[tikz,border=0pt]{standalone}\n"
           "\\usetikzlibrary{arrows.meta,bending,fadings,patterns,patterns.meta,decorations.markings,"
           "decorations.text,shadows,shadows.blur}\n\\begin{document}\n" + body + "\\end{document}\n")
    tex.write_text(doc, encoding="utf-8")
    done = subprocess.run(["lualatex", "-interaction=nonstopmode", "-halt-on-error", "doc.tex"], cwd=work,
                          capture_output=True, timeout=300)
    if done.returncode != 0:
        return False
    return subprocess.run(["pdftoppm", "-png", "-singlefile", "-scale-to-x", str(WIDTH), "-scale-to-y", "-1",
                           "doc.pdf", str(png.with_suffix(""))], cwd=work, capture_output=True).returncode == 0


def score(svg: Path, options: list[str] | None = None) -> float | None:
    """How much the SVG and its TikZ differ (0: the same), or None if one of them could not be drawn. (A second
    try when the first fails: several Inkscapes starting at once sometimes fail.)"""
    for _ in range(2):
        value = _score(svg, options)
        if value is not None:
            return value
    return None


def _score(svg: Path, options: list[str] | None) -> float | None:
    with tempfile.TemporaryDirectory(prefix="visual-") as tmp:
        work = Path(tmp)
        plain = without_text(svg, work / "plain.svg")
        a, b = work / "svg.png", work / "tikz.png"
        if not draw_svg(plain, a) or not draw_tikz(plain, b, options or [], work):
            return None
        # Las dos del mismo tamaño (el de la del SVG), suavizadas, y la diferencia
        size = subprocess.run(["magick", "identify", "-format", "%wx%h", str(a)], capture_output=True,
                              text=True).stdout.strip()
        for p in (a, b):
            subprocess.run(["magick", str(p), "-background", "white", "-flatten", "-resize", f"{size}!",
                            "-blur", "0x1.5", str(p)], check=True)
        done = subprocess.run(["magick", "compare", "-metric", "RMSE", str(a), str(b), "null:"],
                              capture_output=True, text=True)
        text = done.stderr.strip()
        # "1234.5 (0.0188)": el número entre paréntesis
        try:
            return float(text.split("(")[1].split(")")[0])
        except (IndexError, ValueError):
            return None


def corpus() -> list[Path]:
    return sorted((ROOT / "examples").glob("*.svg")) + sorted((ROOT / "tests" / "data").rglob("*.svg"))


# Lo que se mide además de cada dibujo tal cual: la simplificación y las transformaciones
VARIANTS = [
    ("examples/11-generative.svg", ["--simplify", "high"]),
    ("examples/12-traced.svg", ["--simplify", "high", "--despeckle", "1%"]),
    ("docs/manual/simplify.svg", ["--simplify", "medium"]),
    ("docs/manual/simplify.svg", ["--simplify", "extreme"]),
    ("tests/data/corners.svg", ["--simplify", "high"]),
    # (las transformaciones del dibujo no: su referencia sería otro dibujo)
    ("examples/10-compound.svg", ["--color-model", "cmyk"]),
]
BASELINE = ROOT / "tests" / "data" / "visual-baseline.toml"


def cases() -> list[tuple[str, list[str]]]:
    """(file relative to the project, options) of everything that is measured."""
    return [(str(p.relative_to(ROOT)), []) for p in corpus()] + VARIANTS


def key(name: str, options: list[str]) -> str:
    return " ".join([name, *options])


def limit(baseline: float) -> float:
    """The worst score accepted for a case whose baseline is BASELINE (the bugs fixed in 0.3.0 scored more)."""
    return baseline * 1.4 + 0.003


def measure(items) -> dict[str, float | None]:
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor() as pool:
        values = pool.map(score, [ROOT / n for n, _ in items], [o for _, o in items])
        return {key(n, o): v for (n, o), v in zip(items, values)}


def write_baseline() -> Path:
    found = measure(cases())
    lines = ["# The scores of tools/visual.py (0: the SVG and its TikZ draw alike), made by",
             "# `tools/visual.py --baseline`. tests/test_visual.py fails when one gets worse than",
             "# 1.4 times its value plus 0.003. Remake it when a change makes drawings better.", ""]
    lines += [f'"{k}" = {v:.4f}' for k, v in found.items() if v is not None]
    BASELINE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return BASELINE


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["--baseline"]:
        if not available():
            print("visual.py: needs rsvg-convert or Inkscape, lualatex, pdftoppm and ImageMagick", file=sys.stderr)
            return 1
        print(f"Wrote {write_baseline().relative_to(ROOT)}")
        return 0
    options = args[args.index("--") + 1:] if "--" in args else []
    files = [Path(a) for a in (args[:args.index("--")] if "--" in args else args)] or corpus()
    if not available():
        print("visual.py: needs rsvg-convert or Inkscape, lualatex, pdftoppm and ImageMagick", file=sys.stderr)
        return 1
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor() as pool:
        for path, value in zip(files, pool.map(score, files, [options] * len(files))):
            shown = "failed" if value is None else f"{value:.4f}"
            print(f"{shown:>8}  {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
