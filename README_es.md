py-svg2tikz
===========

*(English: [README.md](README.md))*

py-svg2tikz convierte dibujos SVG en código TikZ para LaTeX. Es un programa
de línea de comandos, con ventana también (`py-svg2tikz-gui`), y procura escribir el código que alguien escribiría a
mano, no un montón de curvas de Bézier: un rectángulo del SVG pasa a ser
un `rectangle`, un círculo un `circle`, un arco un `arc`, el texto un
`\node`, y las opciones que se repiten se vuelven estilos con nombre.

Soy Nicolas Vaughan (<nicolasvaughan@proton.me>) y lo escribí en 2026. Es
software libre, bajo la Licencia Pública General de GNU, versión 3 o
posterior (véase «Licencia»).

[Nicolas Vaughan](https://artehum.uniandes.edu.co/profesores/nicolas-vaughan/)
es profesor asociado de Literatura en la Facultad de Artes y Humanidades
de la Universidad de los Andes, Bogotá, Colombia.

Un ejemplo
----------

`tests/data/showcase.svg` dibujado por Inkscape (izquierda) y su TikZ
dibujado por LuaLaTeX (derecha):

![Un SVG y su TikZ](docs/img/showcase.png)

El código de ese ejemplo (una parte) está en el [README](README.md) en
inglés. La imagen la hace `uv run python tools/compare.py
tests/data/showcase.svg -o docs/img/showcase.png`, que sirve para cualquier
SVG (necesita Inkscape, LaTeX, pdftoppm e ImageMagick).

Qué convierte
-------------

* **Figuras.** `<rect>`, `<circle>`, `<ellipse>`, `<line>`, `<polyline>`,
  `<polygon>` y `<path>` (todos los comandos de los trazados, arcos
  incluidos). Ya aplicadas las transformaciones, un trazado cerrado de
  cuatro rectas paralelas a los ejes es un `rectangle`; con cuatro cuartos
  de círculo iguales en las esquinas, un `rectangle` con `rounded
  corners`; una curva cerrada que no se sale de una elipse (así escribe
  Inkscape los círculos, con cuatro Béziers) es un `circle` o una
  `ellipse`, con `rotate around` si está girada. Los arcos elípticos de
  ejes horizontal y vertical se escriben como `arc`; los demás, como
  Béziers. Las Béziers rectas pasan a rectas, y las rectas que siguen en la
  misma dirección se juntan.
* **Estilos.** Relleno, trazo, grosor, guiones, extremos, uniones, límite
  de inglete, opacidades y la regla par-impar, de los atributos de
  presentación, del atributo `style` y de las hojas `<style>` (selectores
  de tipo, clase e id, de descendiente y de hijo, especificidad,
  `!important`). El grosor, los extremos, las uniones y la letra más
  frecuentes van una sola vez al `tikzpicture` (si los usan dos órdenes o
  más, y más que cualquier otro valor); las listas de opciones que se
  repiten tres veces o más se vuelven estilos con nombre (el de su clase de
  CSS, si la tienen); si lo que se repite son solo los colores y los
  guiones, eso es el estilo y lo demás se queda.
* **Colores.** Los básicos de xcolor por su nombre (`red`, `teal`); los de
  CSS por su nombre de CSS (`steelblue`), con `\definecolor`; los demás por
  su código (`cFF8800`). Con `--colors inline` se escriben en las
  opciones mismas.
* **Texto.** `<text>` y `<tspan>` pasan a `\node`, sobre la línea de base,
  con el ancla de `text-anchor`, el giro de la transformación, el tamaño
  (`\fontsize`, o el más cercano de `\small`, `\large`...) y la familia
  (`\rmfamily`, `\sffamily`, `\ttfamily`). La negrita, la cursiva, el
  color, el tamaño y los superíndices dentro de una línea se escriben con
  órdenes de LaTeX. Los caracteres especiales de LaTeX se escapan, pero
  `$...$` queda como matemáticas. Con `--text path` las letras se dibujan
  como contornos, con fontTools. El texto sobre un trazado (`textPath`)
  sigue su trazado, con `decorations.text`; el texto fluido de Inkscape
  (`flowRoot`) pasa a un nodo del ancho de su marco, donde LaTeX corta las
  líneas.
* **Degradados.** Los lineales y los radiales pasan a sombreados de PGF,
  declarados una vez, con las paradas en su lugar y el ángulo del
  degradado. Cuando la caja de una figura no puede contener su degradado
  con exactitud (uno radial fuera del centro, uno en unidades de usuario y
  en diagonal), la figura recorta un rectángulo con las proporciones del
  degradado, y es ese rectángulo el que se sombrea. Las paradas de
  opacidad distinta pasan a un desvanecido de PGF, y lo de detrás se ve.
* **Patrones.** Un relleno con patrón pasa a un patrón de TikZ
  (`patterns.meta`) cuyo mosaico es el contenido del patrón, convertido
  como lo demás, con su tamaño, su transformación y el lugar donde empieza
  el primer mosaico.
* **Marcadores.** Las puntas de flecha pasan a puntas de arrows.meta
  (`Latex`, `Stealth`, `Triangle`, `Straight Barb`, `Circle`, `Square`,
  `Bar`, `Kite`), con el tamaño, la dirección, el color y lo que
  sobresalen del trazado. Los marcadores en medio de un trazado
  (`marker-mid`), y los de trazados cerrados, se dibujan como figuras en
  cada vértice, girados como va el trazado, con `context-stroke`.
* **Máscaras.** Una máscara pasa a una atenuación (fading) de TikZ: su
  contenido, en el gris de la luminancia de cada color, atenúa el elemento
  enmascarado (un agujero en una figura, un degradado que la desvanece).
* **Sombras y desenfoques.** `feDropShadow`, y la sombra que escribe
  Inkscape (relleno, desenfoque, desplazamiento), pasan a una sombra bajo
  la figura; un desenfoque gaussiano, a la figura desenfocada. TikZ no
  desenfoca, así que las dos se dibujan en capas de contorno creciente
  cuyas opacidades siguen la cola de una gaussiana: una aproximación,
  cercana en los tamaños que suelen tener las sombras. Los demás filtros
  se dejan fuera, con un aviso.
* **Recortes y grupos.** `clip-path` pasa a un scope con `\clip`; la
  opacidad de un grupo, a un `transparency group`. Los grupos sin una ni
  otra no se escriben como scope (sus transformaciones ya están en las
  coordenadas); los nombres de capa de Inkscape y los ids puestos a mano
  quedan como comentarios.
* **Repeticiones.** Lo que `<use>` muestra más de una vez pasa a un `pic`,
  dibujado una vez y puesto donde va.
* **Imágenes.** Las PNG y JPEG, incrustadas o no, pasan a nodos con
  `\includegraphics`; las incrustadas se escriben junto a la salida.

* **Diapositivas.** Con `--overlays`, cada capa de Inkscape se ve en sus
  propias diapositivas de Beamer (`\only<2->`), desde la capa de abajo;
  una capa con un nombre como `Flechas <3->` dice sus diapositivas.
* **Deformaciones.** Además de reflejar, girar, inclinar y estirar el
  dibujo entero, `--perspective`, `--wave` y `--bulge` lo deforman: cada
  segmento se corta en Béziers cortas que siguen la deformación, con sus
  tangentes.

Los filtros que no son sombras ni desenfoques se dejan fuera, con un
aviso, y también `foreignObject`. Un degradado o un patrón en un trazo se
dibuja de un solo color.

La ventana
----------

`py-svg2tikz-gui` muestra los ajustes a la izquierda y, a la derecha, el
SVG y su TikZ dibujados lado a lado, con el código debajo: cada cambio de
un ajuste vuelve a convertir, y LaTeX dibuja el resultado. El SVG de la
izquierda lo dibuja rsvg-convert o Inkscape, el que esté instalado (el
dibujo de Qt, más simple, es el último recurso). Un SVG abierto en la
ventana se vuelve a leer cuando otro programa lo guarda, así que puede
corregirse en Inkscape y mirarse aquí. El código puede copiarse o
guardarse; **Ajustes > Guardar como mis valores** guarda los ajustes en el
archivo de configuración que lee también la línea de comandos. La ventana
está en inglés o en español (**Ajustes > Idioma**).

Los dos dibujos se acercan y alejan con la rueda, se mueven
arrastrándolos y vuelven a ajustarse con un doble clic. Un clic en el SVG
convierte solo el elemento que hay ahí (queda enmarcado en rojo; **Esc**
vuelve al dibujo entero). El código se puede editar a mano, y la vista
previa sigue lo editado; guardar y copiar también lo toman. **Archivo >
Convertir una carpeta** convierte cada SVG de una carpeta con los ajustes
en uso, cada uno en un `.tex` a su lado. **Ajustes > Programas** muestra
dónde se hallaron LuaLaTeX, Inkscape y los demás programas de fuera, y deja
elegir otros: abierta desde el menú del escritorio, la ventana busca
también en las carpetas que añade la configuración del intérprete de
órdenes (TeX Live en `/opt/texlive`, por ejemplo).

![La ventana](docs/img/window_es.png)

Necesita PySide6 (`pipx install "py-svg2tikz[gui]"`, o el
`python3-pyside6` de Fedora), y LaTeX para la vista previa.

De TikZ a SVG
-------------

El programa va también al revés. TikZ es un lenguaje de programación, y
solo TeX lo entiende entero, así que el código lo compila LaTeX con el
controlador dvisvgm de PGF, y [dvisvgm](https://dvisvgm.de/) (de TeX Live)
escribe el SVG: los sombreados, las transparencias, los patrones y las
matemáticas salen como los dibuja TikZ.

```bash
py-tikz2svg figura.tex -o figura.svg       # o: py-svg2tikz figura.tex -o figura.svg
py-tikz2svg figura.tex --text fonts        # letras incrustadas (texto seleccionable)
py-tikz2svg figura.tex --preset web        # también: inkscape, text, large
echo '\draw (0,0) circle (1);' | py-tikz2svg - > circulo.svg
```

La entrada puede ser un documento entero, un `tikzpicture` o solo órdenes
de TikZ; lo que no es un documento va en uno de la clase `standalone`, con
las bibliotecas y los paquetes que nombra el código (también en el
comentario `% Needs:` que escribe py-svg2tikz). Cada dibujo da un SVG
(`NOMBRE-1.svg`, `NOMBRE-2.svg`...). Las opciones: `--engine
lualatex|pdflatex|xelatex`, `--text paths|fonts`, `--border PT`, `--zoom`,
`--precision N`, `--no-optimize`, `--libraries LISTA`, `--preamble
ARCHIVO`, `--title`; `--preset`, `--save-preset`, `--list-presets`,
`--delete-preset` y `--save-defaults` (una tabla `[tikz2svg]` del archivo
de configuración). En la ventana, la dirección se elige en el extremo
izquierdo de la barra (**SVG → TikZ** o **TikZ → SVG**; Ctrl+T la
cambia, y un archivo `.tex` abierto o soltado la fija): la misma ventana
muestra entonces el código, editable, junto al SVG, que sigue lo editado.

Instalación
-----------

La línea de comandos necesita Python 3.14 o posterior y nada más: solo usa
la biblioteca estándar; la ventana necesita PySide6. `--text path` necesita además
[fontTools](https://github.com/fonttools/fonttools) y `fc-match`, de
fontconfig, y `--check` una instalación de LaTeX.

* **Fedora** (44 o posterior), desde Copr:

  ```bash
  sudo dnf copr enable nivaca/py-svg2tikz
  sudo dnf install py-svg2tikz
  ```

* **Desde PyPI**, con [pipx](https://pipx.pypa.io/) o uv:

  ```bash
  pipx install py-svg2tikz            # o: uv tool install py-svg2tikz
  pipx install "py-svg2tikz[text]"    # con fontTools, para --text path
  ```

* **Una AppImage** para Linux, con su propio Python, la ventana y fontTools:
  se descarga `py-svg2tikz-VERSIÓN-x86_64.AppImage` de las versiones
  publicadas, se hace ejecutable y se corre. Sin argumentos (o con un SVG)
  abre la ventana; con otros es la línea de comandos
  (`./py-svg2tikz-0.4.0-x86_64.AppImage dibujo.svg -o dibujo.tex`).

* **Instaladores para Windows y macOS**, también con su propio Python. No
  están en las versiones publicadas: quien necesite uno lo hace desde el
  código, en ese mismo sistema, con Python 3.14,
  [uv](https://docs.astral.sh/uv/) y conexión a internet (el guion descarga
  el Python que lleva dentro), y en Windows también
  [Inno Setup](https://jrsoftware.org/isinfo.php):

  ```bash
  git clone https://codeberg.org/nivaca/py-svg2tikz.git
  cd py-svg2tikz
  uv run python tools/bundle-installer.py --system windows   # o: --system macos
  ```

  Deja en `build/installers/` o bien
  `py-svg2tikz-VERSIÓN-windows-x64-setup.exe` (no pide permisos de
  administrador; pone la ventana en el menú Inicio y `py-svg2tikz` en el
  PATH), o bien `py-svg2tikz-VERSIÓN-macos-arm64.dmg` (`-macos-x86_64.dmg`
  en un Mac con Intel; macOS 14 o posterior; la aplicación se arrastra a
  Aplicaciones). Un instalador así no lleva firma mía, ni de Microsoft ni
  de Apple, de modo que el sistema pregunta antes de la primera vez.

* **Desde el código fuente**, con [uv](https://docs.astral.sh/uv/):

  ```bash
  git clone https://codeberg.org/nivaca/py-svg2tikz.git
  cd py-svg2tikz
  uv run py-svg2tikz dibujo.svg
  ```

Cada versión está en las publicaciones de
[Codeberg](https://codeberg.org/nivaca/py-svg2tikz/releases) y
[GitHub](https://github.com/nivaca/py-svg2tikz/releases): la rueda, el
paquete fuente, un ZIP del código, el RPM, la AppImage y los dos
manuales, todos firmados (véase «Firmas»).

Uso
---

```bash
py-svg2tikz dibujo.svg                   # el TikZ a la salida estándar
py-svg2tikz dibujo.svg -o dibujo.tex     # a un archivo
py-svg2tikz -s dibujo.svg -o fig.tex     # un documento entero (clase standalone)
py-svg2tikz *.svg -d tikz/               # muchos archivos, un .tex por cada uno
py-svg2tikz dibujo.svg --width 8cm       # a 8 cm de ancho
py-svg2tikz dibujo.svg --check           # compila el resultado con lualatex
```

Sin `-s`, la salida es un `tikzpicture` (con las definiciones de colores y
los sombreados antes), para un documento que cargue TikZ; un comentario al
principio dice qué bibliotecas necesita (`\usetikzlibrary{arrows.meta,bending}`
cuando hay flechas). También lee de la entrada estándar (`-`) y archivos
SVGZ.

Las opciones, por grupos (todas están en `py-svg2tikz --help` y en `man
py-svg2tikz`):

* **Salida**: `-o ARCHIVO`, `-d CARPETA`, `-s` (documento standalone),
  `--code-only` (solo las órdenes de dibujo), `--no-header`,
  `--no-comments`, `--wrap N`, `--clipboard`, `--check [MOTOR]`, `-q`,
  `-j N` (archivos en paralelo; por omisión, todos los procesadores),
  `--picture-options`.
* **Ajustes y conjuntos**: `--config ARCHIVO`, `--no-config`,
  `--reset-defaults`, `--preset NOMBRE`, `--save-preset NOMBRE`,
  `--list-presets`, `--delete-preset NOMBRE`.
* **Tamaño y coordenadas**: `--keep-canvas` (por omisión el dibujo se
  recorta a lo dibujado; esto conserva el lienzo del SVG, con sus
  márgenes), `--unit cm|mm|pt|bp|in`, `--precision N|auto`
  (decimales; por omisión, los que pida el tamaño del dibujo), `--scale`, `--width`, `--height`, `--origin
  canvas|drawing|center|svg` (dónde está el (0,0)), `--bbox
  drawing|canvas|clip` (el tamaño del dibujo), `--no-scale-lines`,
  `--no-scale-text`, `--id ID` (solo ese elemento).
* **Figuras y estilos**: `--simplify NIVEL`, `--simplify-tolerance`,
  `--corner-angle`, `--despeckle`, `--no-fit-curves`, `--no-merge-paths`,
  `--no-shapes`, `--tolerance`,
  `--no-styles`, `--style-threshold N`, `--no-hoist`, `--colors
  smart|inline`, `--gradients shade|flat|ignore`, `--markers
  auto|arrows|shapes|ignore`, `--patterns tile|flat`, `--masks fade|ignore`,
  `--filters approximate|ignore`, `--no-pics`, `--overlays
  none|accumulate|single` (las capas de Inkscape como diapositivas de
  Beamer).
* **Colores**: `--color-model HTML|rgb|RGB|cmyk|gray`, `--color-filter
  none|grayscale|sepia|invert|monochrome`, `--brightness`, `--contrast`,
  `--saturation`, `--hue GRADOS`, `--replace-color DE=A` (todos los colores
  del dibujo: rellenos, trazos, degradados, texto, puntas de flecha).
* **Transformaciones** (del dibujo entero, antes de reconocer figuras):
  `--mirror horizontal|vertical|both`, `--rotate GRADOS`, `--skew-x`,
  `--skew-y`, `--stretch-x`, `--stretch-y`, `--transform LISTA` (cualquier
  lista de transformaciones de SVG); y, después de esas, `--perspective F`
  (el borde de arriba, estrechado en F; negativo, el de abajo), `--wave
  A[,L]` (una onda de A veces la altura de alto y L veces el ancho de
  largo) y `--bulge F` (el centro, agrandado; negativo, encogido).
* **Texto**: `--unicode latex|keep` (letras griegas y símbolos como
  órdenes de LaTeX, o como están), `--text node|path|ignore`, `--texmode math|escape|raw`,
  `--texmode-attribute NOMBRE` (un atributo, como `data-texmode`, que fija
  el modo de un elemento y de lo que contiene), `--subsup text|math`,
  `--font-size exact|latex|none`, `--no-font-family`.
* **Imágenes**: `--images include|ignore`, `--image-dir CARPETA`.

Con `-d`, las entradas que se llaman igual (los íconos de un tema, en
carpetas de cada tamaño) llevan en su nombre las carpetas de donde vienen,
y ninguna se sobrescribe.

### El archivo de configuración

Las opciones de todos los días pueden guardarse en
`~/.config/py-svg2tikz/config.toml` (o en un archivo que se da con
`--config`), con los nombres largos de las opciones como claves:

```toml
unit = "mm"
simplify = "low"
no-comments = true
```

La línea de comandos va antes que el archivo; `--no-config` no lee ninguno, y
`--reset-defaults` olvida lo que guarda (en la ventana: **Ajustes > Olvidar
mis valores guardados**; **Volver a los valores habituales** reinicia los
ajustes de la ventana).

### Conjuntos de ajustes

Un conjunto (*preset*) es un grupo de opciones con nombre, guardado como un
archivo pequeño del mismo tipo en `~/.config/py-svg2tikz/presets/`. Toma el
lugar de los valores guardados; varios se aplican uno tras otro, y la línea
de comandos va por encima de todos:

```bash
py-svg2tikz --save-preset diapositivas --unit mm --simplify medium --color-model cmyk
py-svg2tikz dibujo.svg --preset diapositivas
py-svg2tikz dibujo.svg --preset compact --preset grayscale
py-svg2tikz --list-presets
py-svg2tikz --delete-preset diapositivas
```

`--preset` acepta también la ruta de un archivo `.toml`, para compartirlo.
Con el programa vienen cinco: `compact` (simplificado, dos decimales, sin
comentarios), `faithful` (el lienzo del SVG, cuatro decimales, nada
simplificado), `print-cmyk`, `grayscale` y `document-fonts` (las órdenes de
tamaño de LaTeX, sin familias de letra). En la ventana, el conjunto en uso
se elige arriba de los ajustes, junto a **Guardar…** y **Borrar**.

### Desde Python

```python
from py_svg2tikz import Options, convert, convert_file

codigo, avisos = convert_file("dibujo.svg", unit="mm", output="dibujo.tex")
codigo, avisos = convert(bytes_del_svg, Options(simplify="medium"))
```

### Simplificar

`--simplify` acorta el código a cambio de una diferencia pequeña en el
dibujo; nada se mueve mucho más que una tolerancia que crece con el nivel,
como parte de la diagonal del dibujo. Dentro de ella, el programa pasa a
rectas las curvas casi rectas y endereza las casi paralelas a un eje;
ajusta unas pocas curvas de Bézier a los tramos lisos de un trazado
(poligonales densas de calcos, datos o trazos a mano, y cadenas de curvas:
el método de Schneider), conservando las esquinas, que distingue del ruido
y de las crestas lisas; reduce las poligonales que no son lisas
(Ramer–Douglas–Peucker) y pone las esquinas de los polígonos donde se
cruzan sus lados ajustados; junta las órdenes seguidas que dibujan igual y
quita las repeticiones exactas; y quita las motas.

| Nivel | Tolerancia | Qué hace |
|---|---|---|
| `none` (por omisión) | — | Nada se mueve: solo la limpieza exacta y el reconocimiento de figuras |
| `low` | 0,05 % | Las curvas casi rectas pasan a rectas; las órdenes que dibujan igual se juntan |
| `medium` | 0,2 % | Además, curvas ajustadas a los tramos lisos y poligonales reducidas |
| `high` | 0,6 % | Además, dos decimales a lo sumo, fuera las motas menores que el 0,3 % |
| `extreme` | 1,5 % | Lo mismo, con una tolerancia mayor (motas de hasta el 0,75 %) |

`--simplify-tolerance 0.5mm` (o `0.3%`) fija la tolerancia;
`--corner-angle`, `--despeckle`, `--no-fit-curves` y `--no-merge-paths`
ajustan lo demás. El reconocimiento de figuras usa la misma tolerancia:
en los niveles altos, lo que es casi un círculo pasa a ser un círculo.
Al simplificar, el programa dice lo que hizo (segmentos y órdenes antes y
después, motas y repeticiones quitadas).

Ejemplos
--------

[`examples/`](examples/README_es.md) tiene catorce dibujos SVG, de los
sencillos a los enrevesados (arcos, curvas de Bézier, un diagrama de flujo,
un gráfico, transparencias, recortes, símbolos, tipografía,
transformaciones, trazados compuestos, dibujos generados, un calco, un
documento de Inkscape, la exportación de un programa de dibujo), cada uno
junto a su TikZ, con la orden y el código.

Los manuales
------------

Los manuales de usuario, en inglés y en español, son `docs/MANUAL_en.pdf`
y `docs/MANUAL_es.pdf` (hechos con pdfLaTeX; van con cada versión y con el
RPM). Sus ejemplos son reales: cada SVG de `docs/manual/` aparece dibujado
por Inkscape junto al TikZ que py-svg2tikz da para él, dibujado por LaTeX
al compilar el manual. `uv run python tools/manual_examples.py --pictures
--build` rehace los ejemplos y los dos PDF.

Pruebas
-------

```bash
uv run python tools/test.py
```

corre las 359 pruebas, cada archivo en un proceso propio, todos a la vez.
Comprueban la geometría, la lectura de trazados, colores y CSS, cada
elemento y opción de la conversión, la línea de comandos, la ventana y las
herramientas de publicación; cada SVG de `tests/data/` se convierte con
tres niveles de simplificación y, si está LuaLaTeX, se compila. Si están
Inkscape (o rsvg-convert), LuaLaTeX e ImageMagick, cada dibujo de
`examples/` y `tests/data/` se dibuja además dos veces, como SVG y como
TikZ, y la diferencia entre las dos imágenes no puede crecer más allá del
valor guardado en `tests/data/visual-baseline.toml` (`tools/visual.py`).

Firmas
------

Cada archivo de una versión tiene su firma separada (`ARCHIVO.asc`), y
`SHA256SUMS` los lista a todos, también firmado; el RPM va firmado por
dentro, y la etiqueta de git también. Se comprueban con la clave pública
que se publica con cada versión, `RPM-GPG-KEY-py-svg2tikz`:

```bash
gpg --import RPM-GPG-KEY-py-svg2tikz
gpg --verify SHA256SUMS.asc SHA256SUMS && sha256sum -c SHA256SUMS
```

Licencia
--------

py-svg2tikz es software libre: puede redistribuirse y modificarse bajo los
términos de la Licencia Pública General de GNU publicada por la Free
Software Foundation, versión 3 o (a su elección) cualquier versión
posterior. Véase [LICENSE](LICENSE).

Los dibujos de prueba de `tests/data/svg2tikz/` vienen de
[svg2tikz](https://github.com/xyz2tex/svg2tikz), de Kjell Magne Fauske,
Louis Devillez y otros (GPL 2 o posterior), y de allí se tomaron algunas
ideas; [docs/THIRD-PARTY_es.md](docs/THIRD-PARTY_es.md) dice cuáles, y
lista el software que py-svg2tikz usa. Cómo se hizo lo cuenta
[docs/DESCRIPCIÓN_es.md](docs/DESCRIPCIÓN_es.md).
