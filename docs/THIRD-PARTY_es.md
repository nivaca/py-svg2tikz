Software libre que usa py-svg2tikz
==================================

*(English: [THIRD-PARTY.md](THIRD-PARTY.md))*

py-svg2tikz es software libre, bajo la Licencia Pública General de GNU,
versión 3 o posterior (GPL-3.0-or-later). Su código es propio: no hay en él
código copiado de proyectos ajenos (un módulo viene de py-redact, del mismo
autor). Los dibujos de prueba de `tests/data/svg2tikz/` son lo único que se
tomó entero de un proyecto ajeno (véase svg2tikz, abajo).

Con qué funciona el programa
----------------------------

| Software | Para qué se usa | Licencia |
|---|---|---|
| [Python](https://www.python.org/) 3.14 o posterior, con su biblioteca estándar | El lenguaje del programa; `xml.etree` lee el SVG | Python Software Foundation License (PSF-2.0) |
| [fontTools](https://github.com/fonttools/fonttools), opcional | Lee los contornos de las letras, para `--text path` | MIT |
| [PySide6](https://doc.qt.io/qtforpython-6/) (Qt para Python, de The Qt Company), opcional | La ventana, `py-svg2tikz-gui`; QtSvg dibuja un SVG cuando no hay nada mejor instalado, y QtPdf (donde está) el PDF de la vista previa | LGPL-3.0-only (también GPL-2.0/3.0) |
| [librsvg](https://gitlab.gnome.org/GNOME/librsvg) (`rsvg-convert`) o [Inkscape](https://inkscape.org/), opcionales | Dibujan el SVG en la ventana | LGPL-2.1-or-later; GPL-2.0-or-later |
| [fontconfig](https://www.freedesktop.org/wiki/Software/fontconfig/) (`fc-match`), opcional | Encuentra el archivo de una familia de letra, para `--text path` | Estilo MIT (HPND) |
| [TeX Live](https://tug.org/texlive/) con TikZ/PGF, opcional | Compila el resultado, con `--check` | LPPL y otras; PGF/TikZ: GPL-2.0 o LPPL-1.3c |
| [dvisvgm](https://dvisvgm.de/), de Martin Gieseking, opcional | Escribe el SVG de la conversión de TikZ a SVG (`py-tikz2svg`) | GPL-3.0-or-later |

Qué se tomó de otros proyectos
------------------------------

- **svg2tikz**, de Kjell Magne Fauske, Louis Devillez y otros,
  <https://github.com/xyz2tex/svg2tikz>, GPL-2.0-or-later (que permite
  usarlo en un programa GPL-3.0-or-later).
  - Copiado: sus dibujos SVG de prueba (`tests/testfiles/` y
    `tests/fixtures/` allí; `tests/data/svg2tikz/` aquí) y el PNG al que
    uno de ellos remite. py-svg2tikz convierte cada uno en sus pruebas y
    compila el resultado.
  - Leído, no copiado: su código, `svg2tikz/tikz_export.py`, por algunas
    ideas de lo que un convertidor debe ofrecer: el modo del texto tomado
    de un atributo del elemento (`--texmode-attribute`), copiar el
    resultado al portapapeles (`--clipboard`), superíndices y subíndices
    como texto o como matemáticas (`--subsup`), solo las órdenes de dibujo
    (`--code-only`) y los nombres de los marcadores de Inkscape (`Arrow1`
    como `Latex`, `Arrow2` como `Stealth`, `Stop` como barra). Su código
    trabaja con la biblioteca de Inkscape (inkex); py-svg2tikz lee el SVG
    por su cuenta, con su propia geometría, y no usó nada de ese código.

- **py-redact**, del mismo autor (GPL-3.0-or-later): su módulo de la lengua
  de la interfaz (`interface.py`, con los archivos `locale/es.xml`) se
  copió y se adaptó, y también su constructor de AppImages
  (`tools/bundle-appimage.py`).
- **py-pdftools**, del mismo autor (GPL-3.0-or-later): su búsqueda de los
  programas de fuera (`core/searchpath.py`, que pregunta a los intérpretes
  de órdenes por su PATH, y `core/programs.py`, con su página de ajustes)
  se copió y se adaptó como `searchpath.py`, `programs.py` y
  `gui/programs_dialog.py`.
- **py-slowdown**, del mismo autor (GPL-3.0-or-later): su constructor de
  los instaladores para Windows y macOS (`tools/bundle-installer.py`, el
  guion de Inno Setup, el flujo de GitHub) y el paso de `tools/release.py`
  que los firma se copiaron y se adaptaron.

La AppImage y los instaladores llevan, además del programa, un CPython
(PSF-2.0), PySide6 y Qt (LGPL-3.0-only; sus propias bibliotecas, sin
cambios, que pueden reemplazarse) y fontTools (MIT), cada uno con su
licencia.

Métodos tomados de trabajos publicados
--------------------------------------

- El paso de los arcos elípticos de SVG de sus extremos a su centro sigue
  las notas de implementación de la especificación SVG 1.1 (W3C, apéndice
  F.6).
- La unión de curvas (`--simplify medium` y más) ajusta una cúbica por
  mínimos cuadrados, como en Philip J. Schneider, «An Algorithm for
  Automatically Fitting Digitized Curves», *Graphics Gems* (1990).
- La reducción de poligonales es el algoritmo de Ramer–Douglas–Peucker.
- La perspectiva (`--perspective`) es la homografía que lleva las cuatro
  esquinas del lienzo a las de un trapecio, resuelta con los cuatro pares
  de puntos, como en cualquier texto de geometría proyectiva.

Con qué se prueba y se publica
------------------------------

| Software | Para qué se usa | Licencia |
|---|---|---|
| [pytest](https://pytest.org/) | Las pruebas | MIT |
| [uv](https://docs.astral.sh/uv/) | El entorno, la rueda y el paquete fuente; la subida a PyPI | MIT o Apache-2.0 |
| [Inkscape](https://inkscape.org/), pdftoppm ([Poppler](https://poppler.freedesktop.org/)), [ImageMagick](https://imagemagick.org/) | `tools/compare.py`: las imágenes lado a lado; `tools/visual.py`: las pruebas visuales | GPL-2.0-or-later; GPL-2.0-or-later; licencia de ImageMagick |
| [GnuPG](https://gnupg.org/) | Firma los archivos de cada versión y la etiqueta, y comprueba las firmas | GPL-3.0-or-later |
| [RPM](https://rpm.org/) (rpm-build, rpm-sign) | Hace y firma el RPM, y comprueba su firma | GPL-2.0-or-later |
| [copr-cli](https://github.com/fedora-copr/copr) | Manda el RPM a Copr | GPL-2.0-or-later |
| [GitHub CLI](https://cli.github.com/) | Hace las publicaciones en GitHub | MIT |
| [python-appimage](https://github.com/niess/python-appimage), de Valentin Niess | El Python reubicable dentro de la AppImage | GPL-3.0 |
| [appimagetool](https://github.com/AppImage/appimagetool), del proyecto AppImage | Empaqueta la AppImage; su arranque va dentro de ella | MIT |
| Las bibliotecas de X11 que Qt 6.5 y posteriores necesitan y muchos sistemas no traen: libxcb-cursor, libxcb-icccm, libxcb-image, libxcb-keysyms, libxcb-render-util y libxcb-util ([xcb-util](https://gitlab.freedesktop.org/xorg/lib), de la X.Org Foundation y otros), libxcb-xkb ([libxcb](https://gitlab.freedesktop.org/xorg/lib/libxcb)), libxkbcommon y libxkbcommon-x11 ([libxkbcommon](https://xkbcommon.org/), de Daniel Stone, Ran Benita y otros) | Dentro de la AppImage (`opt/x11-libs/`), las bibliotecas compiladas de [Debian 10](https://archive.debian.org/debian/) (libxcb-util.so.1, de Debian 11), copiadas sin cambios, con el aviso de copyright de cada paquete; se cargan solo si el sistema no las tiene (`packaging/appimage/x11_libs.py`) | MIT y X11; los archivos de empaquetado de Debian, GPL-2.0-or-later |
| [python-build-standalone](https://github.com/astral-sh/python-build-standalone), de Astral (antes de Gregory Szorc) | El Python dentro de los instaladores para Windows y macOS | MPL-2.0 (los guiones de construcción); el CPython que trae, PSF-2.0 |
| [Inno Setup](https://jrsoftware.org/isinfo.php), de Jordan Russell y Martijn Laan | Hace el instalador para Windows; su programa de instalación va dentro | Licencia de Inno Setup (permisiva) |
