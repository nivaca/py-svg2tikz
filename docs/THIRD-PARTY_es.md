Software libre que usa py-svg2tikz
==================================

*(English: [THIRD-PARTY.md](THIRD-PARTY.md))*

py-svg2tikz es software libre, bajo la Licencia Pública General de GNU,
versión 3 o posterior (GPL-3.0-or-later). Su código es propio: no hay en él
código copiado de los proyectos que siguen. Los dibujos de prueba de
`tests/data/svg2tikz/` son lo único que se tomó entero de otro proyecto
(véase svg2tikz, abajo).

Con qué funciona el programa
----------------------------

| Software | Para qué se usa | Licencia |
|---|---|---|
| [Python](https://www.python.org/) 3.14 o posterior, con su biblioteca estándar | El lenguaje del programa; `xml.etree` lee el SVG | Python Software Foundation License (PSF-2.0) |
| [fontTools](https://github.com/fonttools/fonttools), opcional | Lee los contornos de las letras, para `--text path` | MIT |
| [fontconfig](https://www.freedesktop.org/wiki/Software/fontconfig/) (`fc-match`), opcional | Encuentra el archivo de una familia de letra, para `--text path` | Estilo MIT (HPND) |
| [TeX Live](https://tug.org/texlive/) con TikZ/PGF, opcional | Compila el resultado, con `--check` | LPPL y otras; PGF/TikZ: GPL-2.0 o LPPL-1.3c |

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

Métodos tomados de trabajos publicados
--------------------------------------

- El paso de los arcos elípticos de SVG de sus extremos a su centro sigue
  las notas de implementación de la especificación SVG 1.1 (W3C, apéndice
  F.6).
- La unión de curvas (`--simplify medium` y más) ajusta una cúbica por
  mínimos cuadrados, como en Philip J. Schneider, «An Algorithm for
  Automatically Fitting Digitized Curves», *Graphics Gems* (1990).
- La reducción de poligonales es el algoritmo de Ramer–Douglas–Peucker.

Con qué se prueba y se publica
------------------------------

| Software | Para qué se usa | Licencia |
|---|---|---|
| [pytest](https://pytest.org/) | Las pruebas | MIT |
| [uv](https://docs.astral.sh/uv/) | El entorno, la rueda y el paquete fuente; la subida a PyPI | MIT o Apache-2.0 |
| [Inkscape](https://inkscape.org/), pdftoppm ([Poppler](https://poppler.freedesktop.org/)), [ImageMagick](https://imagemagick.org/) | `tools/compare.py`: las imágenes lado a lado | GPL-2.0-or-later; GPL-2.0-or-later; licencia de ImageMagick |
| [GnuPG](https://gnupg.org/) | Firma los archivos de cada versión y la etiqueta, y comprueba las firmas | GPL-3.0-or-later |
| [RPM](https://rpm.org/) (rpm-build, rpm-sign) | Hace y firma el RPM, y comprueba su firma | GPL-2.0-or-later |
| [copr-cli](https://github.com/fedora-copr/copr) | Manda el RPM a Copr | GPL-2.0-or-later |
| [GitHub CLI](https://cli.github.com/) | Hace las publicaciones en GitHub | MIT |
