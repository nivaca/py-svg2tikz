# py-svg2tikz 0.2.0: descripción

## Análisis

py-svg2tikz convierte dibujos SVG en código TikZ para LaTeX. Es un programa de línea de órdenes, escrito por
Nicolas Vaughan en noviembre de 2026, profesor asociado de Literatura en la Facultad de Artes y Humanidades de la
Universidad de los Andes.

El requisito de partida fue una conversión «inteligente»: que el resultado se parezca al código que alguien
escribiría a mano. Eso se concretó en cuatro exigencias: reconocer figuras (un rectángulo debe salir como
`rectangle`, un círculo como `circle`); juntar en estilos con nombre las opciones repetidas; poner el texto como
texto de LaTeX y no como contornos; y convertir degradados, marcadores, recortes y elementos reutilizados. A eso se
sumó, durante el trabajo, una opción para simplificar los trazados en cuatro niveles (`--simplify`).

Después de la primera versión se pidió una revisión para ganar precisión, flexibilidad y velocidad, y dos manuales
de usuario, en inglés y en español, hechos con la plantilla de pdfLaTeX de los demás manuales del autor.

Para la versión 0.2.0 se pidió además una ventana sencilla para manejar el programa: ajustar las opciones y ver
el resultado. Después, más opciones: cambiar los colores (modelo de salida, filtros, ajustes,
reemplazos) y transformar el dibujo entero (reflejo, giro, inclinación, estiramiento). Por último, conjuntos de ajustes
con nombre y una manera de volver a los valores habituales. Llegaron también otros dos pedidos: recortar el dibujo, por omisión, a lo que tiene (el lienzo de un SVG
suele traer márgenes en blanco), y no perder los degradados de opacidad variable.

Otras condiciones: funcionar solo con la biblioteca estándar de Python (fontTools es opcional, para dibujar las
letras como contornos), leer SVG y SVGZ, convertir muchos archivos de una vez, y poder comprobar el resultado
compilándolo. Ya existía svg2tikz, de xyz2tex, pero funciona como extensión de Inkscape y depende de su biblioteca;
de ahí también el nombre, py-svg2tikz, pues «svg2tikz» está ocupado en PyPI.

## Diseño

El programa tiene tres capas. `document.py` recorre el árbol del SVG, resuelve el estilo y la transformación de cada
elemento y llena un modelo intermedio (`model.py`) cuyos objetos ya están en el espacio de TikZ: centímetros (o la
unidad pedida) y el eje y hacia arriba. `tikz.py` escribe ese modelo. Entre ambos, `shapes.py` reconoce figuras y
`simplify.py` simplifica.

La decisión central fue aplicar todas las transformaciones a las coordenadas, en lugar de copiarlas como scopes de
TikZ. Así el código se lee sin esfuerzo y, sobre todo, una figura se reconoce como tal sin importar por cuántos
grupos haya pasado. Los grupos solo se conservan como scope cuando hacen falta: para un recorte o para la opacidad
de grupo.

La ventana (`gui/`) es una capa más, opcional: no interpreta las opciones por su cuenta, sino que arma con sus
valores los argumentos de la línea de órdenes y los lee con el mismo analizador. Sus valores propios se guardan en
el mismo archivo de configuración, con una tabla `[gui]` que la línea de órdenes pasa por alto.

Los módulos menores: `geometry.py` (matrices, segmentos, arcos), `pathdata.py` (los atributos d y transform),
`css.py` (hojas de estilo), `colors.py` (colores y sus nombres para xcolor), `text.py` (texto y escapes de LaTeX),
`fonts.py` (contornos de letras con fontTools), `options.py` y `cli.py` (la línea de órdenes).

Los trazados se reducen a tres clases de segmento: rectas, cúbicas y arcos elípticos. Un arco se guarda como un
centro y una matriz 2×2, de modo que cualquier transformación afín lo conserva exacto.

## Implementación

