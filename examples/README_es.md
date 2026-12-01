Ejemplos
========

*(English: [README.md](README.md))*

Catorce dibujos SVG, de los sencillos a los enrevesados, para ver lo que py-svg2tikz sabe hacer. En cada imagen, a la izquierda el SVG dibujado por Inkscape y a la derecha su TikZ dibujado por LuaLaTeX; el código está en `tikz/`. Los dibujos los hace `tools/make_examples.py`, y esta página y las imágenes `tools/examples.py --pictures`; las pruebas convierten y compilan todos.

## 01. Arcos

Las cuatro combinaciones de banderas de un arco sobre una elipse girada, una tarta y un anillo de sectores hechos de arcos, y arcos sobre elipses giradas: los que TikZ puede escribir pasan a `arc`, los demás a Béziers.

```bash
py-svg2tikz 01-arcs.svg -o tikz/01-arcs.tex
```

![Arcos](img/01-arcs.png)

82 líneas · [tikz/01-arcs.tex](tikz/01-arcs.tex)

## 02. Curvas de Bézier

Un corazón, cadenas lisas de cúbicas y cuadráticas (S y T), datos de trazado relativos y apretados como los escriben los minificadores, un círculo y una elipse hechos de cuatro cúbicas (reconocidos como `circle` y `ellipse`) y una espiral de arcos.

```bash
py-svg2tikz 02-bezier.svg -o tikz/02-bezier.tex
```

![Curvas de Bézier](img/02-bezier.png)

40 líneas · [tikz/02-bezier.tex](tikz/02-bezier.tex)

## 03. Un diagrama de flujo

Cajas con estilos de clases de CSS, que pasan a estilos con nombre; las cajas redondeadas, a `rounded corners`; el marcador de flecha, a una punta de arrows.meta; los rótulos, a nodos.

```bash
py-svg2tikz 03-flowchart.svg -o tikz/03-flowchart.tex
```

![Un diagrama de flujo](img/03-flowchart.png)

51 líneas · [tikz/03-flowchart.tex](tikz/03-flowchart.tex)

## 04. Un gráfico

Una rejilla, barras con degradado, una serie cuyas marcas son un símbolo usado doce veces (un `pic`), texto girado. Con `--simplify low` las líneas de la rejilla, que dibujan igual, pasan a una sola orden.

```bash
py-svg2tikz 04-chart.svg --simplify low -o tikz/04-chart.tex
```

![Un gráfico](img/04-chart.png)

71 líneas · [tikz/04-chart.tex](tikz/04-chart.tex)

Lo que dice el programa:

- simplified (tolerance 0.0087cm): segments 61 -> 61, path commands 10 -> 5

## 05. Transparencias

Círculos translúcidos, opacidad de grupo (un transparency group), degradados que se desvanecen (desvanecidos de PGF, sobre líneas que se ven a través), un brillo fuera del centro y una estrella rellena con la regla par-impar.

```bash
py-svg2tikz 05-transparency.svg -o tikz/05-transparency.tex
```

![Transparencias](img/05-transparency.png)

36 líneas · [tikz/05-transparency.tex](tikz/05-transparency.tex)

## 06. Recortes

Una unión de círculos que recorta franjas, un recorte en unidades de la caja dentro de otro recorte, y una máscara, que no se convierte (el programa lo avisa).

```bash
py-svg2tikz 06-clipping.svg -o tikz/06-clipping.tex
```

![Recortes](img/06-clipping.png)

73 líneas · [tikz/06-clipping.tex](tikz/06-clipping.tex)

Lo que dice el programa:

- warning: masks are not supported: the masked content is drawn without its mask

## 07. Símbolos

Engranajes, nubes y casas definidos una vez como símbolos y usados en varios tamaños y lugares; un grupo de usos usado de nuevo. Los usos repetidos pasan a `pic`.

```bash
py-svg2tikz 07-symbols.svg -o tikz/07-symbols.tex
```

![Símbolos](img/07-symbols.png)

