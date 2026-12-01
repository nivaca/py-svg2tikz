#!/usr/bin/env python3
"""Hace los ejemplos de los manuales (docs/MANUAL_en.tex, docs/MANUAL_es.tex) y, si se pide, los manuales mismos:

    uv run python tools/manual_examples.py [--pictures] [--build] [--check]

Cada ejemplo es un SVG de docs/manual/; de él salen NOMBRE.tikz (el TikZ que da py-svg2tikz, que el manual muestra
como código y dibuja con \\input) y, con --pictures, NOMBRE-svg.png (el SVG dibujado por Inkscape, para ponerlo al
lado). Así los ejemplos del manual son siempre lo que el programa hace. simplify-table.tex tiene el tamaño del código
de un ejemplo en cada nivel de --simplify. --build compila los dos manuales con pdfLaTeX (latexmk y makeindex, con
docs/latexmkrc); --check solo dice si los ejemplos están al día (lo usan las pruebas).
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
DOCS = ROOT / "docs"
HERE = DOCS / "manual"
# Las opciones de cada ejemplo (además de --no-header y --wrap 66; --keep-canvas da al TikZ el marco del SVG, como en la imagen de Inkscape)
EXAMPLES = {
    "shapes": ["--keep-canvas"],
    "styles": ["--keep-canvas"],
    "text": ["--keep-canvas"],
    "arrows": ["--keep-canvas"],
    "gradients": ["--keep-canvas"],
    "fading": ["--keep-canvas"],
    "simplify": ["--keep-canvas", "--simplify", "high"],
    # (un ejemplo hecho con el SVG de otro: NOMBRE=SVG)
    "transformed=shapes": ["--keep-canvas", "--rotate", "15", "--mirror", "horizontal", "--color-filter", "sepia"],
    "cmyk=styles": ["--keep-canvas", "--color-model", "cmyk", "--hue", "180"],
    "patterns": ["--keep-canvas"],
    "masks": ["--keep-canvas"],
    "markers": ["--keep-canvas"],
    "filters": ["--keep-canvas"],
    "textpath": ["--keep-canvas"],
    # (las deformaciones: el mismo SVG, deformado; sin --keep-canvas, el dibujo deformado entero)
    "perspective=grid": ["--perspective", "0.4"],
    "wave=grid": ["--wave", "0.06,0.5"],
    "bulge=grid": ["--bulge", "0.6"],
}


def svg_of(name: str) -> tuple[str, str]:
    """(the example's name, the name of its SVG)."""
    return tuple(name.split("=", 1)) if "=" in name else (name, name)
LEVELS = ("none", "low", "medium", "high", "extreme")


def tikz(name: str, extra: list[str]) -> str:
    """The TikZ of an example, as the command line gives it."""
    from py_svg2tikz.cli import main

    name, svg = svg_of(name)
    out = HERE / f".{name}.tmp"
    if main([str(HERE / f"{svg}.svg"), "-q", "--no-config", "--no-header", "--wrap", "66", "-o", str(out),
             *extra]) != 0:
        raise SystemExit(f"manual_examples.py: {name}.svg did not convert")
    text = out.read_text(encoding="utf-8")
    out.unlink()
    return text


def table() -> str:
    """The size of simplify.svg's code at each level: lines, characters and coordinates."""
    import re

    rows = []
    for level in LEVELS:
        code = tikz("simplify", ["--simplify", level])
        coords = len(re.findall(r"\(-?[\d.]+,-?[\d.]+\)", code))
        rows.append(f"\\texttt{{{level}}} & {len(code.splitlines())} & {len(code)} & {coords} \\\\")
    # Una macro con las filas: un \\input dentro de la tabla rompería \\bottomrule
    return "\\def\\simplifyrows{%\n" + "\n".join(rows) + "}\n"


def made() -> dict[Path, str]:
    out = {HERE / f"{svg_of(name)[0]}.tikz": tikz(name, extra) for name, extra in EXAMPLES.items()}
    out[HERE / "simplify-table.tex"] = table()
    return out


def pictures():
    appimage = Path.home() / "AppImages" / "inkscape.appimage"
    inkscape = str(appimage) if appimage.is_file() else shutil.which("inkscape")
    if not inkscape:
        raise SystemExit("manual_examples.py: --pictures needs Inkscape")
    for full in EXAMPLES:
        name, svg = svg_of(full)
        subprocess.run([inkscape, str(HERE / f"{svg}.svg"), "--export-type=png",
                        f"--export-filename={HERE / f'{name}-svg.png'}", "--export-dpi=300",
                        "--export-background=white", "--export-background-opacity=1"], capture_output=True,
                       check=True)
        print(f"Wrote docs/manual/{name}-svg.png")


def build():
    for lang in ("en", "es"):
        done = subprocess.run(["latexmk", "-r", "latexmkrc", f"MANUAL_{lang}.tex"], cwd=DOCS)
        if done.returncode != 0:
            raise SystemExit(f"manual_examples.py: MANUAL_{lang}.tex did not compile (see docs/MANUAL_{lang}.log)")
        print(f"Built docs/MANUAL_{lang}.pdf")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tools/manual_examples.py", description="Make the manuals' examples.")
    ap.add_argument("--pictures", action="store_true", help="also draw each SVG with Inkscape")
    ap.add_argument("--build", action="store_true", help="also compile both manuals (pdfLaTeX)")
    ap.add_argument("--check", action="store_true", help="only say whether the examples are up to date")
    args = ap.parse_args(argv)
    files = made()
    if args.check:
        stale = [p.name for p, text in files.items() if not p.is_file() or p.read_text(encoding="utf-8") != text]
        print("up to date" if not stale else f"out of date: {', '.join(stale)} (run tools/manual_examples.py)")
        return 1 if stale else 0
    for path, text in files.items():
        path.write_text(text, encoding="utf-8")
        print(f"Wrote {path.relative_to(ROOT)}")
    if args.pictures:
        pictures()
    if args.build:
        build()
    return 0


if __name__ == "__main__":
    sys.exit(main())
