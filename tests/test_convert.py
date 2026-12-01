"""Pruebas de la conversión entera: cada clase de elemento y cada opción, mirando el TikZ que sale."""

import math
import re

import pytest
from conftest import svg, tikz, tikz_warn

from py_svg2tikz import convert
from py_svg2tikz.options import Options

# Con pt y la escala de 72.27/96, un px de SVG es 0.75 pt... más claro: cm por omisión, comparamos por patrones


def test_rect_becomes_rectangle():
    out = tikz('<rect x="10" y="10" width="20" height="10" fill="red"/>', unit="pt", precision=2)
    assert re.search(r"\\fill\[red\] \(7\.53,60\.23\) rectangle \(22\.58,67\.75\);", out)


def test_rounded_rect_and_circle_and_ellipse():
    out = tikz('<rect x="10" y="10" width="40" height="20" rx="5" fill="none" stroke="black"/>'
               '<circle cx="50" cy="50" r="10" fill="none" stroke="black"/>'
               '<ellipse cx="50" cy="80" rx="20" ry="5" fill="none" stroke="black"/>')
    assert "rounded corners=0.132cm" in out
    assert "circle[radius=0.265]" in out
    assert "ellipse[x radius=0.529, y radius=0.132]" in out


def test_rotated_ellipse_uses_rotate_around():
    out = tikz('<ellipse cx="50" cy="50" rx="20" ry="5" transform="rotate(30 50 50)" fill="blue"/>')
    assert "rotate around={-30:(1.323,1.323)}" in out


def test_bezier_circle_is_recognised():
    d = ("M 30,50 C 30,38.954 38.954,30 50,30 C 61.046,30 70,38.954 70,50 "
         "C 70,61.046 61.046,70 50,70 C 38.954,70 30,61.046 30,50 Z")
    assert "circle[radius=0.529]" in tikz(f'<path d="{d}"/>')
    assert "circle" not in tikz(f'<path d="{d}"/>', shapes=False)


def test_rotated_rectangle_stays_a_polygon():
    out = tikz('<rect x="10" y="10" width="20" height="10" transform="rotate(10)"/>')
    assert "rectangle" not in out and "-- cycle" in out


def test_arcs_are_written_as_arc():
    out = tikz('<path d="M10 50 A 20 20 0 0 1 50 50" fill="none" stroke="black"/>')
    assert re.search(r"arc\[start angle=180, end angle=0, radius=0\.529\]", out)


def test_style_factoring_and_hoisting():
    body = "".join(f'<rect x="{i * 10}" y="0" width="5" height="5" fill="#123456" stroke="navy" '
                   f'stroke-width="2" class="cell"/>' for i in range(4))
    out = tikz(body)
    assert "cell/.style={draw=navy, fill=c123456}" in out
    assert "line width=1.51pt" in out.split("\n")[3] or "line width=1.51pt," in out
    assert out.count("\\filldraw[cell]") == 4
    out = tikz(body, styles=False)
    assert "/.style" not in out


def test_defaults_left_out():
    out = tikz('<path d="M0 0 L 10 10" stroke="black"/>')
    assert re.search(r"\\draw\[line width=0\.75pt\] \(0,2\.646\) -- \(0\.265,2\.381\);", out)


def test_dash_cap_join_opacity_evenodd():
    out = tikz('<path d="M0 0 L 50 50 L 50 0" fill="none" stroke="red" stroke-dasharray="4,2" '
               'stroke-linecap="round" stroke-linejoin="bevel" stroke-opacity="0.5"/>'
               '<path d="M0 0 H 90 V 90 H 0 Z M 10 10 H 20 V 20 H 10 Z" fill-rule="evenodd" fill="blue" '
               'opacity="0.3"/>', hoist=False)
    assert "dash pattern=on 3.01pt off 1.51pt" in out
    assert "line cap=round" in out and "line join=bevel" in out and "draw opacity=0.5" in out
    assert "even odd rule" in out and "opacity=0.3" in out


def test_css_and_inheritance():
    out = tikz('<style>.x{fill:orange} g rect{stroke:purple}</style>'
               '<g fill="green" stroke-width="4"><rect class="x" width="10" height="10"/>'
               '<rect x="20" width="10" height="10" style="fill:inherit"/></g>')
    assert "draw=violet, fill=svgorange" in out
    assert "fill=svggreen" in out


