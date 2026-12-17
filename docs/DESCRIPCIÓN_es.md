# py-svg2tikz 0.5.3: descripción

## Análisis

py-svg2tikz convierte dibujos SVG en código TikZ para LaTeX. Es un programa de línea de comandos, escrito por
Nicolas Vaughan en noviembre de 2026, profesor asociado de Literatura en la Facultad de Artes y Humanidades de la
Universidad de los Andes.

El requisito de partida fue una conversión “inteligente”: que el resultado se parezca al código que alguien
escribiría a mano. Eso se concretó en cuatro exigencias: reconocer figuras (un rectángulo debe salir como
`rectangle`, un círculo como `circle`); juntar en estilos con nombre las opciones repetidas; poner el texto como
texto de LaTeX y no como contornos; y convertir degradados, marcadores, recortes y elementos reutilizados. A eso se
sumó, durante el trabajo, una opción para simplificar los trazados en cuatro niveles (`--simplify`).

Después de la primera versión se pidió una revisión para ganar precisión, flexibilidad y velocidad, y dos manuales
de usuario, en inglés y en español, hechos con la plantilla de pdfLaTeX de los demás manuales del autor.

Para la versión 0.2.0 se pidió además una ventana sencilla para manejar el programa: ajustar las opciones y ver
el resultado. Después, más opciones: cambiar los colores (modelo de salida, filtros, ajustes,
reemplazos) y transformar el dibujo entero (reflejo, giro, inclinación, estiramiento). Por último, conjuntos de ajustes
con nombre, una manera de volver a los valores habituales, una galería de ejemplos difíciles y una simplificación
más útil. Llegaron también otros dos pedidos: recortar el dibujo, por omisión, a lo que tiene (el lienzo de un SVG
suele traer márgenes en blanco), y no perder los degradados de opacidad variable.

La versión 0.4.0 convierte lo que antes solo se avisaba: patrones, máscaras, marcadores en medio de los trazados,
texto sobre un trazado, texto fluido de Inkscape, sombras y desenfoques. Añade las capas de Inkscape como
diapositivas de Beamer, deformaciones que no son afines (perspectiva, onda, abombado), una ventana en la que se
acerca el dibujo, se elige con un clic el elemento que se convierte y se edita el código, y comprobaciones visuales
hechas por las pruebas mismas. Se distribuye también como AppImage (desde la 0.5.3, con las bibliotecas de X11 que Qt pide y muchos sistemas no traen), y trae un guion que hace instaladores para Windows y macOS.

La versión 0.5.0 va también al revés, de TikZ a SVG (`py-tikz2svg`), con sus propios conjuntos de ajustes y una
ventana donde el código se edita junto a su SVG.

Otras condiciones: funcionar solo con la biblioteca estándar de Python (fontTools es opcional, para dibujar las
letras como contornos), leer SVG y SVGZ, convertir muchos archivos de una vez, y poder comprobar el resultado
compilándolo. Ya existía svg2tikz, de xyz2tex, pero funciona como extensión de Inkscape y depende de su biblioteca;
de ahí también el nombre, py-svg2tikz, pues “svg2tikz” está ocupado en PyPI.

## Diseño

El programa tiene tres capas. `document.py` recorre el árbol del SVG, resuelve el estilo y la transformación de cada
elemento y llena un modelo intermedio (`model.py`) cuyos objetos ya están en el espacio de TikZ: centímetros (o la
unidad pedida) y el eje y hacia arriba. `tikz.py` escribe ese modelo. Entre ambos, `shapes.py` reconoce figuras y
`simplify.py` simplifica.

La decisión central fue aplicar todas las transformaciones a las coordenadas, en lugar de copiarlas como scopes de
TikZ. Así el código se lee sin esfuerzo y, sobre todo, una figura se reconoce como tal sin importar por cuántos
grupos haya pasado. Los grupos solo se conservan como scope cuando hacen falta: para un recorte o para la opacidad
de grupo.

Los módulos menores: `geometry.py` (matrices, segmentos, arcos), `pathdata.py` (los atributos d y transform),
`css.py` (hojas de estilo), `colors.py` (colores y sus nombres para xcolor), `text.py` (texto y escapes de LaTeX),
`fonts.py` (contornos de letras con fontTools), `filters.py` (sombras y desenfoques), `distort.py` (deformaciones),
`pick.py` (qué elemento hay en un punto), `programs.py` y `searchpath.py` (dónde están los programas de fuera),
`options.py` y `cli.py` (la línea de comandos). `tikz2svg.py` hace la conversión al revés: TikZ es un lenguaje de
programación, así que no se analiza, sino que lo compila LaTeX con el controlador dvisvgm de PGF y dvisvgm escribe
el SVG.