82 líneas · [tikz/07-symbols.tex](tikz/07-symbols.tex)

## 08. Tipografía

Los caracteres especiales de LaTeX escapados, las matemáticas entre dólares conservadas, negrita, cursiva, color y tamaño dentro de una línea, subíndices y superíndices, acentos y letras griegas (como órdenes de LaTeX), anclas, líneas de base, espacios conservados, texto girado.

```bash
py-svg2tikz 08-typography.svg -o tikz/08-typography.tex
```

![Tipografía](img/08-typography.png)

26 líneas · [tikz/08-typography.tex](tikz/08-typography.tex)

## 09. Transformaciones

La misma baldosa girada, inclinada, reflejada, con una matriz, dentro de cuatro grupos, y puesta en `<svg>` anidados con cada clase de `preserveAspectRatio`. El texto reflejado se escribe para leerse hacia adelante (con un aviso).

```bash
py-svg2tikz 09-transforms.svg -o tikz/09-transforms.tex
```

![Transformaciones](img/09-transforms.png)

52 líneas · [tikz/09-transforms.tex](tikz/09-transforms.tex)

Lo que dice el programa:

- warning: mirrored text is set unmirrored

## 10. Trazados compuestos y líneas

Figuras con agujeros, por la regla par-impar y por la regla nonzero con partes que giran al revés (su sentido se conserva); guiones con desplazamiento; extremos, uniones y límites de inglete.

```bash
py-svg2tikz 10-compound.svg -o tikz/10-compound.tex
```

![Trazados compuestos y líneas](img/10-compound.png)

39 líneas · [tikz/10-compound.tex](tikz/10-compound.tex)

## 11. Dibujos generados

Un espirógrafo de 2000 puntos, una curva de Lissajous, una rosa, un árbol fractal de mil líneas, un copo de Koch y una espiral de colores. Con `--simplify high` las poligonales densas pasan a unas pocas curvas lisas.

```bash
py-svg2tikz 11-generative.svg --simplify high -o tikz/11-generative.tex
```

![Dibujos generados](img/11-generative.png)

842 líneas · [tikz/11-generative.tex](tikz/11-generative.tex)

Lo que dice el programa:

- simplified (tolerance 0.1245cm): segments 5249 -> 1181, path commands 1039 -> 783

## 12. Un calco

Lo que da un programa de calco: contornos con ruido y esquinas de verdad (un cuadrado vuelve a ser un `rectangle`), manchas lisas, una letra, polvo, una línea a mano. `--simplify high --despeckle 1%` conserva las esquinas, alisa lo demás y quita el polvo.

```bash
py-svg2tikz 12-traced.svg --simplify high --despeckle 1% -o tikz/12-traced.tex
```

![Un calco](img/12-traced.png)

16 líneas · [tikz/12-traced.tex](tikz/12-traced.tex)

Lo que dice el programa:

- simplified (tolerance 0.1108cm): segments 922 -> 32, path commands 6 -> 2, 40 specks removed

## 13. Un documento de Inkscape

Capas (una oculta, que queda fuera), milímetros, metadatos, los marcadores de Inkscape (hallados por su nombre), una ruta con guiones, líneas de texto.

```bash
py-svg2tikz 13-inkscape.svg -o tikz/13-inkscape.tex
```

![Un documento de Inkscape](img/13-inkscape.png)

37 líneas · [tikz/13-inkscape.tex](tikz/13-inkscape.tex)

## 14. La exportación de un programa de dibujo

Clases `.st0` a `.st9` como las escriben los programas de dibujo, un id, `!important`, `inherit`, `currentColor`, un selector que no se entiende (un aviso).

```bash
py-svg2tikz 14-css-export.svg -o tikz/14-css-export.tex
```

![La exportación de un programa de dibujo](img/14-css-export.png)

42 líneas · [tikz/14-css-export.tex](tikz/14-css-export.tex)

Lo que dice el programa:

- warning: CSS selector not supported, ignored: a:hover