def test_transparent_group_and_clip():
    out = tikz('<defs><clipPath id="c"><rect width="50" height="50"/></clipPath></defs>'
               '<g opacity="0.5" clip-path="url(#c)"><circle cx="20" cy="20" r="30"/><rect width="5" '
               'height="5" fill="red"/></g>')
    assert "\\begin{scope}[transparency group, opacity=0.5]" in out
    assert re.search(r"\\clip \(0,1\.323\) rectangle \(1\.323,2\.646\);", out)


def test_gradients():
    out = tikz('<defs><linearGradient id="g"><stop offset="0" stop-color="red"/>'
               '<stop offset="1" stop-color="blue"/></linearGradient>'
               '<radialGradient id="r"><stop offset="0" stop-color="white"/><stop offset="1" stop-color="black"/>'
               '</radialGradient></defs><rect width="50" height="20" fill="url(#g)"/>'
               '<circle cx="70" cy="70" r="20" fill="url(#r)"/>')
    assert "\\pgfdeclareverticalshading{svgshade1}{100bp}{rgb(0bp)=(1,0,0); rgb(25bp)=(1,0,0); " \
           "rgb(75bp)=(0,0,1); rgb(100bp)=(0,0,1)}" in out
    assert "\\shade[shading=svgshade1, shading angle=-90]" in out
    assert "\\pgfdeclareradialshading{svgshade2}" in out
    flat = tikz('<defs><linearGradient id="g"><stop offset="0" stop-color="red"/>'
                '<stop offset="1" stop-color="blue"/></linearGradient></defs>'
                '<rect width="50" height="20" fill="url(#g)"/>', gradients="flat")
    assert "shading" not in flat and "\\fill[violet]" in flat


def test_markers_become_tips():
    out = tikz('<defs><marker id="m" orient="auto" markerWidth="4" markerHeight="4" refX="0" refY="2">'
               '<path d="M0,0 L4,2 L0,4 Z"/></marker></defs>'
               '<path d="M10 10 L 90 10" stroke="black" stroke-width="2" marker-end="url(#m)"/>')
    assert "\\usetikzlibrary{arrows.meta}" not in out  # (sin cabecera)
    assert re.search(r"-\{Triangle\[length=\d", out)
    assert "-{Triangle" in tikz('<defs><marker id="m" orient="auto"><path d="M0,0 L4,2 L0,4 Z"/></marker></defs>'
                                '<line x1="0" y1="0" x2="50" y2="0" stroke="red" marker-end="url(#m)"/>',
                                markers="arrows")
    out = tikz('<defs><marker id="m"><path d="M0,0 L4,2 L0,4 Z"/></marker></defs>'
               '<line x1="0" y1="0" x2="50" y2="0" stroke="red" marker-end="url(#m)"/>', markers="ignore")
    assert "Triangle" not in out


def test_reversed_marker():
    out = tikz('<defs><marker id="m" orient="auto"><path d="M4,0 L0,2 L4,4 Z"/></marker></defs>'
               '<line x1="0" y1="0" x2="50" y2="0" stroke="black" marker-end="url(#m)"/>')
    assert "reversed" in out


def test_text_nodes():
    out = tikz('<text x="10" y="50" font-family="Arial" font-size="16" font-weight="bold">50% &amp; $x_1$ '
               '<tspan font-style="italic" fill="red">it</tspan></text>'
               '<text x="90" y="90" text-anchor="end" transform="rotate(-90 90 90)">#up</text>')
    assert "every node/.style={inner sep=0pt, outer sep=0pt" in out
    assert "50\\% \\& $x_1$ \\textcolor{red}{{\\itshape it}}" in out
    assert "\\sffamily\\bfseries" in out
    assert "anchor=base east" in out and "rotate=90" in out and "\\#up" in out


def test_text_lines_of_inkscape_are_separate_nodes():
    out = tikz('<text x="10" y="20"><tspan x="10" y="20">One</tspan><tspan x="10" y="40">Two</tspan></text>')
    assert out.count("\\node") == 2