Python 3.14, solo con la biblioteca estándar; fontTools, fc-match y PySide6 (la ventana) son opcionales. El paquete
tiene unas 5.700 líneas, con la ventana; con pruebas y herramientas, unas 9.100.

### Arcos

La conversión de los arcos de SVG a su centro sigue el apéndice F.6 de la especificación SVG 1.1. Para escribir un
arco, la matriz se descompone en los ejes de la elipse y su giro: si los ejes son horizontal y vertical, sale como
`arc` de TikZ; si no, como cúbicas. La inversión del eje y cambia el sentido de los arcos, y una elipse girada 90°
pide cambiar los radios y desplazar los ángulos.

### Reconocimiento de figuras

Cada parte cerrada de un trazado se prueba como rectángulo, rectángulo redondeado o elipse; las curvas de Bézier que
no se salen de la elipse de su caja y dan una sola vuelta (los círculos de Inkscape) vuelven a ser `circle`. La
tolerancia depende del tamaño del trazado y de los decimales que se escriben.

### Estilos

El escritor trabaja en dos pasadas: primero cada objeto es una orden con sus opciones (solo las que difieren de
TikZ); después, el grosor, los extremos, las uniones y la letra más frecuentes suben al `tikzpicture`, y las listas
de opciones repetidas se vuelven estilos, con el nombre de su clase de CSS si la comparten; una segunda pasada junta
solo los colores y guiones. Los colores toman los nombres de xcolor o de CSS, con prefijo cuando CSS y xcolor dan
valores distintos al mismo nombre.

### Degradados y marcadores

Los degradados pasan a sombreados de PGF, calculados en el cuadrado normalizado de 50bp que PGF ajusta a la caja del
trazado: para los degradados en unidades de la caja, el resultado es exacto. Si la caja no puede contener el
degradado (uno radial fuera del centro, uno en unidades de usuario y en diagonal), el trazado recorta un rectángulo
con las proporciones del degradado, que es el que se sombrea. Las opacidades distintas de las paradas pasan a un desvanecido
de PGF (*fading*), una imagen gris con las mismas posiciones y el mismo ángulo que el sombreado. Los marcadores pasan a puntas de
arrows.meta, con forma, tamaño, color y dirección leídos de su geometría; el trazado se alarga lo que el marcador
sobresale, y la biblioteca `bending` endereza las puntas en las curvas.

### Velocidad y precisión

Las reglas de CSS se indexan por la última parte de su selector, y cada elemento prueba solo las que pueden valerle:
un archivo de 15.000 trazados con 400 clases pasó de 3,6 a 1,6 segundos. Las cajas de las curvas y los arcos se
calculan exactas, por sus extremos, y no con puntos de muestra. Los decimales dependen del tamaño del dibujo
(`--precision auto`), y los ángulos de los arcos llevan los que pide su radio.

### La ventana

PySide6. Las conversiones y las compilaciones corren en hilos, cada pedido con su número; una respuesta que llega
después de un pedido más nuevo se descarta, y las conversiones tienen un hilo propio para no esperar detrás de
LaTeX. El SVG lo dibuja rsvg-convert o Inkscape (el dibujo de Qt, SVG Tiny, es el último recurso). Los textos están
en inglés y, por `locale/es.xml`, en español, con el módulo de lengua de py-redact.

### Colores y transformaciones

Todos los colores pasan por una sola transformación antes de que el escritor decida nada con ellos (el negro se
omite por ser el de TikZ, pero tras invertir ya no es negro): reemplazos, tono, saturación, brillo, contraste y un
filtro. Pueden escribirse en HTML, rgb, RGB, cmyk o gray, también en los sombreados de PGF. Las transformaciones del
dibujo son una matriz más en la raíz, alrededor del centro del lienzo, así que llegan antes del reconocimiento de
figuras; el texto reflejado se escribe para leerse hacia adelante.

### Simplificación

