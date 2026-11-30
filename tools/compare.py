#!/usr/bin/env python3
"""Compara a ojo: dibuja un SVG con Inkscape y su TikZ con LaTeX, y pone las dos imágenes lado a lado.

    uv run python tools/compare.py DIBUJO.svg [-o SALIDA.png] [--engine lualatex] [-- OPCIONES DE py-svg2tikz]

A la izquierda, el SVG (Inkscape, que se busca en ~/AppImages/inkscape.appimage o como inkscape); a la derecha, el
PDF de LaTeX pasado a PNG con pdftoppm; las junta ImageMagick (magick). Con docs/img/showcase.png así se hizo la
imagen del README: tools/compare.py tests/data/showcase.svg -o docs/img/showcase.png.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))


def inkscape() -> str | None:
    appimage = Path.home() / "AppImages" / "inkscape.appimage"
    return str(appimage) if appimage.is_file() else shutil.which("inkscape")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tools/compare.py",
                                 description="Render an SVG with Inkscape and its TikZ with LaTeX, side by side.")
    ap.add_argument("svg")
    ap.add_argument("-o", "--output", help="the PNG to write (default: NAME-compare.png here)")
    ap.add_argument("--engine", default="lualatex")
    ap.add_argument("--width", type=int, default=700, help="width of each half, in pixels")
    # Lo que sigue a -- es para py-svg2tikz
    argv = list(sys.argv[1:] if argv is None else argv)
    extra = argv[argv.index("--") + 1:] if "--" in argv else []
    argv = argv[:argv.index("--")] if "--" in argv else argv
    args = ap.parse_args(argv)
    missing = [t for t, f in (("inkscape", inkscape()), (args.engine, shutil.which(args.engine)),
                              ("pdftoppm", shutil.which("pdftoppm")), ("magick", shutil.which("magick"))) if not f]
    if missing:
        print(f"compare.py: not found: {', '.join(missing)}", file=sys.stderr)
        return 1
    from py_svg2tikz.cli import main as convert

    svg = Path(args.svg).resolve()
    out = Path(args.output or f"{svg.stem}-compare.png").resolve()
    options = extra
    with tempfile.TemporaryDirectory(prefix="compare-") as tmp:
        t = Path(tmp)
        subprocess.run([inkscape(), str(svg), "--export-type=png", f"--export-filename={t / 'svg.png'}",
                        f"--export-width={args.width}", "--export-background=white",
                        "--export-background-opacity=1"], capture_output=True, check=True)
        if convert([str(svg), "-s", "-q", "--bbox", "canvas", "-o", str(t / "doc.tex"), *options]) != 0:
            return 1
        done = subprocess.run([args.engine, "-interaction=nonstopmode", "-halt-on-error", "doc.tex"], cwd=t,
                              capture_output=True, text=True, errors="replace")
        if done.returncode != 0:
            print(done.stdout[-2000:], file=sys.stderr)
            return 1
        subprocess.run(["pdftoppm", "-png", "-singlefile", "-scale-to-x", str(args.width), "-scale-to-y", "-1",
                        "doc.pdf", "tikz"], cwd=t, check=True)
        subprocess.run(["magick", "svg.png", "tikz.png", "-background", "white", "-gravity", "north",
                        "-splice", "0x0", "+append", str(out)], cwd=t, check=True)
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