def test_text_modes():
    body = '<text x="10" y="50">a_b $c_d$</text>'
    assert "a\\_b $c_d$" in tikz(body)
    assert "a\\_b \\$c\\_d\\$" in tikz(body, text_mode="escape")
    assert "a_b $c_d$" in tikz(body, text_mode="raw")
    out = tikz('<g data-texmode="raw"><text x="1" y="5">\\emph{x}</text></g><text x="1" y="50">\\y</text>',
               text_mode="escape", text_mode_attribute="data-texmode")
    assert "\\emph{x}" in out and "\\textbackslash{}y" in out


def test_font_size_modes():
    body = '<text x="10" y="50" font-size="16">x</text>'
    assert "\\fontsize{12.04}{14.45}\\selectfont" in tikz(body)
    assert "\\large" in tikz(body, font_size="latex")
    assert "fontsize" not in tikz(body, font_size="none")


def test_superscript():
    body = '<text x="10" y="50">E=mc<tspan baseline-shift="super">2</tspan></text>'
    assert "\\textsuperscript{2}" in tikz(body)
    assert "$^{2}$" in tikz(body, subsup="math")


def test_use_becomes_pic():
    body = ('<defs><g id="dot"><circle r="3" fill="red"/></g></defs>'
            '<use xlink:href="#dot" x="10" y="10"/><use xlink:href="#dot" x="30" y="10"/>')
    out = tikz(body)
    assert "dot/.pic={" in out and out.count("\\pic at") == 2
    out = tikz(body, pics=False)
    assert "\\pic" not in out and out.count("circle") == 2


def test_hidden_and_unsupported():
    out, warnings = tikz_warn('<rect width="5" height="5" display="none"/><g style="display:none"><rect/></g>'
                              '<rect width="5" height="5" visibility="hidden"/>'
                              '<rect width="9" height="9" filter="url(#f)"/>')
    assert out.count("rectangle") == 1
    assert any("filters" in w for w in warnings)


def test_size_origin_and_unit():
    body = '<rect x="0" y="0" width="100" height="50" fill="red"/>'
    assert "(0,2.5) rectangle (8,6.5)" not in tikz(body)
    out = tikz(body, width=8.0)
    assert "(0,4) rectangle (8,8)" in out
    out = tikz(body, origin="drawing")
    assert "(0,0) rectangle (2.646,1.323)" in out
    out = tikz(body, unit="mm", precision=1)
    assert "x=1mm, y=1mm" in out and "(0,13.2) rectangle (26.5,26.5)" in out
    assert "\\useasboundingbox (0,0) rectangle (2.646,2.646);" in tikz(body, bbox="canvas")


def test_line_widths_scale_or_not():
    body = '<path d="M0 0 L 10 0" stroke="black" stroke-width="4"/>'
    assert "line width=6.02pt" in tikz(body, scale=2)
    assert "line width=3.01pt" in tikz(body, scale=2, scale_lines=False)


def test_only_id_and_viewbox():
    data = svg('<g transform="translate(50,50)"><rect id="r" width="10" height="10"/></g><circle r="5"/>',
               extra='')
    code, _ = convert(data, Options(only_id="r", header=False))
    assert "circle" not in code and "(0,0) rectangle (0.265,0.265)" in code
    with pytest.raises(ValueError):
        convert(data, Options(only_id="nope"))


def test_simplify_levels_shorten_the_code():
    import math

    pts = " ".join(f"{50 + 40 * math.cos(t / 50):.3f},{50 + 40 * math.sin(t / 37) + 0.05 * (t % 3):.3f}"
                   for t in range(300))
    body = f'<polyline points="{pts}" fill="none" stroke="black"/>'
    sizes = [len(tikz(body, simplify=level)) for level in ("none", "low", "medium", "high", "extreme")]
    assert sizes == sorted(sizes, reverse=True) and sizes[-1] < sizes[0] / 4


def test_simplify_merges_curves():
    # Un arco partido en ocho cúbicas: con medium vuelve a ser pocas
    d = "M 10 50 " + " ".join(f"A 40 40 0 0 1 {50 - 40 * __import__('math').cos((k + 1) * 3.14159 / 8):.4f} "
                              f"{50 - 40 * __import__('math').sin((k + 1) * 3.14159 / 8):.4f}" for k in range(8))
    from py_svg2tikz.pathdata import parse_path

    assert len(parse_path(d)[0].segments) == 8
    out = tikz(f'<path d="{d}" fill="none" stroke="black"/>', simplify="medium")
    assert out.count("arc[") + out.count(".. controls") <= 8