Ramer–Douglas–Peucker para las poligonales; unión de cúbicas por mínimos cuadrados (método de Schneider), sin
cruzar esquinas; menos decimales y fuera las motas en los niveles altos.

## Validación

Hay 233 pruebas, que corren con `uv run python tools/test.py`: cada archivo en un proceso propio, todos a la vez,
en unos treinta segundos. Comprueban la geometría (matrices, arcos y
sus ángulos tras las transformaciones), la lectura de trazados, colores y CSS, cada elemento y opción de la
conversión por el TikZ que produce, la línea de órdenes (también en paralelo y con archivo de configuración), la ventana (fuera de la pantalla) y sus
textos en español, la
página de manual, los ejemplos de los manuales y las herramientas de publicación (la firma, con una clave hecha
para la prueba). Antes y después de la revisión se compararon, línea por línea, las salidas de los SVG más grandes del
equipo: eran las mismas, salvo los degradados que se corrigieron.

Cada SVG de `tests/data/` se convierte con tres niveles de simplificación y, si está LuaLaTeX, se compila con tres
juegos de opciones. Esos dibujos son, casi todos, los de las pruebas de svg2tikz (GPL 2 o posterior), copiados con
su crédito, más uno propio con la mayor parte de las funciones.

Fuera de las pruebas, `tools/compare.py` dibuja un SVG con Inkscape y su TikZ con LuaLaTeX, lado a lado. Con él se
revisaron todos los dibujos de prueba, y así se hallaron tres fallas de los marcadores: puntas torcidas en las
curvas, puntas que no sobresalían como en SVG y puntas que debían mirar hacia dentro.

## Plataforma

Funciona donde funcione Python 3.14 o posterior: Linux, Windows y macOS. No necesita nada más para convertir. Para
`--text path` hacen falta fontTools y `fc-match` (de fontconfig); para `--check`, una instalación de LaTeX con TikZ
(LuaLaTeX por omisión). La ventana necesita PySide6 (el `python3-pyside6` de Fedora, o el extra `gui`) y, para
dibujar bien el SVG, rsvg-convert o Inkscape. El código que produce necesita TikZ y, si hay flechas o desvanecidos,
las bibliotecas `arrows.meta`, `bending` y `fadings`. No usa internet.

## Ambiente

Fue desarrollado en Fedora 45, con Python 3.14, uv, pytest, ruff, TeX Live 2026, Inkscape 1.4 e ImageMagick.

El código está en Codeberg (https://codeberg.org/nivaca/py-svg2tikz) y en GitHub
(https://github.com/nivaca/py-svg2tikz), donde están también las versiones: rueda, paquete fuente, ZIP y RPM,
firmados. El RPM para Fedora se publica en Copr (nivaca/py-svg2tikz), el paquete en PyPI y cada versión en Zenodo.

La ventana se abre con `py-svg2tikz-gui` (o desde el menú del escritorio, con el RPM). Para instalarlo: `sudo dnf copr enable nivaca/py-svg2tikz && sudo dnf install py-svg2tikz` en Fedora, o
`pipx install py-svg2tikz` (con `[text]` para fontTools). Desde el código: `uv run py-svg2tikz dibujo.svg`.

Las opciones de siempre pueden guardarse en `~/.config/py-svg2tikz/config.toml` (o en otro archivo, con `--config`;
`--reset-defaults` las olvida), y grupos de opciones con nombre, en `~/.config/py-svg2tikz/presets/` (`--preset`,
`--save-preset`; cinco vienen con el programa); un conjunto toma el lugar de los valores guardados;
las demás se dan en la línea de órdenes (`py-svg2tikz --help`, `man py-svg2tikz`). Los manuales de usuario son
`docs/MANUAL_en.pdf` y `docs/MANUAL_es.pdf`, hechos con pdfLaTeX (`tools/manual_examples.py --build`); sus ejemplos
los convierte el programa mismo.

Contacto: nicolasvaughan@proton.me.
