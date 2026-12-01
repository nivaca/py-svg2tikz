#!/usr/bin/env python3
"""Hace las imágenes de la ventana para el README y los manuales: docs/img/window_en.png y window_es.png.

    uv run python tools/screenshots.py

Abre la ventana fuera de la pantalla, con una configuración vacía hecha para esto (nunca la del usuario), carga
tests/data/showcase.svg, espera a que Inkscape (o rsvg-convert) y LaTeX dibujen las dos vistas, y la retrata, una vez
en cada lengua.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
os.environ["QT_QPA_PLATFORM"] = "offscreen"


def main() -> int:
    from PySide6.QtWidgets import QApplication

    os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="screenshots-")
    app = QApplication.instance() or QApplication([])
    from py_svg2tikz import interface
    from py_svg2tikz.gui.window import Window

    for lang in ("en", "es"):
        interface.use(lang)
        w = Window(str(ROOT / "tests" / "data" / "showcase.svg"))
        # (las secciones empiezan cerradas: para la imagen, abiertas las dos primeras)
        for title in ("Size and coordinates", "Shapes and styles"):
            w.sections[title].set_open(True)
        w.resize(1400, 900)
        w.show()
        end = time.time() + 120
        # Hasta que estén las dos vistas: la del SVG dibujada por otro programa, y la de LaTeX
        while time.time() < end:
            app.processEvents()
            if not w.tikz_view.image.isNull() and "Qt" not in w.svg_title.text():
                break
            time.sleep(0.05)
        app.processEvents()
        out = ROOT / "docs" / "img" / f"window_{lang}.png"
        w.grab().save(str(out))
        print(f"Wrote {out.relative_to(ROOT)}")
        w.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