def test_code_only_and_inline_colors():
    from py_svg2tikz.cli import code_only

    out = code_only(tikz('<rect width="5" height="5" fill="#abcdef"/>', colors="inline", styles=False,
                         hoist=False))
    assert out.startswith("\\fill[fill={rgb,255:red,171;green,205;blue,239}]")


def test_bad_svg():
    from py_svg2tikz.document import SVGError

    with pytest.raises(SVGError):
        convert(b"<svg><rect></svg>")
    with pytest.raises(SVGError):
        convert(b'<html xmlns="http://www.w3.org/2000/svg"/>')
    with pytest.raises(SVGError):
        convert(b'<!DOCTYPE svg [<!ENTITY a "b">]><svg/>')


def test_standalone():
    out = tikz('<rect width="5" height="5"/>', standalone=True)
    assert out.startswith("\\documentclass[tikz,border=1pt]{standalone}") and out.endswith("\\end{document}\n")


def test_automatic_precision():
    from py_svg2tikz.tikz import auto_precision

    assert [auto_precision(s) for s in (0.5, 2.6, 10, 30, 300)] == [4, 3, 3, 2, 1]
    out, _ = convert(svg('<rect x="1.23456" y="0" width="10" height="10"/>', 20, 20),
                     Options(header=False, origin="canvas"))
    assert "(0.0327," in out  # (0,53 cm de lienzo: 4 decimales)


def test_arc_angles_get_enough_decimals():
    big = tikz('<path d="M0 50 A 5000 5000 0 0 1 100 49" fill="none" stroke="black"/>', unit="mm")
    angles = re.search(r"start angle=(-?[\d.]+)", big).group(1)
    assert len(angles.split(".")[1]) >= 3


def test_offcentre_radial_is_clipped_and_exact():
    out = tikz('<defs><radialGradient id="r" cx="0.2" cy="0.3" r="0.4"><stop offset="0" stop-color="red"/>'
               '<stop offset="1" stop-color="blue"/></radialGradient></defs>'
               '<rect x="10" y="10" width="80" height="40" fill="url(#r)" stroke="black"/>')
    assert "\\clip (0.265,1.323) rectangle (2.381,2.381);" in out
    assert re.search(r"\\shade\[shading=svgshade1\] \(-?[\d.]+,-?[\d.]+\) rectangle", out)
    assert "\\draw[line width=0.75pt, miter limit=4] (0.265,1.323) rectangle (2.381,2.381);" in out


def test_userspace_linear_on_wide_box_is_clipped():
    body = ('<defs><linearGradient id="g" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="50" y2="50">'
            '<stop offset="0" stop-color="red"/><stop offset="1" stop-color="blue"/></linearGradient></defs>'
            '<rect width="100" height="20" fill="url(#g)"/>')
    assert "\\clip" in tikz(body)
    # En unidades de la caja (lo de siempre) no hace falta
    assert "\\clip" not in tikz(body.replace(' gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="50" y2="50"',
                                             ' x2="1" y2="1"'))


def test_options_are_validated():
    with pytest.raises(ValueError, match="unit must be one of"):
        Options(unit="furlong").validate()
    with pytest.raises(ValueError):
        convert(svg("<rect/>"), Options(simplify="ultra"))


def test_picture_options():
    assert "scale=0.5, transform shape" in tikz('<rect width="5" height="5"/>',
                                               picture_options="scale=0.5, transform shape")


def test_convert_file(tmp_path):
    from py_svg2tikz import convert_file

    p = tmp_path / "a.svg"
    p.write_bytes(svg('<circle cx="5" cy="5" r="4"/>'))
    code, warnings = convert_file(p, output=tmp_path / "a.tex", unit="mm", header=False)
    assert "x=1mm, y=1mm" in code and (tmp_path / "a.tex").read_text() == code and warnings == []


