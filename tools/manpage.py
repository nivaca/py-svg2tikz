#!/usr/bin/env python3
"""Hace la página de manual de py-svg2tikz con la ayuda de su línea de comandos:

    uv run python tools/manpage.py [--check]

Escribe packaging/py-svg2tikz.1, que instala el RPM: la descripción, cada grupo de opciones con su ayuda y los
ejemplos, tal como los da --help, así que el manual no puede decir nada que el programa no diga. --check solo dice
si el archivo está al día (lo usan las pruebas).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
PAGE = ROOT / "packaging" / "py-svg2tikz.1"


def esc(text: str) -> str:
    """Text safe for roff: backslashes, and dots or quotes at the start of a line."""
    text = text.replace("\\", "\\e").replace("-", "\\-")
    return "\n".join(("\\&" + line) if line[:1] in ".'" else line for line in text.splitlines())


def page() -> str:
    from py_svg2tikz import __version__
    from py_svg2tikz.cli import DESCRIPTION, EPILOG, parser

    p = parser()
    out = [f'.TH PY-SVG2TIKZ 1 "" "py-svg2tikz {__version__}" "py-svg2tikz"', ".SH NAME",
           "py-svg2tikz \\- convert SVG drawings into TikZ code for LaTeX", ".SH SYNOPSIS",
           ".B py\\-svg2tikz", "[\\fIOPTIONS\\fR] \\fISVG\\fR...", ".SH DESCRIPTION"]
    for para in DESCRIPTION.split("\n\n"):
        out += [".PP", esc(" ".join(para.split()))]
    for group in p._action_groups:
        actions = [a for a in group._group_actions if a.help != argparse.SUPPRESS and a.option_strings]
        if not actions:
            continue
        title = "OPTIONS" if group.title in ("options", "optional arguments") else group.title.upper()
        out.append(f".SH {esc(title)}")
        for a in actions:
            meta = ""
            if a.nargs != 0:
                meta = " " + (a.metavar or ("{" + ",".join(a.choices) + "}" if a.choices else a.dest.upper()))
            out += [".TP", "\\fB" + esc(", ".join(a.option_strings)) + "\\fR" + esc(meta),
                    esc(a.help % {"default": a.default} if "%" in (a.help or "") else a.help or "")]
    out += [".SH EXAMPLES", ".nf"] + [esc(line) for line in EPILOG.splitlines()[1:]] + [".fi"]
    out += [".SH SEE ALSO", "py\\-svg2tikz\\-gui, the window of the same program (settings, previews and code).",
            ".br", "The README, and docs/DESCRIPTION.md: https://github.com/nivaca/py\\-svg2tikz",
            ".SH AUTHOR", "Nicolas Vaughan <nicolasvaughan@proton.me>"]
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tools/manpage.py", description="Write the manual page from --help.")
    ap.add_argument("--check", action="store_true", help="only say whether the page is up to date")
    args = ap.parse_args(argv)
    text = page()
    if args.check:
        ok = PAGE.is_file() and PAGE.read_text(encoding="utf-8") == text
        print("up to date" if ok else f"{PAGE.relative_to(ROOT)} is out of date (run tools/manpage.py)")
        return 0 if ok else 1
    PAGE.write_text(text, encoding="utf-8")
    print(f"Wrote {PAGE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
