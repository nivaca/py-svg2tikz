"""La ventana de py-svg2tikz (py-svg2tikz-gui): ajustar las opciones, ver el SVG y su TikZ lado a lado, copiar o
guardar el código. Necesita PySide6 (pip install "py-svg2tikz[gui]")."""

from __future__ import annotations

import sys


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print('py-svg2tikz-gui needs PySide6: pip install "py-svg2tikz[gui]" (or dnf install python3-pyside6)',
              file=sys.stderr)
        return 1
    from .. import __version__, interface
    from .window import Window

    if args and args[0] in ("-V", "--version"):
        print(f"py-svg2tikz-gui {__version__}")
        return 0
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("py-svg2tikz")
    app.setApplicationVersion(__version__)
    # (así el escritorio la junta con su archivo .desktop y su ícono)
    app.setDesktopFileName("py-svg2tikz")
    interface.use_configured()
    # Abierta desde el menú del escritorio, la ventana no tiene el PATH de la terminal: se completa (TeX Live...)
    from .. import searchpath

    searchpath.widen()
    # Un archivo de LaTeX abre la ventana de la conversión al revés, de TikZ a SVG
    if args and args[0].lower().endswith((".tex", ".tikz")) or args[:1] == ["--to-svg"]:
        from .reverse import ReverseWindow

        rest = [a for a in args if a != "--to-svg"]
        window = ReverseWindow(rest[0] if rest else None)
    else:
        window = Window(args[0] if args else None)
    window.show()
    return app.exec()