def test_cropped_to_the_drawing_by_default():
    data = svg('<rect x="40" y="30" width="20" height="10" fill="red"/>', 200, 100)
    out, _ = convert(data, Options(header=False, precision=3))
    assert "\\fill[red] (0,0) rectangle (0.529,0.265);" in out and "useasboundingbox" not in out
    out, _ = convert(data, Options(header=False, precision=3, keep_canvas=True))
    assert "\\useasboundingbox (0,0) rectangle (5.292,2.646);" in out
    assert "\\fill[red] (1.058,1.588) rectangle (1.587,1.852);" in out
    # Lo que se pida explícitamente manda sobre keep_canvas
    out, _ = convert(data, Options(header=False, precision=3, keep_canvas=True, bbox="drawing"))
    assert "useasboundingbox" not in out and "(1.058,1.588)" in out


def test_varying_opacity_becomes_a_fading():
    body = ('<defs><linearGradient id="g"><stop offset="0" stop-color="navy"/>'
            '<stop offset="1" stop-color="navy" stop-opacity="0"/></linearGradient></defs>'
            '<rect width="50" height="20" fill="url(#g)"/>')
    out, warnings = tikz_warn(body)
    assert "\\pgfdeclarefading{svgfade1}{\\pgfuseshading{svgshade2}}" in out
    assert "rgb(0bp)=(1,1,1); rgb(25bp)=(1,1,1); rgb(75bp)=(0,0,0); rgb(100bp)=(0,0,0)" in out
    assert "path fading=svgfade1, fading angle=-90" in out and not warnings
    out, warnings = tikz_warn(body, gradients="flat")
    assert "fading" not in out and any("varying opacity" in w for w in warnings)


def test_color_settings_change_every_colour():
    body = ('<defs><linearGradient id="g"><stop offset="0" stop-color="white"/><stop offset="1" stop-color="red"/>'
            '</linearGradient></defs><rect width="10" height="10" fill="url(#g)" stroke="black"/>'
            '<path d="M0 50 H 90" stroke="black"/><text x="5" y="90" fill="blue">t</text>')
    out = tikz(body, color_filter="invert")
    # El negro ya no es el color por omisión: se escribe; el degradado y el texto, invertidos
    assert "\\draw[white]" in out and "rgb(0bp)=(0,0,0)" in out and "text=yellow" in out
    out = tikz(body, color_model="cmyk", replace_colors=("blue=green",))
    assert "cmyk(0bp)=(0,0,0,0)" in out and "text=svggreen" in out


def test_mirror_rotate_and_stretch_keep_shapes():
    body = '<rect x="10" y="10" width="40" height="20" fill="red"/><circle cx="70" cy="70" r="10"/>'
    plain = tikz(body, origin="canvas")
    mirrored = tikz(body, origin="canvas", mirror="horizontal")
    assert "(0.265,1.852) rectangle (1.323,2.381)" in plain
    assert "(1.323,1.852) rectangle (2.381,2.381)" in mirrored
    turned = tikz(body, rotate=90)
    assert "rectangle" in turned and "circle[radius=0.265]" in turned
    stretched = tikz(body, stretch_x=2)
    assert "ellipse[x radius=0.529, y radius=0.265]" in stretched
    skewed = tikz(body, skew_x=20)
    assert "rectangle" not in skewed.split("\\fill[red]")[1].split(";")[0]


def test_transform_option():
    body = '<rect x="10" y="10" width="40" height="20" fill="red"/>'
    assert tikz(body, transform="rotate(90)") == tikz(body, rotate=-90)
    with pytest.raises(ValueError):
        Options(transform="bad(3)").validate()
    with pytest.raises(ValueError):
        Options(transform="scale(0 1)").validate()


def test_mirrored_text_reads_forward():
    out, warnings = tikz_warn('<text x="10" y="50">Hi</text>', mirror="horizontal")
    assert "anchor=base east" in out and "rotate" not in out
    assert any("mirrored" in w for w in warnings)


def test_holes_by_direction_are_kept():
    # El agujero de un anillo nonzero sale de que su parte de dentro gira al revés: se conserva
    body = ('<path d="M10,10 h80 v80 h-80 z M30,30 v40 h40 v-40 z" fill="navy"/>'
            '<path d="M60,50 A40,40 0 1,1 -20,50 A40,40 0 1,1 60,50 Z M40,50 A20,20 0 1,0 0,50 A20,20 0 1,0 40,50 Z" '
            'fill="teal" transform="translate(30,100)"/>')
    out = tikz(body, origin="svg")
    navy = next(line for line in out.splitlines() if "navy" in line and "fill" in line)
    # El cuadrado de dentro, con las esquinas al revés en x: va en el otro sentido
    assert "(1.852,-1.852) rectangle (0.794,-0.794)" in navy or "(0.794,-0.794) rectangle (1.852,-1.852)" in navy
    teal = next(line for line in out.splitlines() if "teal" in line)
    assert "circle" not in teal.split(")", 1)[1] or "arc[" in teal


