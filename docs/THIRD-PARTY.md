Open-source software used by py-svg2tikz
========================================

*(Español: [THIRD-PARTY_es.md](THIRD-PARTY_es.md))*

py-svg2tikz is free software, under the GNU General Public License,
version 3 or later (GPL-3.0-or-later). Its code is its own: no code of other
people's projects is copied into it (one module comes from py-redact, by
the same author). The test drawings of `tests/data/svg2tikz/` are the one
thing taken whole from another's project (see svg2tikz below).

What the program runs with
--------------------------

| Software | What it is used for | Licence |
|---|---|---|
| [Python](https://www.python.org/) 3.14 or later, with its standard library | The language of the program; `xml.etree` reads the SVG | Python Software Foundation License (PSF-2.0) |
| [fontTools](https://github.com/fonttools/fonttools), optional | Reads the outlines of the letters, for `--text path` | MIT |
| [PySide6](https://doc.qt.io/qtforpython-6/) (Qt for Python, by The Qt Company), optional | The window, `py-svg2tikz-gui`; QtSvg draws an SVG when nothing better is installed, and QtPdf (where it is) the PDF of the preview | LGPL-3.0-only (also GPL-2.0/3.0) |
| [librsvg](https://gitlab.gnome.org/GNOME/librsvg) (`rsvg-convert`) or [Inkscape](https://inkscape.org/), optional | Draw the SVG in the window | LGPL-2.1-or-later; GPL-2.0-or-later |
| [fontconfig](https://www.freedesktop.org/wiki/Software/fontconfig/) (`fc-match`), optional | Finds the font file of a family, for `--text path` | MIT-style (HPND) |
| [TeX Live](https://tug.org/texlive/) with TikZ/PGF, optional | Compiles the result, with `--check` | LPPL and others; PGF/TikZ: GPL-2.0 or LPPL-1.3c |
| [dvisvgm](https://dvisvgm.de/), by Martin Gieseking, optional | Writes the SVG of TikZ to SVG (`py-tikz2svg`) | GPL-3.0-or-later |

What was taken from other projects
----------------------------------

- **svg2tikz**, by Kjell Magne Fauske, Louis Devillez and contributors,
  <https://github.com/xyz2tex/svg2tikz>, GPL-2.0-or-later (which allows
  its use in a GPL-3.0-or-later program).
  - Copied: its SVG test drawings (`tests/testfiles/` and
    `tests/fixtures/` there; `tests/data/svg2tikz/` here) and the PNG one
    of them refers to. py-svg2tikz converts each of them in its tests and
    compiles the results.
  - Read, not copied: its source, `svg2tikz/tikz_export.py`, for some
    ideas of what a converter should offer: a text mode taken from an
    attribute of the element (`--texmode-attribute`), copying the result
    to the clipboard (`--clipboard`), superscripts and subscripts as text
    or as mathematics (`--subsup`), output of the drawing commands only
    (`--code-only`), and the names of Inkscape's markers (`Arrow1` as
    `Latex`, `Arrow2` as `Stealth`, `Stop` as a bar). Its code works
    through Inkscape's own library (inkex); py-svg2tikz reads the SVG by
    itself, with its own geometry, and none of that code was used.

- **py-redact**, by the same author (GPL-3.0-or-later): its module for the
  language of the interface (`interface.py`, with the `locale/es.xml`
  files) was copied and adapted, and so was its maker of AppImages
  (`tools/bundle-appimage.py`).
- **py-pdftools**, by the same author (GPL-3.0-or-later): its search for
  outside programs (`core/searchpath.py`, which asks the shells for their
  PATH, and `core/programs.py`, with its page of settings) was copied and
  adapted as `searchpath.py`, `programs.py` and `gui/programs_dialog.py`.
- **py-slowdown**, by the same author (GPL-3.0-or-later): its maker of the
  installers for Windows and macOS (`tools/bundle-installer.py`, the Inno
  Setup script, the GitHub workflow) and the step of `tools/release.py`
  that signs them were copied and adapted.

The AppImage and the installers carry, besides the program, a CPython
(PSF-2.0), PySide6 and Qt (LGPL-3.0-only; their own libraries, unchanged,
which can be replaced) and fontTools (MIT), each with its licence.

Methods taken from published work
---------------------------------

- The conversion of SVG's elliptical arcs from their end points to their
  centre follows the implementation notes of the SVG 1.1 specification
  (W3C, appendix F.6).
- The joining of curves (`--simplify medium` and above) fits one cubic by
  least squares, as in Philip J. Schneider, "An Algorithm for
  Automatically Fitting Digitized Curves", *Graphics Gems* (1990).
- The reduction of polylines is the Ramer–Douglas–Peucker algorithm.
- The perspective (`--perspective`) is the homography that takes the four
  corners of the canvas to those of a trapezoid, solved from the four
  pairs of points, as in any text on projective geometry.

What is used to test and release it
-----------------------------------

| Software | What it is used for | Licence |
|---|---|---|
| [pytest](https://pytest.org/) | The tests | MIT |
| [uv](https://docs.astral.sh/uv/) | The environment, the wheel and the source package; the upload to PyPI | MIT or Apache-2.0 |
| [Inkscape](https://inkscape.org/), pdftoppm ([Poppler](https://poppler.freedesktop.org/)), [ImageMagick](https://imagemagick.org/) | `tools/compare.py`: the pictures side by side; `tools/visual.py`: the visual tests | GPL-2.0-or-later; GPL-2.0-or-later; ImageMagick License |
| [GnuPG](https://gnupg.org/) | Signs the release files and the tag, and checks the signatures | GPL-3.0-or-later |
| [RPM](https://rpm.org/) (rpm-build, rpm-sign) | Builds and signs the RPM, and checks its signature | GPL-2.0-or-later |
| [copr-cli](https://github.com/fedora-copr/copr) | Sends the RPM to Copr | GPL-2.0-or-later |
| [GitHub CLI](https://cli.github.com/) | Makes the releases on GitHub | MIT |
| [python-appimage](https://github.com/niess/python-appimage), by Valentin Niess | The relocatable Python inside the AppImage | GPL-3.0 |
| [appimagetool](https://github.com/AppImage/appimagetool), of the AppImage project | Packs the AppImage; its runtime is part of it | MIT |
| The X11 libraries that Qt 6.5 and later needs and many systems lack: libxcb-cursor, libxcb-icccm, libxcb-image, libxcb-keysyms, libxcb-render-util and libxcb-util ([xcb-util](https://gitlab.freedesktop.org/xorg/lib), by the X.Org Foundation and others), libxcb-xkb ([libxcb](https://gitlab.freedesktop.org/xorg/lib/libxcb)), libxkbcommon and libxkbcommon-x11 ([libxkbcommon](https://xkbcommon.org/), by Daniel Stone, Ran Benita and others) | Inside the AppImage (`opt/x11-libs/`), the compiled libraries of [Debian 10](https://archive.debian.org/debian/) (libxcb-util.so.1 of Debian 11) copied unchanged, with the copyright notice of each package; loaded only when the system lacks them (`packaging/appimage/x11_libs.py`) | MIT and X11; Debian's packaging files, GPL-2.0-or-later |
| [python-build-standalone](https://github.com/astral-sh/python-build-standalone), by Astral (first by Gregory Szorc) | The Python inside the installers for Windows and macOS | MPL-2.0 (the build scripts); the CPython in it, PSF-2.0 |
| [Inno Setup](https://jrsoftware.org/isinfo.php), by Jordan Russell and Martijn Laan | Makes the installer for Windows; its setup program is part of it | Inno Setup License (permissive) |
