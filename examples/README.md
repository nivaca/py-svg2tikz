Examples
========

*(Español: [README_es.md](README_es.md))*

Fourteen SVG drawings, from the simple to the intricate, to see what py-svg2tikz can do. In each picture, the SVG drawn by Inkscape is on the left and its TikZ drawn by LuaLaTeX on the right; the code is in `tikz/`. The drawings are made by `tools/make_examples.py`, and this page and the pictures by `tools/examples.py --pictures`; the tests convert and compile them all.

## 01. Arcs

The four combinations of an arc's flags on a turned ellipse, a pie chart and a ring of sectors made of arcs, and arcs on turned ellipses: the ones TikZ can write become `arc`, the others Béziers.

```bash
py-svg2tikz 01-arcs.svg -o tikz/01-arcs.tex
```

![Arcs](img/01-arcs.png)

82 lines · [tikz/01-arcs.tex](tikz/01-arcs.tex)

## 02. Bézier curves

A heart, smooth chains of cubics and quadratics (S and T), packed relative path data as minifiers write it, a circle and an ellipse made of four cubics (recognised as `circle` and `ellipse`), and a spiral of arcs.

```bash
py-svg2tikz 02-bezier.svg -o tikz/02-bezier.tex
```

![Bézier curves](img/02-bezier.png)

40 lines · [tikz/02-bezier.tex](tikz/02-bezier.tex)

## 03. A flowchart

Boxes styled by CSS classes become named styles; rounded boxes become `rounded corners`; the arrow marker becomes an arrows.meta tip; the labels are nodes.

```bash
py-svg2tikz 03-flowchart.svg -o tikz/03-flowchart.tex
```

![A flowchart](img/03-flowchart.png)

51 lines · [tikz/03-flowchart.tex](tikz/03-flowchart.tex)

## 04. A chart

A grid, bars with a gradient, a series whose markers are one symbol used twelve times (a `pic`), rotated text. With `--simplify low` the grid lines, which draw alike, become one command.

```bash
py-svg2tikz 04-chart.svg --simplify low -o tikz/04-chart.tex
```

![A chart](img/04-chart.png)

71 lines · [tikz/04-chart.tex](tikz/04-chart.tex)

What the program says:

- simplified (tolerance 0.0087cm): segments 61 -> 61, path commands 10 -> 5

## 05. Transparency

Translucent circles, group opacity (a transparency group), gradients that fade out (PGF fadings, over lines that show through), an off-centre glow, and a star filled by the even-odd rule.

```bash
py-svg2tikz 05-transparency.svg -o tikz/05-transparency.tex
```

![Transparency](img/05-transparency.png)

36 lines · [tikz/05-transparency.tex](tikz/05-transparency.tex)

## 06. Clipping

A union of circles clipping stripes, a clip in bounding-box units inside another clip, and a mask, which is not converted (the program says so in a warning).

```bash
py-svg2tikz 06-clipping.svg -o tikz/06-clipping.tex
```

![Clipping](img/06-clipping.png)

73 lines · [tikz/06-clipping.tex](tikz/06-clipping.tex)

What the program says:

- warning: masks are not supported: the masked content is drawn without its mask

## 07. Symbols

Gears, clouds and houses defined once as symbols and used at several sizes and places; a group of uses used again. Repeated uses become `pic`s.

```bash
py-svg2tikz 07-symbols.svg -o tikz/07-symbols.tex
```

![Symbols](img/07-symbols.png)

82 lines · [tikz/07-symbols.tex](tikz/07-symbols.tex)

## 08. Typography

LaTeX's special characters escaped, mathematics between dollars kept, bold, italic, colour and size inside a line, subscripts and superscripts, accents and Greek letters (as LaTeX commands), anchors, baselines, preserved spaces, rotated text.

```bash
py-svg2tikz 08-typography.svg -o tikz/08-typography.tex
```

![Typography](img/08-typography.png)

26 lines · [tikz/08-typography.tex](tikz/08-typography.tex)

## 09. Transforms

The same tile rotated, skewed, mirrored, given a matrix, nested in four groups, and placed in nested `<svg>` elements with each kind of `preserveAspectRatio`. Mirrored text is set to read forward (with a warning).

```bash
py-svg2tikz 09-transforms.svg -o tikz/09-transforms.tex
```

![Transforms](img/09-transforms.png)

52 lines · [tikz/09-transforms.tex](tikz/09-transforms.tex)

What the program says:

- warning: mirrored text is set unmirrored

## 10. Compound paths and lines

Shapes with holes, by the even-odd rule and by the nonzero rule with parts turning the other way (their directions are kept); dash patterns with offsets; caps, joins and miter limits.

```bash
py-svg2tikz 10-compound.svg -o tikz/10-compound.tex
```

![Compound paths and lines](img/10-compound.png)

39 lines · [tikz/10-compound.tex](tikz/10-compound.tex)

## 11. Generative drawings

A spirograph of 2000 points, a Lissajous curve, a rose, a fractal tree of a thousand lines, a Koch snowflake and a spiral in colours. With `--simplify high` the dense polylines become a few smooth curves.

```bash
py-svg2tikz 11-generative.svg --simplify high -o tikz/11-generative.tex
```

![Generative drawings](img/11-generative.png)

842 lines · [tikz/11-generative.tex](tikz/11-generative.tex)

What the program says:

- simplified (tolerance 0.1245cm): segments 5249 -> 1181, path commands 1039 -> 783

## 12. A traced drawing

What a tracing program gives: noisy outlines with real corners (a square becomes a `rectangle` again), smooth blobs, a letter, dust, a hand-drawn line. `--simplify high --despeckle 1%` keeps the corners, smooths the rest and removes the dust.

```bash
py-svg2tikz 12-traced.svg --simplify high --despeckle 1% -o tikz/12-traced.tex
```

![A traced drawing](img/12-traced.png)

16 lines · [tikz/12-traced.tex](tikz/12-traced.tex)

What the program says:

- simplified (tolerance 0.1108cm): segments 922 -> 32, path commands 6 -> 2, 40 specks removed

## 13. An Inkscape document

Layers (one of them hidden, so left out), millimetres, metadata, Inkscape's stock markers (found by their names), a dashed route, lines of text.

```bash
py-svg2tikz 13-inkscape.svg -o tikz/13-inkscape.tex
```

![An Inkscape document](img/13-inkscape.png)

37 lines · [tikz/13-inkscape.tex](tikz/13-inkscape.tex)

## 14. A drawing program's export

Classes `.st0` to `.st9` as drawing programs write them, an id, `!important`, `inherit`, `currentColor`, a selector that is not understood (a warning).

```bash
py-svg2tikz 14-css-export.svg -o tikz/14-css-export.tex
```

![A drawing program's export](img/14-css-export.png)

42 lines · [tikz/14-css-export.tex](tikz/14-css-export.tex)

What the program says:

- warning: CSS selector not supported, ignored: a:hover