def test_even_odd_for_a_star_drawn_in_one_stroke():
    star = "M50,10 L73.5,82.4 L11.9,37.6 L88.1,37.6 L26.5,82.4 Z"
    assert "even odd rule" in tikz(f'<path d="{star}" fill-rule="evenodd"/>')
    assert "even odd rule" not in tikz('<path d="M10,10 H90 V90 Z" fill-rule="evenodd"/>')


def test_greek_and_symbols():
    out = tikz('<text x="5" y="50">α × 3° ≤ ∞</text>')
    assert "\\ensuremath{\\alpha} \\ensuremath{\\times} 3\\textdegree{} \\ensuremath{\\leq} \\ensuremath{\\infty}" in out
    assert "α × 3°" in tikz('<text x="5" y="50">α × 3°</text>', unicode="keep")


def test_pattern_fills():
    body = ('<defs><pattern id="p" width="10" height="10" patternUnits="userSpaceOnUse">'
            '<circle cx="5" cy="5" r="3" fill="red"/></pattern></defs>'
            '<rect width="50" height="40" fill="url(#p)" stroke="black"/>')
    out = tikz(body)
    assert "\\tikzdeclarepattern{name=svgpattern1, type=colored," in out
    assert "\\fill[red] (0.132,-0.132) circle[radius=0.079];" in out
    assert re.search(r"\\draw\[pattern=svgpattern1(, [^\]]*)?\] \(0,1\.588\) rectangle", out)
    flat = tikz(body, patterns="flat")
    assert "tikzdeclarepattern" not in flat and "fill=red" in flat
    # Con otra unidad, el código del mosaico va en su escala
    assert "\\begin{scope}[x=1mm, y=1mm]" in tikz(body, unit="mm")


def test_masks_become_fadings():
    body = ('<defs><mask id="m"><rect width="50" height="40" fill="white"/>'
            '<circle cx="25" cy="20" r="10" fill="black"/></mask></defs>'
            '<rect width="50" height="40" fill="blue" mask="url(#m)"/>')
    out = tikz(body)
    assert "\\begin{tikzfadingfrompicture}[name=svgmask1]" in out
    # Declarada dentro del dibujo, sin contar para su caja, y fijada por un trazado dentro del scope
    assert out.index("\\begin{tikzpicture}") < out.index("\\begin{pgfinterruptboundingbox}")
    assert re.search(r"\\path\[overlay, scope fading=svgmask1, fit fading=false, fading transform=\{shift=", out)
    assert "\\fill[white]" in out
    assert "tikzfadingfrompicture" not in tikz(body, masks="ignore")


def test_mask_colours_become_their_luminance():
    out = tikz('<defs><mask id="m"><rect width="50" height="40" fill="#00ff00"/></mask></defs>'
               '<rect width="50" height="40" fill="blue" mask="url(#m)"/>')
    # (verde puro: 0.7154 de luminancia, B6B6B6)
    assert "B6B6B6" in out


def test_mid_markers_are_drawn_at_each_vertex():
    body = ('<defs><marker id="d" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="4" markerHeight="4">'
            '<circle cx="5" cy="5" r="4" fill="red"/></marker></defs>'
            '<polyline points="0,0 50,0 50,50 100,50" fill="none" stroke="black" marker-mid="url(#d)"/>')
    out, warnings = tikz_warn(body)
    # Dos vértices de en medio: dos círculos
    assert out.count("circle[radius=") == 2
    assert not any("marker" in w for w in warnings)


