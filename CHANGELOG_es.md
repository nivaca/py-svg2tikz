# Cambios

Los cambios de py-svg2tikz. Las versiones, con sus ruedas, paquetes
fuente, ZIP y RPM, están en
[GitHub](https://github.com/nivaca/py-svg2tikz/releases).

## 0.5.4 — 2027-01-01

- La documentación, revisada en español y en inglés: redacción más sucinta, y
  comillas “ ” en español.
- En la interfaz en español, el aviso sobre el nombre de un conjunto de
  opciones usa también “ ”.
- `pyproject.toml` acepta también uv_build 0.14 (`<0.15`, antes `<0.14`):
  Fedora Rawhide tiene uv-build 0.14.0, y un RPM construido allí no tenía
  con qué construirse; 0.14.0 hace la misma rueda y el mismo paquete
  fuente que 0.13.

## 0.5.3 — 2026-12-17

- La AppImage abre su ventana en sistemas sin las bibliotecas de X11 que
  Qt 6.5 y posteriores necesitan (un Ubuntu 22.04 recién instalado no
  tiene `libxcb-cursor`, `libxkbcommon-x11` ni otras seis, y la AppImage
  terminaba con “no Qt platform plugin could be initialized”): las lleva,
  de Debian 10, en `opt/x11-libs/`, con sus avisos de copyright, y
  `packaging/appimage/x11_libs.py`, al final del `sitecustomize.py` de su
  Python, carga cada una solo si el sistema no la tiene (`libxkbcommon` y
  su biblioteca x11, juntas). `docs/THIRD-PARTY_es.md` las enumera.
- El depósito de Zenodo lleva el código de la etiqueta en un `.zip`
  (`py-svg2tikz-VERSIÓN-source.zip`, hecho con `git archive`, con los
  manuales), con su firma, un `SHA256SUMS` firmado y la clave pública; antes
  era un `.tar.gz`. `tools/zenodo.py` sigue aceptando un depósito con
  `.tar.gz`, como los borradores de antes.
- El guion de publicación (`tools/release.py`) pone la etiqueta con la
  dirección de la clave de firma como la de quien etiqueta, para que GitHub
  la muestre como verificada.
- `tests/test_visual.py` vuelve a comparar con el dibujo de Inkscape de cada
  SVG, con el que se midió su línea de base: `tools/visual.py` tomaba
  primero rsvg-convert, desde que se instaló, y rsvg-convert 2.63 no
  respeta el `width` ni el `height` de un `<symbol>`, así que tres dibujos
  parecían peores. Si solo está rsvg-convert, la comparación se salta.

## 0.5.2 — 2026-12-01

- Las versiones se publican solo en GitHub; el repositorio de Codeberg ya
  no se mantiene al día.
- Los instaladores para Windows y macOS ya no se publican con las
  versiones. Quien necesite uno lo hace en ese sistema desde el código,
  con `tools/bundle-installer.py` (véase “Instalación” en el README); no
  lleva firma mía. `tools/release.py --installers` ya no existe, y el
  flujo que los construye, corrido solo a mano, los guarda como artefactos
  y ya no los añade a una versión.
- En español, “línea de comandos” en lugar de “línea de órdenes”, en la
  interfaz y en la documentación.

## 0.5.1 (2026-12-01)

- La ventana convierte en las dos direcciones ella misma: la dirección se
  elige en el extremo izquierdo de su barra (SVG → TikZ o TikZ → SVG; Ctrl+T
  la cambia, un archivo `.tex` la fija), y cambia la disposición, en lugar
  de abrirse otra ventana. La dirección se recuerda.
- Los instaladores para Windows y macOS ya no se hacen con cada versión,
  solo cuando se quieren (`tools/release.py --installers` hace que GitHub
  los haga para una versión, y luego los firma). Esta versión no los trae;
  los de la 0.5.0 sirven con ella.

## 0.5.0 (2026-12-01)

- De TikZ a SVG, al revés (`py-tikz2svg`, `py-svg2tikz tikz2svg`, o
  `py-svg2tikz` con archivos `.tex` o `.tikz`; en la ventana, Archivo > De
  TikZ a SVG, o un archivo de LaTeX abierto o soltado): el código, un
  documento entero, un `tikzpicture` o solo órdenes de TikZ, lo compila
  LaTeX con el controlador dvisvgm de PGF y lo escribe como SVG dvisvgm,
  así que todo lo que TikZ dibuja sale bien. Cada dibujo da un SVG.
  Opciones: el motor, las letras como contornos o como letras incrustadas,
  el margen, la escala, los decimales, el SVG más corto, más bibliotecas y
  preámbulo, un título; conjuntos de ajustes propios (vienen `web`,
  `inkscape`, `text`, `large`) y valores propios (una tabla `[tikz2svg]` del
  archivo de configuración). Su ventana tiene el código, editable, junto al
  SVG, que sigue lo editado.

- El panel de ajustes de la ventana, estrechado arrastrando su borde, ya no
  tapa lo que tiene: sus botones van en una fila propia, las listas largas
  se encogen y el panel se detiene en el ancho que necesita.

- Los marcadores pasan a puntas de arrows.meta solo donde una punta tiene su
  forma (un triángulo recto, un punto, un cuadrado, una barra, una punta
  abierta, sin contorno propio): `--markers auto`, lo nuevo por omisión.
  Los dardos de Inkscape (`Arrow1`, `Arrow2`...), a los que una punta
  `Latex` solo se parecía, se dibujan tal cual; `--markers arrows` conserva
  lo de antes, y `--markers shapes` dibuja tal cual todos los marcadores.
- La ventana: cambiar el conjunto de ajustes o la lengua ya no deja vacío el
  dibujo del SVG; los dos dibujos vuelven.
- `--color-model gray` (y `cmyk`) dejaba de color los colores de base de
  xcolor (`blue`, `purple`, `teal`...), escritos por su nombre, sin
  `\definecolor`; en esos modelos ahora se define cada color, con prefijo
  donde el nombre es de xcolor (`svgblue`).
- Los grupos de ajustes de la ventana se abren y se cierran con un clic en
  su título, y quedan como se dejaron (en el archivo de configuración);
  todos empiezan cerrados.

## 0.4.1 (2026-12-01)

- Los programas de fuera se hallan donde los hallaría una terminal.
  Abierta desde el menú del escritorio, la ventana recibía el PATH de la
  sesión, sin lo que añade la configuración del intérprete de órdenes
  (como `/opt/texlive/.../bin`), y decía que LuaLaTeX no estaba instalado.
  Ahora se añaden enseguida las carpetas habituales de TeX Live, y a cada
  intérprete instalado (fish, zsh, bash) se le pregunta por su PATH en
  segundo plano, que se guarda para la vez siguiente; `--check` añade
  también las carpetas, y se halla la AppImage de Inkscape en
  `~/AppImages`.
- Ajustes > Programas dice dónde se halló cada programa de fuera (LuaLaTeX,
  pdfLaTeX, XeLaTeX, pdftoppm, rsvg-convert, Inkscape, fc-match), deja
  elegir otro y busca otra vez; las rutas van a una tabla `[programs]` del
  archivo de configuración, que usan también `--check` y `--text path`.

## 0.4.0 (2026-11-30)

- Comprobaciones visuales en las pruebas (`tools/visual.py`,
  `tests/test_visual.py`): cada dibujo de `examples/` y `tests/data/`, y
  algunos simplificados, lo dibuja Inkscape (o rsvg-convert) y su TikZ
  LuaLaTeX, sin texto, y la diferencia entre las dos imágenes no puede
  crecer más allá de su valor guardado (`tests/data/visual-baseline.toml`,
  que rehace `--baseline`). Los errores corregidos en 0.3.0 la habrían
  hecho fallar, cada uno.
- Los rellenos con patrón pasan a patrones de TikZ (`patterns.meta`): el
  contenido del mosaico del SVG se convierte como lo demás y se dibuja como
  mosaico, con su tamaño, su transformación y su comienzo (`--patterns flat`
  da un color, como antes).
- Las máscaras pasan a atenuaciones (fadings) de TikZ: el contenido de la
  máscara se dibuja en gris (la luminancia de cada color, degradados
  incluidos) sobre negro, en la región de la máscara (`maskUnits`,
  `maskContentUnits`), y atenúa el elemento o el grupo enmascarado
  (`--masks ignore` las deja fuera, como antes).
- Los marcadores en medio de los trazados (`marker-mid`), y los de
  trazados cerrados, de varias partes o sin trazo, se dibujan: el contenido
  del marcador se pone en cada vértice, girado como va el trazado
  (`orient`, `auto-start-reverse`), con `context-stroke` y `context-fill`.
  Las puntas en los extremos de los trazados abiertos siguen siendo puntas
  de flecha.
- El texto sobre un trazado (`textPath`, con `href` o `xlink:href`,
  `startOffset` y `text-anchor`) sigue su trazado, con `decorations.text`
  de TikZ, en lugar de ponerse en una recta. Cada orden de LaTeX va entre
  llaves, sin las cuales la decoración no acaba nunca.
- Las sombras y los desenfoques se dibujan (`--filters approximate`, lo
  predeterminado): `feDropShadow`, y la cadena de desplazamiento,
  desenfoque y relleno que escribe Inkscape, pasan a una sombra bajo la
  figura; un `feGaussianBlur` solo, a la figura desenfocada. TikZ no
  desenfoca, así que un desenfoque se hace con capas de contorno creciente
  cuyas opacidades siguen la cola de una gaussiana. Los demás filtros se
  dejan fuera, con un aviso (`--filters ignore` los deja fuera todos).
- El texto fluido de Inkscape (`flowRoot`) pasa a un nodo del ancho de su
  región (`text width`), colgado de su esquina de arriba a la izquierda,
  con sus párrafos, sus tramos y su alineación (`text-align`); LaTeX corta
  las líneas.
- Superposiciones de Beamer (`--overlays accumulate` o `single`): cada capa
  de Inkscape, desde la de abajo, se ve desde la diapositiva k en adelante,
  o solo en la k (`\only<k->`); una capa con un nombre como `Flechas <3->`
  conserva sus diapositivas. El dibujo tiene el tamaño de todas sus capas,
  así que no se mueve de una diapositiva a otra.
- La ventana: los dos dibujos se acercan y alejan con la rueda (o con +, -
  y 0), se mueven arrastrándolos y vuelven a ajustarse con un doble clic;
  un clic en el SVG convierte solo el elemento que hay ahí (enmarcado en
  rojo; Esc, el dibujo entero), con el ajuste nuevo "Solo el elemento con
  el id"; el código se puede editar, y la vista previa sigue lo editado
  (guardar y copiar también lo toman, y un botón vuelve al código
  convertido); Archivo > Convertir una carpeta convierte cada SVG de una
  carpeta con los ajustes en uso, cada uno en un `.tex` a su lado. La vista
  previa conoce las bibliotecas de los patrones y del texto sobre
  trazados, y muestra todas las capas de `--overlays`. Las vistas previas
  se dibujan para los píxeles reales de la pantalla, se escalan suavizadas
  y vuelven a dibujarse más nítidas (el SVG con Inkscape o rsvg-convert,
  el PDF del TikZ otra vez) cuando se acercan o la ventana crece.
- Deformaciones que no son afines, después de las demás transformaciones:
  `--perspective F` estrecha el borde de arriba (o el de abajo), `--wave
  A[,L]` curva el dibujo en una onda, `--bulge F` agranda o encoge su
  centro. Cada segmento se corta en trozos cortos cuyos extremos siguen la
  deformación y cuyos puntos de control siguen su derivada, así que las
  tangentes se conservan; con la perspectiva, las rectas siguen rectas.

## 0.3.0 (2026-11-30)

- `--simplify` rehecho: curvas ajustadas a los tramos lisos (método de
  Schneider), esquinas distinguidas del ruido y de las crestas lisas,
  esquinas de los polígonos donde se cruzan sus lados ajustados, rectas casi
  paralelas a un eje enderezadas, órdenes seguidas que dibujan igual
  juntadas y repeticiones quitadas, motas quitadas; `--simplify-tolerance`,
  `--corner-angle`, `--despeckle`, `--no-fit-curves`, `--no-merge-paths`;
  un resumen de lo hecho. Los niveles altos dan ahora un código más corto y
  más liso.
- Corregido: la limpieza previa al reconocimiento de figuras podía volver
  rectas las curvas suaves (solo miraba el último punto que juntaba);
  Ramer–Douglas–Peucker podía quitar las puntas de una figura cerrada; las
  figuras con agujeros hechos por el sentido de sus partes (regla nonzero)
  los perdían al reconocerse como `circle` o `rectangle`; un trazado único
  que se cruza a sí mismo (una estrella) no recibía `even odd rule`.
- Las letras griegas y símbolos como ×, ±, ≤, ° se escriben como órdenes de
  LaTeX, para cualquier motor (`--unicode keep` los deja).
- `examples/`: catorce dibujos SVG, de los sencillos a los enrevesados, con
  una galería (`examples/README_es.md`) que muestra cada uno junto a su
  TikZ; las pruebas los convierten y compilan todos.

## 0.2.0 (2026-11-30)

- Conjuntos de ajustes: grupos de opciones con nombre en
  `~/.config/py-svg2tikz/presets/` (`--preset NOMBRE` o un archivo `.toml`,
  varios en orden; `--save-preset`, `--list-presets`, `--delete-preset`),
  cinco de ellos con el programa (`compact`, `faithful`, `print-cmyk`,
  `grayscale`, `document-fonts`); en la ventana, se eligen arriba de los
  ajustes, con **Guardar…** y **Borrar**.
- `--reset-defaults` (y **Ajustes > Olvidar mis valores guardados**)
  olvida los valores guardados; **Volver a los valores habituales** es
  también un botón al pie de los ajustes de la ventana.

- Colores: un modelo de salida (`--color-model HTML|rgb|RGB|cmyk|gray`,
  para `\definecolor`, los colores en las opciones y los sombreados), un
  filtro (`--color-filter grayscale|sepia|invert|monochrome`), ajustes
  (`--brightness`, `--contrast`, `--saturation`, `--hue`) y reemplazos
  (`--replace-color red=navy`), para todos los colores del dibujo.
- Transformaciones del dibujo entero: `--mirror`, `--rotate`, `--skew-x`,
  `--skew-y`, `--stretch-x`, `--stretch-y` y `--transform` (una lista de
  transformaciones de SVG), aplicadas antes de reconocer las figuras; el
  texto reflejado se escribe para leerse hacia adelante. Las dos, también
  en la ventana.

- Una ventana, `py-svg2tikz-gui` (PySide6, opcional: el extra `gui`): los
  ajustes a la izquierda; el SVG (dibujado por rsvg-convert o Inkscape) y
  su TikZ (dibujado por LaTeX) lado a lado; el código y los avisos debajo.
  Vuelve a convertir con cada cambio, vuelve a leer el SVG cuando otro
  programa lo guarda, copia y guarda el código, guarda los ajustes como
  valores propios en el archivo de configuración (el mismo de la línea de
  comandos, que pasa por alto su tabla `[gui]`), y está en inglés o en
  español. Con el RPM vienen una entrada para el menú y un ícono.

- Por omisión el dibujo se recorta a lo dibujado: (0,0) en la esquina
  inferior izquierda del dibujo, no del lienzo del SVG. `--keep-canvas`
  conserva el lienzo, con sus márgenes (como `--origin canvas --bbox
  canvas`).
- Los degradados con paradas de opacidad distinta ya no se dibujan opacos:
  las opacidades pasan a un desvanecido de PGF (biblioteca `fadings`),
  ajustado a la figura con las mismas paradas y el mismo ángulo del
  sombreado.
- La prueba de la firma de las versiones se salta sola donde gpg no puede
  hacer claves (como en los constructores de Copr).

## 0.1.0 (2026-11-30)

La primera versión.

- Convierte SVG y SVGZ en TikZ: trazados (todos los comandos, arcos
  incluidos), figuras básicas, grupos, `<svg>` anidados, `<switch>`,
  `<use>` y `<symbol>`, texto e imágenes, con las transformaciones
  aplicadas a las coordenadas.
- Reconoce rectángulos, rectángulos redondeados, círculos y elipses
  (también hechos con Béziers) y escribe los arcos elípticos como `arc`.
- Estilos de los atributos, de `style` y de las hojas `<style>`; los
  valores de línea y la letra más frecuentes suben al dibujo; las opciones
  repetidas se vuelven estilos con nombre; los colores toman nombres de
  xcolor o de CSS.
- Texto como nodos (familia, tamaño, ancla, giro, negrita, cursiva, color,
  superíndices), conservando `$...$`; `--text path` dibuja contornos con
  fontTools.
- Degradados como sombreados de PGF, marcadores como puntas de
  arrows.meta, recortes como scopes con `\clip`, opacidad de grupo como
  transparency group, `<use>` repetidos como pics, imágenes con
  `\includegraphics`.
- `--simplify none|low|medium|high|extreme`.
- `--check` compila el resultado; `--code-only`, `--standalone`,
  `--clipboard`, `--id`, `--width`, `--height`, unidades y orígenes.
- Más rápido con archivos grandes (reglas de CSS indexadas, trazados
  leídos de una pasada, estilos juntados de una pasada), cajas exactas de
  curvas y arcos, degradados exactos donde la caja de una figura no los
  contiene, `--precision auto`, ángulos de los arcos con los decimales que
  hacen falta.
- `-j` (archivos en paralelo), `-d` sin sobrescribir entradas de igual
  nombre, un archivo de configuración, `--picture-options`;
  `Options.validate()` y `convert_file()` para usarlo desde Python.
- Manuales de usuario en inglés y en español (pdfLaTeX), con ejemplos
  reales.
- Ideas y dibujos de prueba de svg2tikz (xyz2tex), con su crédito en
  `docs/THIRD-PARTY_es.md`.
- Versiones firmadas, en GitHub, Codeberg (por su API), Copr, PyPI y
  Zenodo.
