"""Los programas de fuera que py-svg2tikz usa (LaTeX, rsvg-convert, Inkscape, pdftoppm, fc-match): dónde está cada
uno. Se busca primero la ruta fijada en la tabla [programs] del archivo de configuración (en la ventana, Ajustes >
Programas), luego los nombres de siempre en el PATH (que searchpath.py completa con lo que añade el intérprete de
órdenes) y, para Inkscape, su AppImage en ~/AppImages.

Viene del módulo core/programs.py de py-pdftools, del mismo autor.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from .interface import N_, tr

TABLE = "programs"  # (una tabla del archivo de configuración: id = ruta)

# id: (nombre que se muestra, los nombres de su orden, para qué sirve)
PROGRAMS: dict[str, tuple[str, tuple[str, ...], str]] = {
    "lualatex": ("LuaLaTeX", ("lualatex",), N_("the preview of the TikZ, and --check")),
    "pdflatex": ("pdfLaTeX", ("pdflatex",), N_("the preview, with that engine")),
    "xelatex": ("XeLaTeX", ("xelatex",), N_("the preview, with that engine")),
    "pdftoppm": ("pdftoppm (Poppler)", ("pdftoppm",), N_("drawing the PDF of the preview, when Qt cannot")),
    "rsvg-convert": ("rsvg-convert (librsvg)", ("rsvg-convert",), N_("drawing the SVG")),
    "inkscape": ("Inkscape", ("inkscape",), N_("drawing the SVG, when rsvg-convert is not there")),
    "fc-match": ("fc-match (fontconfig)", ("fc-match",), N_("finding fonts, for --text path")),
    "dvisvgm": ("dvisvgm", ("dvisvgm",), N_("TikZ to SVG")),
}
# (las AppImages de Inkscape que se buscan además, si no está en el PATH)
APPIMAGES = {"inkscape": ("~/AppImages/inkscape.appimage", "~/AppImages/Inkscape*.AppImage",
                          "~/Applications/inkscape.appimage", "~/Applications/Inkscape*.AppImage")}


def chosen(where: Path | None = None) -> dict[str, str]:
    """The paths set in the configuration: {id: path}."""
    from .settings import table

    return {str(k): str(v) for k, v in table(TABLE, where).items() if isinstance(v, str) and v.strip()}


def _runs(path: str) -> bool:
    # (en Windows todo archivo vale como ejecutable: basta con que exista)
    return os.path.isfile(path) and (sys.platform == "win32" or os.access(path, os.X_OK))


def found(ident: str) -> str | None:
    """Where IDENT is without a path set: in the PATH, or (Inkscape) an AppImage in the usual folders."""
    import glob

    names = PROGRAMS[ident][1] if ident in PROGRAMS else (ident,)
    hit = next((p for p in map(shutil.which, names) if p), None)
    if hit:
        return hit
    for pattern in APPIMAGES.get(ident, ()):
        for p in sorted(glob.glob(os.path.expanduser(pattern)), reverse=True):
            if _runs(p):
                return p
    return None


def find(ident: str) -> str | None:
    """Where the program IDENT is: the path set in the configuration (if it is there), else where it is found;
    None if nowhere."""
    given = chosen().get(ident, "")
    if given:
        path = os.path.expanduser(given)
        if _runs(path):
            return path
        hit = shutil.which(given)  # (un nombre, no una ruta: se busca en el PATH)
        if hit:
            return hit
    return found(ident)


def given_but_missing(ident: str) -> str:
    """The path set for IDENT if there is no program there ('' if none was set, or it is there)."""
    given = chosen().get(ident, "")
    if not given or _runs(os.path.expanduser(given)) or shutil.which(given):
        return ""
    return given


def missing(ident: str) -> str:
    """What to say when IDENT cannot be found."""
    name = PROGRAMS[ident][0] if ident in PROGRAMS else ident
    bad = given_but_missing(ident)
    if bad:
        return tr("{name} is not at {path} (set in Settings > Programs)", name=name, path=bad)
    return tr("{name} was not found: install it, or say where it is in Settings > Programs", name=name)


def save(paths: dict[str, str], where: Path | None = None) -> Path:
    """PATHS ({id: path}; empty: the one found) kept in the configuration's [programs] table."""
    from .settings import write_table

    kept = {k: v.strip() for k, v in paths.items() if k in PROGRAMS and v.strip()}
    return write_table(TABLE, kept, where)