def test_markers_turn_with_the_path_and_take_its_stroke():
    from py_svg2tikz.document import bisector, path_vertices
    from py_svg2tikz.geometry import Line, SubPath

    v = path_vertices([SubPath((0, 0), [Line((10, 0)), Line((10, 10))], False)])
    assert [p for p, _, _ in v] == [(0, 0), (10, 0), (10, 10)]
    assert bisector(v[1][1], v[1][2]) == pytest.approx(45)
    # Cerrado: el inicio toma la dirección del segmento que cierra
    closed = path_vertices([SubPath((0, 0), [Line((10, 0)), Line((10, 10))], True)])
    assert len(closed) == 4 and closed[0][1] is not None
    body = ('<defs><marker id="c" orient="auto" markerWidth="4" markerHeight="4">'
            '<path d="M0,0 L4,2 L0,4" fill="none" stroke="context-stroke"/></marker></defs>'
            '<path d="M0,0 L50,0 L50,50" fill="none" stroke="blue" marker-mid="url(#c)"/>')
    assert tikz(body).count("blue") >= 2


def test_text_on_a_path():
    body = ('<defs><path id="p" d="M0,50 L100,50"/></defs>'
            '<text font-size="10" text-anchor="middle"><textPath href="#p" startOffset="50%">a&amp;b {c}</textPath>'
            '</text>')
    out, warnings = tikz_warn(body)
    assert "decoration={text along path" in out and "\\usetikzlibrary" not in out
    # Centrado a la mitad: sin sangrías; las órdenes, entre llaves (sin ellas decorations.text no acaba)
    assert "text align={center, left indent=0cm, right indent=0cm}" in out
    assert "text={|\\fontsize" in out and "|a{\\&}b {\\{}c{\\}}}" in out
    assert not any("textPath" in w or "straight line" in w for w in warnings)


def test_shadows_and_blurs_become_layers():
    from py_svg2tikz.filters import LAYERS, alphas

    a = alphas()
    # De fuera adentro, cada capa más opaca; juntas, la cola de una gaussiana junto al borde (encima va la figura)
    assert len(a) == LAYERS and a == sorted(a) and 0.8 < 1 - math.prod(1 - x for x in a) < 0.95
    shadow = ('<defs><filter id="f"><feDropShadow dx="4" dy="4" stdDeviation="2" flood-color="red" '
              'flood-opacity="0.5"/></filter></defs><rect x="10" y="10" width="50" height="30" fill="blue" '
              'filter="url(#f)"/>')
    out, warnings = tikz_warn(shadow)
    assert "transparency group, opacity=0.5" in out and "red" in out
    assert out.count(" rectangle ") == LAYERS + 2  # las capas, la figura entera de la sombra, la figura
    assert out.rstrip().splitlines()[-2].lstrip().startswith("\\fill[blue]")  # la figura, encima
    assert not warnings
    blur = ('<defs><filter id="b"><feGaussianBlur stdDeviation="3"/></filter></defs>'
            '<circle cx="30" cy="30" r="20" fill="green" filter="url(#b)"/>')
    assert tikz(blur).count("circle[radius=") == LAYERS + 1
    other = ('<defs><filter id="t"><feTurbulence baseFrequency="0.1"/></filter></defs>'
             '<rect width="10" height="10" filter="url(#t)"/>')
    assert any("filters other than" in w for w in tikz_warn(other)[1])
    assert "transparency group" not in tikz(shadow, filters="ignore")


def test_flowed_text_becomes_a_node_with_a_width():
    body = ('<flowRoot style="font-size:12px;text-align:center"><flowRegion><rect x="10" y="20" width="100" '
            'height="50"/></flowRegion><flowPara>One <flowSpan style="font-weight:bold">two</flowSpan></flowPara>'
            '<flowPara/><flowPara>three</flowPara></flowRoot>')
    out, warnings = tikz_warn(body)
    assert "anchor=north west" in out and "text width=2.646cm, align=center" in out
    assert "One {\\bfseries two}\\par three" in out
    assert not warnings


LAYERS_SVG = ('<g inkscape:groupmode="layer" inkscape:label="A"><rect width="10" height="10"/></g>'
              '<g inkscape:groupmode="layer" inkscape:label="B &lt;4-&gt;"><rect x="20" width="10" height="10"/></g>'
              '<g inkscape:groupmode="layer" inkscape:label="C"><rect x="40" width="10" height="10"/></g>')