### La ventana

`gui/` es una capa opcional, en PySide6: no interpreta las opciones por su cuenta, sino que arma con sus valores
los argumentos de la línea de comandos y los lee con el mismo analizador; sus valores propios van en el mismo archivo
de configuración, en una tabla `[gui]`. Las conversiones y las compilaciones corren en hilos, cada pedido con su
número, y una respuesta vieja se descarta. El SVG lo dibuja rsvg-convert o Inkscape (Qt es el último recurso). Los
textos están en inglés y, por `locale/es.xml`, en español.

Los trazados se reducen a tres clases de segmento: rectas, cúbicas y arcos elípticos. Un arco se guarda como un
centro y una matriz 2×2, de modo que cualquier transformación afín lo conserva exacto.

## Implementación

Python 3.14, solo con la biblioteca estándar; fontTools, fc-match y PySide6 (la ventana) son opcionales. El paquete
tiene unas 8.400 líneas, con la ventana; con pruebas y herramientas, unas 14.700.

### Arcos

El paso de los arcos de SVG a su centro sigue el apéndice F.6 de SVG 1.1; un arco de ejes horizontal y vertical sale
como `arc` de TikZ, y los demás, como cúbicas.

### Reconocimiento de figuras

Cada parte cerrada de un trazado se prueba como rectángulo, rectángulo redondeado o elipse (los círculos de cuatro
Béziers de Inkscape vuelven a ser `circle`); donde el sentido de las partes hace agujeros, se conserva.

### Estilos

El escritor trabaja en dos pasadas: primero cada objeto es una orden con sus opciones (solo las que difieren de
TikZ); después, el grosor, los extremos, las uniones y la letra más frecuentes suben al `tikzpicture`, y las listas
de opciones repetidas se vuelven estilos, con el nombre de su clase de CSS si la comparten; una segunda pasada junta
solo los colores y guiones. Los colores toman los nombres de xcolor o de CSS, con prefijo cuando CSS y xcolor dan
valores distintos al mismo nombre.

### Degradados y marcadores

Los degradados pasan a sombreados de PGF en el cuadrado de 50bp que PGF ajusta a la caja del trazado; si la caja no
puede contener el degradado, el trazado recorta un rectángulo con sus proporciones. Las opacidades de las paradas
pasan a un desvanecido (*fading*). Las puntas de flecha pasan a arrows.meta; los demás marcadores se dibujan como
figuras en cada vértice, girados por la bisectriz de las direcciones.

### Patrones, máscaras, sombras y texto

El contenido de un patrón o de una máscara lo lee el mismo lector que el dibujo. Un patrón pasa a `patterns.meta`;
una máscara, a una atenuación declarada dentro del `tikzpicture` (fuera, `standalone[tikz]` haría de ella una
página), en el gris de la luminancia de cada color. TikZ no desenfoca: una sombra o un desenfoque se dibujan en
capas de contorno creciente cuyas opacidades siguen la cola de una gaussiana. El texto sobre un trazado usa
`decorations.text`, con cada orden de LaTeX entre llaves (sin ellas, la decoración no acaba).

### Deformaciones

Cada segmento se corta en trozos cortos: sus extremos pasan por la deformación y sus puntos de control por su
derivada, así que se conservan las tangentes. La perspectiva es una homografía; el abombado, r·(1 + F·(1 − r)²),
crece siempre y empalma suave con el resto.

### Colores y transformaciones

Todos los colores pasan por una sola transformación antes de que el escritor decida nada con ellos (el negro se
omite por ser el de TikZ, pero tras invertir ya no es negro): reemplazos, tono, saturación, brillo, contraste y un
filtro. Pueden escribirse en HTML, rgb, RGB, cmyk o gray, también en los sombreados de PGF. Las transformaciones del
dibujo son una matriz más en la raíz, alrededor del centro del lienzo, así que llegan antes del reconocimiento de
figuras; el texto reflejado se escribe para leerse hacia adelante.

### Simplificación

Curvas ajustadas a los tramos lisos (método de Schneider), Ramer–Douglas–Peucker para las poligonales, esquinas
distinguidas del ruido y de las crestas lisas, y órdenes iguales juntadas; cada paso comprueba todos los puntos
originales que toca.

