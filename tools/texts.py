#!/usr/bin/env python3
"""Los textos de la ventana que se traducen: los que el código da a tr(), ntr() y N_() (leídos con ast, así un texto
partido en varias líneas cuenta como uno).

    python tools/texts.py            # lista los que faltan en locale/es.xml y los que sobran
    python tools/texts.py --list     # todos los textos

Lo usa tests/test_interface.py.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "src" / "py_svg2tikz"
sys.path.insert(0, str(ROOT / "src"))


def texts() -> set[str]:
    """Every English text given to tr(), ntr() or N_() in the package, with its spaces made single."""
    found: set[str] = set()
    for path in PACKAGE.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
            count = {"tr": 1, "N_": 1, "ntr": 2}.get(name, 0)
            for arg in node.args[:count]:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    found.add(" ".join(arg.value.split()))
    return found


def main(argv=None) -> int:
    from py_svg2tikz.interface import files, read

    args = sys.argv[1:] if argv is None else argv
    wanted = texts()
    if "--list" in args:
        print("\n".join(sorted(wanted)))
        return 0
    status = 0
    for code, path in files().items():
        have = set(read(path))
        for t in sorted(wanted - have):
            print(f"{code}: missing: {t}")
            status = 1
        for t in sorted(have - wanted):
            print(f"{code}: not used: {t}")
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