def test_layers_become_beamer_overlays():
    body = LAYERS_SVG.replace("<g ", '<g xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" ')
    out = tikz(body, overlays="accumulate")
    # Cada capa desde su diapositiva; la que lo dice en su nombre, desde la suya; la caja, la de todas
    assert [m for m in re.findall(r"\\only<([^>]+)>\{", out)] == ["1-", "4-", "3-"]
    assert "\\useasboundingbox (0,2.381) rectangle (1.323,2.646);" in out
    assert re.findall(r"\\only<([^>]+)>", tikz(body, overlays="single")) == ["1", "4-", "3"]
    assert "\\only" not in tikz(body)
    _, warnings = tikz_warn('<rect width="5" height="5"/>', overlays="single")
    assert any("no Inkscape layers" in w for w in warnings)


def test_distortions():
    from py_svg2tikz.distort import Distortion, split
    from py_svg2tikz.geometry import Cubic, Line, SubPath

    box = (0, 0, 4, 2)
    # Perspectiva: las esquinas de abajo quedan, las de arriba se acercan; una recta sigue recta
    p = Distortion(box, perspective=0.5)
    assert p((0, 0)) == pytest.approx((0, 0)) and p((4, 2)) == pytest.approx((3, 2))
    assert isinstance(p.subpath(SubPath((0, 0), [Line((4, 2))], False)).segments[0], Line)
    # Onda: los bordes del lienzo, en su sitio a lo ancho, movidos en altura
    w = Distortion(box, wave=(0.1, 1.0))
    assert w((2, 1))[0] == pytest.approx(2) and w((1, 1))[1] == pytest.approx(1 + 0.2)
    # Abombado: el centro y el borde quedan; dentro, hacia fuera
    b = Distortion(box, bulge=0.5)
    assert b((2, 1)) == pytest.approx((2, 1)) and b((4, 1)) == pytest.approx((4, 1))
    assert b((2.5, 1))[0] > 2.5
    # Una recta pasa a cúbicas en trozos cortos, que siguen la deformación
    bent = w.subpath(SubPath((0, 1), [Line((4, 1))], False))
    assert len(bent.segments) >= 20 and all(isinstance(s, Cubic) for s in bent.segments)
    assert bent.segments[-1].end == pytest.approx(w((4, 1)))
    parts = split((0, 0), Cubic((1, 1), (2, 1), (3, 0)), 3)
    assert len(parts) == 3 and parts[-1].end == (3, 0)
    out = tikz('<circle cx="50" cy="50" r="30"/>', wave=0.1)
    assert "circle[" not in out and ".. controls" in out
    with pytest.raises(ValueError):
        Options(bulge=2).validate()


def test_markers_auto_keeps_tips_only_where_they_have_the_shape():
    dart = ('<defs><marker id="Arrow1Lend" orient="auto" style="overflow:visible"><path d="M 0,0 5,-5 -12.5,0 5,5 Z" '
            'transform="scale(-0.8)" style="fill:black;stroke:black"/></marker></defs>'
            '<path d="M0,0 L50,0" stroke="green" stroke-width="2" marker-end="url(#Arrow1Lend)"/>')
    # El dardo de Inkscape no es la punta Latex: se dibuja tal cual
    auto = tikz(dart)
    assert "Latex" not in auto and auto.count("\\filldraw") + auto.count("\\fill") >= 1
    assert "Latex" in tikz(dart, markers="arrows")
    triangle = ('<defs><marker id="t" orient="auto" markerWidth="4" markerHeight="4" refX="4" refY="2">'
                '<path d="M0,0 L4,2 L0,4 Z"/></marker></defs>'
                '<path d="M0,0 L50,0" stroke="green" marker-end="url(#t)"/>')
    assert "Triangle" in tikz(triangle)
    assert "Triangle" not in tikz(triangle, markers="shapes")


def test_gray_and_cmyk_define_every_colour():
    body = ('<rect width="10" height="10" fill="blue" stroke="purple"/>'
            '<text x="0" y="20" fill="teal">a<tspan fill="red">b</tspan></text>')
    for model in ("gray", "cmyk"):
        out = tikz(body, color_model=model)
        # (ningún nombre de base de xcolor sin \definecolor: quedaría de color)
        for name in ("blue", "purple", "teal", "red"):
            assert f"\\definecolor{{svg{name}}}{{{model}}}" in out
            assert re.search(rf"[=\[{{]{name}[,\]}}]", out) is None
    assert "fill=blue" in tikz(body)