## Validación

Hay 359 pruebas, que corren con `uv run python tools/test.py`: cada archivo en un proceso propio, todos a la vez,
en un minuto y medio. Comprueban la geometría (matrices, arcos y
sus ángulos tras las transformaciones), la lectura de trazados, colores y CSS, cada elemento y opción de la
conversión por el TikZ que produce, la línea de comandos (también en paralelo y con archivo de configuración), la ventana (fuera de la pantalla) y sus
textos en español, la
página de manual, los ejemplos de los manuales y las herramientas de publicación (la firma, con una clave hecha
para la prueba). Antes y después de la revisión se compararon, línea por línea, las salidas de los SVG más grandes del
equipo: eran las mismas, salvo los degradados que se corrigieron.

Cada SVG de `tests/data/` y de `examples/` se convierte con tres niveles de simplificación y, si está LuaLaTeX, se
compila con cinco juegos de opciones; la simplificación se prueba además por cuánto se aparta cada figura de la
original. Esos dibujos son, casi todos, los de las pruebas de svg2tikz (GPL 2 o posterior), copiados con
su crédito, más uno propio con la mayor parte de las funciones.

`tools/visual.py` dibuja cada SVG con Inkscape y su TikZ con LuaLaTeX, sin texto, y mide cuánto difieren las dos
imágenes; una prueba falla si la diferencia de un dibujo crece más allá de la guardada en
`tests/data/visual-baseline.toml`. Los errores corregidos en 0.3.0 la habrían hecho fallar, cada uno.
`tools/compare.py` pone los dos dibujos lado a lado, para mirarlos.

## Plataforma

Funciona donde funcione Python 3.14 o posterior: Linux, Windows y macOS. No necesita nada más para convertir. Para
`--text path` hacen falta fontTools y `fc-match` (de fontconfig); para `--check`, una instalación de LaTeX con TikZ
(LuaLaTeX por omisión). La ventana necesita PySide6 (el `python3-pyside6` de Fedora, o el extra `gui`) y, para
dibujar bien el SVG, rsvg-convert o Inkscape. El código que produce necesita TikZ y, según lo que haya, las
bibliotecas `arrows.meta`, `bending`, `fadings`, `patterns.meta` y `decorations.text`; las diapositivas, Beamer. De
TikZ a SVG necesita LaTeX y dvisvgm (de TeX Live). No usa internet.

## Ambiente

Fue desarrollado en Fedora 45, con Python 3.14, uv, pytest, ruff, TeX Live 2026, Inkscape 1.4 e ImageMagick.

El código está en GitHub (https://github.com/nivaca/py-svg2tikz), donde están también las versiones: rueda, paquete fuente, ZIP, RPM,
AppImage y manuales, todos firmados. Los instaladores para Windows y macOS no se publican desde diciembre de 2026: quien necesite uno lo hace en ese sistema, desde el código, con `uv run python tools/bundle-installer.py --system windows` (o `--system macos`), que pide Python 3.14, uv, internet y, en Windows, Inno Setup, y lo deja en `build/installers/`, sin firma del autor. El flujo de GitHub que los construye se corre solo a mano, sobre una rama, para comprobar que todavía se hacen. El RPM para Fedora se publica en Copr (nivaca/py-svg2tikz) y cada versión en Zenodo.

La ventana se abre con `py-svg2tikz-gui` (o desde el menú del escritorio, con el RPM). Para instalarlo: `sudo dnf copr enable nivaca/py-svg2tikz && sudo dnf install py-svg2tikz` en Fedora, o
`pipx install py-svg2tikz` (con `[text]` para fontTools). Desde el código: `uv run py-svg2tikz dibujo.svg`.

Las opciones de siempre pueden guardarse en `~/.config/py-svg2tikz/config.toml` (o en otro archivo, con `--config`;
`--reset-defaults` las olvida), y grupos de opciones con nombre, en `~/.config/py-svg2tikz/presets/` (`--preset`,
`--save-preset`; cinco vienen con el programa); un conjunto toma el lugar de los valores guardados;
las demás se dan en la línea de comandos (`py-svg2tikz --help`, `man py-svg2tikz`). Los manuales de usuario son
`docs/MANUAL_en.pdf` y `docs/MANUAL_es.pdf`, hechos con pdfLaTeX (`tools/manual_examples.py --build`); sus ejemplos
los convierte el programa mismo.

Contacto: nicolasvaughan@proton.me.
