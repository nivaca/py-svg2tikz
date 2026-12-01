"""Comprueba, con el Python de un paquete ya hecho (la AppImage, el instalador de Windows o el de macOS), que el
programa corre por sí solo: convierte un SVG pequeño en TikZ, carga fontTools, dibuja el SVG con QtSvg y hace la
ventana, sin pantalla. La corren tools/bundle-appimage.py y tools/bundle-installer.py antes de empaquetar, y
.github/workflows/installers.yml una vez instalado el programa.

    PYTHON -s check.py
"""

import os
import shutil
import sys
import tempfile

# Sin pantalla, y con una configuración propia: nunca la del usuario
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
config = tempfile.mkdtemp(prefix="py-svg2tikz-check-")
os.environ["XDG_CONFIG_HOME"] = config

import fontTools  # noqa: E402
import PySide6  # noqa: E402

from py_svg2tikz import __version__, convert  # noqa: E402

SVG = (b'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50">'
       b'<rect x="10" y="10" width="80" height="30" fill="#24496b"/>'
       b'<circle cx="50" cy="25" r="10" stroke="red" fill="none"/>'
       b'<text x="5" y="45">Hi</text></svg>')

# La conversión: un rectángulo, un círculo y un nodo de texto
code, warnings = convert(SVG)
assert "\\begin{tikzpicture}" in code and "rectangle" in code, code
assert "circle[radius=" in code and "{Hi}" in code, code
assert not warnings, warnings

from PySide6.QtCore import QByteArray  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

# QtSvg must be there: the window draws the SVG with it
renderer = QSvgRenderer(QByteArray(SVG))
assert renderer.isValid(), "QtSvg cannot read the SVG"
image = QImage(100, 50, QImage.Format.Format_ARGB32)
image.fill(0)
painter = QPainter(image)
renderer.render(painter)
painter.end()
assert QColor(image.pixel(20, 15)).name() == "#24496b", QColor(image.pixel(20, 15)).name()

# La ventana, hecha y cerrada (sin abrir ningún archivo: no hace falta LaTeX)
from py_svg2tikz.gui.window import Window  # noqa: E402

window = Window()
window.close()
app.processEvents()
shutil.rmtree(config, ignore_errors=True)

print(f"py-svg2tikz {__version__}: PySide6 {PySide6.__version__}, fontTools {fontTools.version}; "
      f"Python {sys.version.split()[0]}: an SVG converted and drawn, the window made")
