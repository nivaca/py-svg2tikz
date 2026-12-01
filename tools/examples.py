#!/usr/bin/env python3
"""Hace la galería de examples/: el TikZ de cada dibujo, las imágenes lado a lado y las dos páginas que los muestran.

    uv run python tools/examples.py [--pictures] [--check]

Para cada SVG de examples/ (hechos por tools/make_examples.py) convierte con las opciones que le tocan y escribe
examples/tikz/NOMBRE.tex; con --pictures, además examples/img/NOMBRE.png, el SVG dibujado por Inkscape junto a su
TikZ dibujado por LuaLaTeX (tools/compare.py). Al final escribe examples/README.md y examples/README_es.md con cada
dibujo: qué muestra, la orden, la imagen, y el tamaño del código con sus avisos. --check solo dice si los TikZ
guardados son los que el programa da ahora (lo usan las pruebas).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
HERE = ROOT / "examples"

# NOMBRE: (opciones, título en inglés, en español, qué muestra en inglés, en español)
EXAMPLES = {
    "01-arcs": ([], "Arcs", "Arcos",
                "The four combinations of an arc's flags on a turned ellipse, a pie chart and a ring of sectors made "
                "of arcs, and arcs on turned ellipses: the ones TikZ can write become `arc`, the others Béziers.",
                "Las cuatro combinaciones de banderas de un arco sobre una elipse girada, una tarta y un anillo de "
                "sectores hechos de arcos, y arcos sobre elipses giradas: los que TikZ puede escribir pasan a `arc`, "
                "los demás a Béziers."),
    "02-bezier": ([], "Bézier curves", "Curvas de Bézier",
                  "A heart, smooth chains of cubics and quadratics (S and T), packed relative path data as minifiers "
                  "write it, a circle and an ellipse made of four cubics (recognised as `circle` and `ellipse`), "
                  "and a spiral of arcs.",
                  "Un corazón, cadenas lisas de cúbicas y cuadráticas (S y T), datos de trazado relativos y apretados "
                  "como los escriben los minificadores, un círculo y una elipse hechos de cuatro cúbicas "
                  "(reconocidos como `circle` y `ellipse`) y una espiral de arcos."),
    "03-flowchart": ([], "A flowchart", "Un diagrama de flujo",
                     "Boxes styled by CSS classes become named styles; rounded boxes become `rounded corners`; the "
                     "arrow marker becomes an arrows.meta tip; the labels are nodes.",
                     "Cajas con estilos de clases de CSS, que pasan a estilos con nombre; las cajas redondeadas, a "
                     "`rounded corners`; el marcador de flecha, a una punta de arrows.meta; los rótulos, a nodos."),
    "04-chart": (["--simplify", "low"], "A chart", "Un gráfico",
                 "A grid, bars with a gradient, a series whose markers are one symbol used twelve times (a `pic`), "
                 "rotated text. With `--simplify low` the grid lines, which draw alike, become one command.",
                 "Una rejilla, barras con degradado, una serie cuyas marcas son un símbolo usado doce veces (un "
                 "`pic`), texto girado. Con `--simplify low` las líneas de la rejilla, que dibujan igual, pasan a "
                 "una sola orden."),
    "05-transparency": ([], "Transparency", "Transparencias",
                        "Translucent circles, group opacity (a transparency group), gradients that fade out (PGF "
                        "fadings, over lines that show through), an off-centre glow, and a star filled by the "
                        "even-odd rule.",
                        "Círculos translúcidos, opacidad de grupo (un transparency group), degradados que se "
                        "desvanecen (desvanecidos de PGF, sobre líneas que se ven a través), un brillo fuera del "
                        "centro y una estrella rellena con la regla par-impar."),
    "06-clipping": ([], "Clipping", "Recortes",
                    "A union of circles clipping stripes, a clip in bounding-box units inside another clip, and a "
                    "mask that punches a hole, which becomes a TikZ fading.",
                    "Una unión de círculos que recorta franjas, un recorte en unidades de la caja dentro de otro "
                    "recorte, y una máscara que hace un agujero, que pasa a una atenuación (fading) de TikZ."),
    "07-symbols": ([], "Symbols", "Símbolos",
                   "Gears, clouds and houses defined once as symbols and used at several sizes and places; a group "
                   "of uses used again. Repeated uses become `pic`s.",
                   "Engranajes, nubes y casas definidos una vez como símbolos y usados en varios tamaños y lugares; "
                   "un grupo de usos usado de nuevo. Los usos repetidos pasan a `pic`."),
    "08-typography": ([], "Typography", "Tipografía",
                      "LaTeX's special characters escaped, mathematics between dollars kept, bold, italic, colour "
                      "and size inside a line, subscripts and superscripts, accents and Greek letters (as LaTeX "
                      "commands), anchors, baselines, preserved spaces, rotated text.",
                      "Los caracteres especiales de LaTeX escapados, las matemáticas entre dólares conservadas, "
                      "negrita, cursiva, color y tamaño dentro de una línea, subíndices y superíndices, acentos y "
                      "letras griegas (como órdenes de LaTeX), anclas, líneas de base, espacios conservados, texto "
                      "girado."),
    "09-transforms": ([], "Transforms", "Transformaciones",
                      "The same tile rotated, skewed, mirrored, given a matrix, nested in four groups, and placed in "
                      "nested `<svg>` elements with each kind of `preserveAspectRatio`. Mirrored text is set to "
                      "read forward (with a warning).",
                      "La misma baldosa girada, inclinada, reflejada, con una matriz, dentro de cuatro grupos, y "
                      "puesta en `<svg>` anidados con cada clase de `preserveAspectRatio`. El texto reflejado se "
                      "escribe para leerse hacia adelante (con un aviso)."),
    "10-compound": ([], "Compound paths and lines", "Trazados compuestos y líneas",
                    "Shapes with holes, by the even-odd rule and by the nonzero rule with parts turning the other "
                    "way (their directions are kept); dash patterns with offsets; caps, joins and miter limits.",
                    "Figuras con agujeros, por la regla par-impar y por la regla nonzero con partes que giran al "
                    "revés (su sentido se conserva); guiones con desplazamiento; extremos, uniones y límites de "
                    "inglete."),
    "11-generative": (["--simplify", "high"], "Generative drawings", "Dibujos generados",
                      "A spirograph of 2000 points, a Lissajous curve, a rose, a fractal tree of a thousand lines, "
                      "a Koch snowflake and a spiral in colours. With `--simplify high` the dense polylines become "
                      "a few smooth curves.",
                      "Un espirógrafo de 2000 puntos, una curva de Lissajous, una rosa, un árbol fractal de mil "
                      "líneas, un copo de Koch y una espiral de colores. Con `--simplify high` las poligonales "
                      "densas pasan a unas pocas curvas lisas."),
    "12-traced": (["--simplify", "high", "--despeckle", "1%"], "A traced drawing", "Un calco",
                  "What a tracing program gives: noisy outlines with real corners (a square becomes a `rectangle` "
                  "again), smooth blobs, a letter, dust, a hand-drawn line. `--simplify high --despeckle 1%` keeps "
                  "the corners, smooths the rest and removes the dust.",
                  "Lo que da un programa de calco: contornos con ruido y esquinas de verdad (un cuadrado vuelve a "
                  "ser un `rectangle`), manchas lisas, una letra, polvo, una línea a mano. `--simplify high "
                  "--despeckle 1%` conserva las esquinas, alisa lo demás y quita el polvo."),
    "13-inkscape": ([], "An Inkscape document", "Un documento de Inkscape",
                    "Layers (one of them hidden, so left out), millimetres, metadata, Inkscape's stock markers "
                    "(found by their names), a dashed route, lines of text.",
                    "Capas (una oculta, que queda fuera), milímetros, metadatos, los marcadores de Inkscape "
                    "(hallados por su nombre), una ruta con guiones, líneas de texto."),
    "14-css-export": ([], "A drawing program's export", "La exportación de un programa de dibujo",
                      "Classes `.st0` to `.st9` as drawing programs write them, an id, `!important`, `inherit`, "
                      "`currentColor`, a selector that is not understood (a warning).",
                      "Clases `.st0` a `.st9` como las escriben los programas de dibujo, un id, `!important`, "
                      "`inherit`, `currentColor`, un selector que no se entiende (un aviso)."),
}


def convert(name: str, options: list[str]) -> tuple[str, list[str]]:
    """The TikZ of an example and the messages of the command line (warnings and notes)."""
    import contextlib
    import io

    from py_svg2tikz.cli import main

    out = HERE / "tikz" / f".{name}.tmp"
    out.parent.mkdir(exist_ok=True)
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        status = main([str(HERE / f"{name}.svg"), "--no-config", "-o", str(out), *options])
    if status != 0:
        raise SystemExit(f"examples.py: {name}.svg did not convert:\n{err.getvalue()}")
    code = out.read_text(encoding="utf-8")
    out.unlink()
    messages = [line.split(": ", 2)[-1] for line in err.getvalue().splitlines() if line.startswith("py-svg2tikz:")]
    # (la cabecera dice de dónde vino: el nombre, no la ruta de esta máquina)
    code = code.replace(f"from {HERE / name}.svg", f"from {name}.svg")
    return code, messages


def pictures(names):
    sys.path.insert(0, str(ROOT / "tools"))
    import compare

    (HERE / "img").mkdir(exist_ok=True)
    for name in names:
        options = EXAMPLES[name][0]
        compare.main([str(HERE / f"{name}.svg"), "-o", str(HERE / "img" / f"{name}.png"), "--width", "600",
                      "--", *options])


def page(lang: str, results: dict) -> str:
    es = lang == "es"
    lines = ["Ejemplos" if es else "Examples", "========", ""]
    lines.append("*(English: [README.md](README.md))*" if es else "*(Español: [README_es.md](README_es.md))*")
    lines.append("")
    if es:
        lines += ["Catorce dibujos SVG, de los sencillos a los enrevesados, para ver lo que py-svg2tikz sabe hacer. "
                  "En cada imagen, a la izquierda el SVG dibujado por Inkscape y a la derecha su TikZ dibujado por "
                  "LuaLaTeX; el código está en `tikz/`. Los dibujos los hace `tools/make_examples.py`, y esta página "
                  "y las imágenes `tools/examples.py --pictures`; las pruebas convierten y compilan todos.", ""]
    else:
        lines += ["Fourteen SVG drawings, from the simple to the intricate, to see what py-svg2tikz can do. In each "
                  "picture, the SVG drawn by Inkscape is on the left and its TikZ drawn by LuaLaTeX on the right; "
                  "the code is in `tikz/`. The drawings are made by `tools/make_examples.py`, and this page and "
                  "the pictures by `tools/examples.py --pictures`; the tests convert and compile them all.", ""]
    for name, (options, title_en, title_es, what_en, what_es) in EXAMPLES.items():
        code, messages = results[name]
        title = title_es if es else title_en
        lines += [f"## {name[:2]}. {title}", "", what_es if es else what_en, ""]
        command = " ".join(["py-svg2tikz", f"{name}.svg", *options, "-o", f"tikz/{name}.tex"])
        lines += ["```bash", command, "```", "", f"![{title}](img/{name}.png)", ""]
        size = f"{code.count(chr(10))} " + ("líneas" if es else "lines")
        details = [size, f"[tikz/{name}.tex](tikz/{name}.tex)"]
        lines.append(" · ".join(details))
        if messages:
            lines.append("")
            label = "Lo que dice el programa:" if es else "What the program says:"
            lines.append(label)
            lines.append("")
            lines += [f"- {m}" for m in messages]
        lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tools/examples.py", description="Make the gallery of examples/.")
    ap.add_argument("--pictures", action="store_true", help="also draw the pictures (needs Inkscape and LaTeX)")
    ap.add_argument("--check", action="store_true", help="only say whether the TikZ files are up to date")
    args = ap.parse_args(argv)
    results = {name: convert(name, spec[0]) for name, spec in EXAMPLES.items()}
    files = {HERE / "tikz" / f"{name}.tex": code for name, (code, _) in results.items()}
    files[HERE / "README.md"] = page("en", results)
    files[HERE / "README_es.md"] = page("es", results)
    if args.check:
        stale = [p.name for p, text in files.items() if not p.is_file() or p.read_text(encoding="utf-8") != text]
        print("up to date" if not stale else f"out of date: {', '.join(stale)} (run tools/examples.py)")
        return 1 if stale else 0
    for path, text in files.items():
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
    print(f"Wrote examples/tikz/ ({len(results)} files), examples/README.md, examples/README_es.md")
    if args.pictures:
        pictures(EXAMPLES)
        print("Wrote examples/img/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
