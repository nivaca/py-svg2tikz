#!/usr/bin/env python3
"""Hace los dibujos de examples/: SVG de muchas clases y grados de dificultad, para mostrar lo que el programa sabe
hacer (y ponerlo a prueba: las pruebas los convierten y los compilan todos).

    python tools/make_examples.py

Los dibujos generados (espirógrafos, fractales, calcos con ruido...) salen de cálculos con una semilla fija, así que
cada vez son los mismos; los demás están escritos aquí a mano. La galería (examples/README.md) la hace
tools/examples.py.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "examples"
NS = ('xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"')


def svg(w: int, h: int, title: str, body: str, extra: str = "") -> str:
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<svg {NS} {extra} width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}">\n  <title>{title}</title>\n{body}\n</svg>\n')


def f(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def poly(points) -> str:
    return " ".join(f"{f(x)},{f(y)}" for x, y in points)


# --------------------------------------------------------------------- 01: arcos


def arcs() -> str:
    parts = []
    # Las cuatro combinaciones de banderas de un arco, de A a B, con su elipse de guía
    combos = [(0, 0, "crimson"), (0, 1, "seagreen"), (1, 0, "royalblue"), (1, 1, "darkorange")]
    for i, (large, sweep, color) in enumerate(combos):
        x = 30 + i * 140
        parts.append(f'<ellipse cx="{x + 50}" cy="70" rx="50" ry="30" fill="none" stroke="#ddd" '
                     f'stroke-dasharray="3 3" transform="rotate(-20 {x + 50} 70)"/>')
        parts.append(f'<path d="M{x + 10},90 A50,30 -20 {large},{sweep} {x + 90},50" fill="none" stroke="{color}" '
                     f'stroke-width="4" stroke-linecap="round"/>')
        parts.append(f'<text x="{x + 50}" y="135" text-anchor="middle" font-family="sans-serif" font-size="12">'
                     f'large={large}, sweep={sweep}</text>')
    # Una tarta hecha de arcos
    cx, cy, r = 120, 260, 80
    data = [(30, "#e63946"), (20, "#f4a261"), (25, "#2a9d8f"), (15, "#264653"), (10, "#e9c46a")]
    start = -90.0
    for value, color in data:
        end = start + value * 3.6
        a0, a1 = math.radians(start), math.radians(end)
        large = 1 if value * 3.6 > 180 else 0
        parts.append(f'<path d="M{cx},{cy} L{f(cx + r * math.cos(a0))},{f(cy + r * math.sin(a0))} '
                     f'A{r},{r} 0 {large},1 {f(cx + r * math.cos(a1))},{f(cy + r * math.sin(a1))} Z" '
                     f'fill="{color}" stroke="white" stroke-width="2"/>')
        start = end
    # Un anillo de arcos (sectores de corona)
    cx2, cy2 = 360, 260
    for k in range(12):
        a0, a1 = math.radians(k * 30), math.radians(k * 30 + 26)
        r1, r2 = 45, 85
        pts = [(cx2 + r2 * math.cos(a0), cy2 + r2 * math.sin(a0)), (cx2 + r2 * math.cos(a1), cy2 + r2 * math.sin(a1)),
               (cx2 + r1 * math.cos(a1), cy2 + r1 * math.sin(a1)), (cx2 + r1 * math.cos(a0), cy2 + r1 * math.sin(a0))]
        hue = k * 30
        parts.append(f'<path d="M{f(pts[0][0])},{f(pts[0][1])} A{r2},{r2} 0 0,1 {f(pts[1][0])},{f(pts[1][1])} '
                     f'L{f(pts[2][0])},{f(pts[2][1])} A{r1},{r1} 0 0,0 {f(pts[3][0])},{f(pts[3][1])} Z" '
                     f'fill="hsl({hue},70%,55%)"/>')
    # Arcos en elipses giradas: de los que TikZ escribe como arc y de los que no
    parts.append('<path d="M480,200 a40,25 0 1,1 0,0.01" fill="none" stroke="purple" stroke-width="2"/>')
    parts.append('<path d="M470,300 a40,25 35 0,1 60,20" fill="none" stroke="teal" stroke-width="3"/>')
    return svg(580, 360, "Arcs: every combination of flags, a pie chart, a ring of sectors, turned ellipses",
               "  " + "\n  ".join(parts))


# --------------------------------------------------------------------- 02: curvas de Bézier


def bezier() -> str:
    parts = [
        # Un corazón
        '<path d="M100,60 C100,30 60,20 50,45 C40,20 0,30 0,60 C0,90 50,110 50,130 C50,110 100,90 100,60 Z" '
        'transform="translate(20,10)" fill="#d62828"/>',
        # S y T: curvas que siguen lisas
        '<path d="M150,120 C170,60 210,60 230,120 S290,180 310,120 S370,60 390,120" fill="none" '
        'stroke="#003049" stroke-width="3"/>',
        '<path d="M150,170 Q170,140 190,170 T230,170 T270,170 T310,170 T350,170 T390,170" fill="none" '
        'stroke="#f77f00" stroke-width="3"/>',
        # Datos de trazado apretados, relativos, con números pegados (como los minificadores)
        '<path d="m420 40c5.5-12 22-12 27.5 0s22 12 27.5 0-22-12-27.5 0 22 40 27.5 40-.5-20-27.5-40z" '
        'fill="#fcbf49" stroke="#000" stroke-width=".8"/>',
        # Un círculo y una elipse hechos de cuatro cúbicas (Inkscape los escribe así)
        '<path d="M60,220 C60,197.9 77.9,180 100,180 C122.1,180 140,197.9 140,220 C140,242.1 122.1,260 100,260 '
        'C77.9,260 60,242.1 60,220 Z" fill="none" stroke="#2a9d8f" stroke-width="3"/>',
        '<path d="M170,220 C170,208.95 197.9,200 232.5,200 C267.1,200 295,208.95 295,220 C295,231.05 267.1,240 '
        '232.5,240 C197.9,240 170,231.05 170,220 Z" fill="#e9c46a"/>',
    ]
    # Una espiral de arcos de un cuarto, como curvas
    pts = []
    x, y, r = 470, 230, 4.0
    d = f"M{x},{y}"
    for k in range(14):
        r *= 1.25
        sx = [1, -1, -1, 1][k % 4]
        sy = [1, 1, -1, -1][k % 4]
        d += f" a{f(r)},{f(r)} 0 0,1 {f(sx * r)},{f(sy * r)}"
    parts.append(f'<path d="{d}" fill="none" stroke="#6a4c93" stroke-width="2"/>')
    del pts
    return svg(580, 300, "Bézier curves: smooth chains (S, T), packed relative data, circles made of cubics",
               "  " + "\n  ".join(parts))


# --------------------------------------------------------------------- 03: diagrama de flujo


def flowchart() -> str:
    style = """
    .box { fill: #eef4fb; stroke: #2b5f8a; stroke-width: 1.5 }
    .term { fill: #e8f5e9; stroke: #2e7d32; stroke-width: 1.5 }
    .decision { fill: #fff8e1; stroke: #b8860b; stroke-width: 1.5 }
    .edge { fill: none; stroke: #444; stroke-width: 1.3; marker-end: url(#arrow) }
    .back { stroke-dasharray: 5 3 }
    text { font-family: Helvetica, Arial, sans-serif; font-size: 13px; text-anchor: middle }
    .small { font-size: 10px; fill: #666 }
    """
    nodes = [
        ('<rect id="start" class="term" x="190" y="20" width="120" height="36" rx="18"/>', 250, 43, "Start"),
        ('<rect id="read" class="box" x="180" y="90" width="140" height="40" rx="5"/>', 250, 115, "Read the SVG"),
        ('<rect id="style" class="box" x="180" y="165" width="140" height="40" rx="5"/>', 250, 190,
         "Resolve styles"),
        ('<path id="shapes" class="decision" d="M250,240 L320,275 L250,310 L180,275 Z"/>', 250, 279, "A shape?"),
        ('<rect id="write" class="box" x="180" y="345" width="140" height="40" rx="5"/>', 250, 370,
         "Write TikZ"),
        ('<rect id="end" class="term" x="190" y="420" width="120" height="36" rx="18"/>', 250, 443, "End"),
        ('<rect id="path" class="box" x="370" y="255" width="130" height="40" rx="5"/>', 435, 280, "Keep the path"),
    ]
    body = [f"  <style>{style}  </style>",
            '  <defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
            'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#444"/></marker></defs>']
    for shape, x, y, label in nodes:
        body.append(f"  {shape}")
        body.append(f'  <text x="{x}" y="{y}">{label}</text>')
    edges = ["M250,56 V88", "M250,130 V163", "M250,205 V238", "M250,310 V343", "M250,385 V418",
             "M320,275 H368"]
    body += [f'  <path class="edge" d="{d}"/>' for d in edges]
    body.append('  <path class="edge back" d="M435,255 V110 Q435,100 425,100 H322"/>')
    body.append('  <text class="small" x="262" y="328">yes</text>')
    body.append('  <text class="small" x="342" y="268">no</text>')
    body.append('  <text class="small" x="470" y="180" transform="rotate(-90 470 180)">try again</text>')
    return svg(520, 470, "A flowchart: CSS classes, rounded boxes, a diamond, arrow markers, labels",
               "\n".join(body))


# --------------------------------------------------------------------- 04: gráfico de datos


def chart() -> str:
    random.seed(4)
    x0, y0, w, h = 70, 30, 460, 260
    body = ['  <defs>',
            '    <linearGradient id="bar" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5fa8d3"/>'
            '<stop offset="1" stop-color="#1b4965"/></linearGradient>',
            '    <symbol id="dot" viewBox="-5 -5 10 10"><circle r="4" fill="white" stroke="#c1121f" '
            'stroke-width="2"/></symbol>',
            '  </defs>',
            '  <g font-family="Helvetica, sans-serif" font-size="11">']
    # Rejilla: muchas líneas iguales (se juntan en una orden al simplificar)
    for k in range(6):
        y = y0 + h - k * h / 5
        body.append(f'    <line x1="{x0}" y1="{f(y)}" x2="{x0 + w}" y2="{f(y)}" stroke="#ddd" stroke-width="1"/>')
    for k in range(6):
        y = y0 + h - k * h / 5
        body.append(f'    <text x="{x0 - 8}" y="{f(y + 4)}" text-anchor="end">{k * 20}</text>')
    values = [random.randint(20, 95) for _ in range(12)]
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    bw = w / 12
    for i, v in enumerate(values):
        bh = v / 100 * h
        x = x0 + i * bw + 6
        body.append(f'    <rect x="{f(x)}" y="{f(y0 + h - bh)}" width="{f(bw - 12)}" height="{f(bh)}" '
                    f'fill="url(#bar)"/>')
        body.append(f'    <text x="{f(x + (bw - 12) / 2)}" y="{y0 + h + 16}" text-anchor="middle">{months[i]}</text>')
    # Una serie de puntos unidos, con marcas que se repiten (un pic)
    series = [(x0 + i * bw + bw / 2, y0 + h - (v * 0.7 + 15) / 100 * h) for i, v in enumerate(values)]
    body.append(f'    <polyline points="{poly(series)}" fill="none" stroke="#c1121f" stroke-width="2"/>')
    for x, y in series:
        body.append(f'    <use xlink:href="#dot" x="{f(x - 5)}" y="{f(y - 5)}" width="10" height="10"/>')
    body += [f'    <path d="M{x0},{y0} V{y0 + h} H{x0 + w}" fill="none" stroke="#333" stroke-width="1.5"/>',
             f'    <text x="22" y="{y0 + h / 2}" text-anchor="middle" transform="rotate(-90 22 {y0 + h / 2})" '
             'font-size="13">Sales (thousands)</text>',
             f'    <text x="{x0 + w / 2}" y="{y0 + h + 40}" text-anchor="middle" font-size="13">Month, 2026</text>',
             '    <rect x="420" y="38" width="12" height="12" fill="url(#bar)"/>',
             '    <text x="438" y="48">Sales</text>',
             '    <line x1="418" y1="66" x2="434" y2="66" stroke="#c1121f" stroke-width="2"/>',
             '    <text x="438" y="70">Trend</text>',
             '  </g>']
    return svg(560, 340, "A chart: a grid, bars with a gradient, a series with repeated markers, axes, labels",
               "\n".join(body))


# --------------------------------------------------------------------- 05: transparencias


def pentagram(cx, cy, r) -> str:
    """A five-pointed star drawn in one stroke (its middle is a hole with the even-odd rule)."""
    pts = [(cx + r * math.sin(2 * math.pi * k * 2 / 5), cy - r * math.cos(2 * math.pi * k * 2 / 5)) for k in range(5)]
    return "M" + " L".join(f"{f(x)},{f(y)}" for x, y in pts) + " Z"


def transparency() -> str:
    body = f"""  <defs>
    <radialGradient id="glow" cx="0.35" cy="0.35" r="0.6">
      <stop offset="0" stop-color="#fff59d"/><stop offset="0.6" stop-color="#ffb300" stop-opacity="0.8"/>
      <stop offset="1" stop-color="#ff6f00" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="fade" x1="0" x2="1">
      <stop offset="0" stop-color="#1565c0"/><stop offset="1" stop-color="#1565c0" stop-opacity="0"/>
    </linearGradient>
  </defs>
  <g stroke="#333" stroke-width="1">
    <path d="M20,150 H560" stroke-width="6" stroke="#90a4ae"/>
    <path d="M300,10 V290" stroke-width="6" stroke="#90a4ae"/>
  </g>
  <g fill-opacity="0.45" stroke-width="2">
    <circle cx="110" cy="110" r="70" fill="#e53935" stroke="#b71c1c"/>
    <circle cx="170" cy="110" r="70" fill="#43a047" stroke="#1b5e20"/>
    <circle cx="140" cy="165" r="70" fill="#1e88e5" stroke="#0d47a1"/>
  </g>
  <g opacity="0.6">
    <rect x="330" y="30" width="110" height="80" fill="#8e24aa"/>
    <rect x="380" y="60" width="110" height="80" fill="#fb8c00"/>
  </g>
  <circle cx="430" cy="220" r="60" fill="url(#glow)"/>
  <rect x="300" y="250" width="260" height="35" fill="url(#fade)"/>
  <path d="{pentagram(150, 250, 42)}" fill="#5e35b1" fill-rule="evenodd" opacity="0.8"/>"""
    return svg(580, 300, "Transparency: translucent circles, group opacity, fading gradients, an even-odd star",
               body)


# --------------------------------------------------------------------- 06: recortes


def clipping() -> str:
    stripes = "\n".join(f'      <rect x="{x}" y="0" width="10" height="300" fill="hsl({x % 360},70%,55%)"/>'
                        for x in range(0, 600, 20))
    body = f"""  <defs>
    <clipPath id="circles"><circle cx="110" cy="120" r="80"/><circle cx="200" cy="120" r="60"/></clipPath>
    <clipPath id="box" clipPathUnits="objectBoundingBox"><rect x="0.1" y="0.1" width="0.8" height="0.8" rx="0.1"/>
    </clipPath>
    <clipPath id="inner"><path d="M380,40 L540,120 L380,200 Z"/></clipPath>
    <mask id="m"><rect width="580" height="300" fill="white"/><circle cx="460" cy="250" r="30" fill="black"/></mask>
  </defs>
  <g clip-path="url(#circles)">
{stripes}
  </g>
  <g clip-path="url(#inner)">
    <g clip-path="url(#box)">
      <rect x="360" y="30" width="200" height="180" fill="#26a69a"/>
      <path d="M360,30 L560,210 M560,30 L360,210" stroke="white" stroke-width="12"/>
    </g>
  </g>
  <rect x="300" y="215" width="250" height="70" fill="#ef6c00" mask="url(#m)"/>"""
    return svg(580, 300, "Clipping: a union of circles, a clip in bounding-box units inside another, a mask",
               body)


# --------------------------------------------------------------------- 07: símbolos y repeticiones


def gear(cx, cy, r_out, r_in, teeth, hole) -> str:
    pts = []
    for k in range(teeth * 4):
        a = 2 * math.pi * k / (teeth * 4)
        r = r_out if k % 4 in (1, 2) else r_in
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    d = "M" + " L".join(f"{f(x)},{f(y)}" for x, y in pts) + "Z"
    # El agujero, en sentido contrario (regla nonzero)
    d += f" M{f(cx + hole)},{cy} a{hole},{hole} 0 1,0 {f(-2 * hole)},0 a{hole},{hole} 0 1,0 {f(2 * hole)},0 Z"
    return d


def symbols() -> str:
    body = f"""  <defs>
    <symbol id="gear" viewBox="-50 -50 100 100"><path d="{gear(0, 0, 46, 36, 10, 12)}" fill="#546e7a"/></symbol>
    <symbol id="cloud" viewBox="0 0 120 70">
      <path d="M30,60 C10,60 5,40 20,33 C18,15 40,8 50,20 C58,5 85,8 88,25 C108,22 118,45 100,58 Z"
            fill="#e3f2fd" stroke="#64b5f6" stroke-width="3"/>
    </symbol>
    <symbol id="house" viewBox="0 0 60 60">
      <path d="M30,6 L56,30 H48 V54 H12 V30 H4 Z" fill="#ffccbc" stroke="#bf360c" stroke-width="2.5"
            stroke-linejoin="round"/>
      <rect x="24" y="36" width="12" height="18" fill="#bf360c"/>
    </symbol>
    <g id="pair"><use xlink:href="#house" width="40" height="40"/><use xlink:href="#house" x="44" width="40"
         height="40"/></g>
  </defs>
  <use xlink:href="#gear" x="20" y="20" width="90" height="90"/>
  <use xlink:href="#gear" x="95" y="70" width="60" height="60"/>
  <use xlink:href="#gear" x="140" y="20" width="40" height="40" transform="rotate(12 160 40)"/>
  <use xlink:href="#cloud" x="220" y="20" width="120" height="70"/>
  <use xlink:href="#cloud" x="360" y="40" width="120" height="70"/>
  <use xlink:href="#cloud" x="300" y="100" width="60" height="35"/>
  <use xlink:href="#pair" x="30" y="170"/>
  <use xlink:href="#pair" x="130" y="170"/>
  <use xlink:href="#pair" x="230" y="170"/>
  <use xlink:href="#pair" x="330" y="170" transform="translate(10,0)"/>"""
    return svg(500, 240, "Symbols: gears, clouds and houses reused at several sizes, and a use of uses", body)


# --------------------------------------------------------------------- 08: tipografía


def typography() -> str:
    body = """  <g font-family="Georgia, 'Times New Roman', serif" font-size="16">
    <text x="20" y="30">Special characters: 100% &amp; #1, $5, a_b, x^2, ~ and {braces}</text>
    <text x="20" y="58">Mathematics kept: $\\int_0^1 x^2\\,dx = \\frac{1}{3}$ and $\\alpha+\\beta$</text>
    <text x="20" y="86">Some <tspan font-weight="bold">bold</tspan>, some <tspan font-style="italic">italic</tspan>,
      <tspan fill="#c62828" font-weight="bold" font-style="italic">both in red</tspan>, and
      <tspan font-size="11">smaller</tspan></text>
    <text x="20" y="114">H<tspan baseline-shift="sub" font-size="11">2</tspan>O and E = mc<tspan
      baseline-shift="super" font-size="11">2</tspan>; accents: áéíóú ñ ü ç ß; Greek: αβγ</text>
  </g>
  <g font-family="Helvetica, Arial, sans-serif" font-size="14">
    <line x1="300" y1="130" x2="300" y2="230" stroke="#bbb"/>
    <text x="300" y="150" text-anchor="start">start</text>
    <text x="300" y="175" text-anchor="middle">middle</text>
    <text x="300" y="200" text-anchor="end">end</text>
    <text x="300" y="225" dominant-baseline="middle" text-anchor="middle" fill="#1565c0">middle baseline</text>
  </g>
  <text font-family="Courier New, monospace" font-size="13" x="20" y="160">
    <tspan x="20" y="160">def tikz(svg):</tspan>
    <tspan x="20" y="178" xml:space="preserve">    return  convert(svg)</tspan>
  </text>
  <g font-family="Helvetica, sans-serif" font-size="13" fill="#6a1b9a">
    <text x="470" y="200" transform="rotate(-90 470 200)">rotated −90°</text>
    <text x="500" y="140" transform="rotate(30 500 140)">rotated 30°</text>
    <text x="400" y="250" transform="rotate(-15 400 250)" font-size="20" font-weight="bold">Tilted</text>
  </g>"""
    return svg(580, 270, "Typography: special characters, mathematics, styles inside a line, anchors, rotation",
               body)


# --------------------------------------------------------------------- 09: transformaciones


def transforms() -> str:
    tile = ('<rect width="60" height="40" fill="#4db6ac" stroke="#00695c" stroke-width="2"/>'
            '<circle cx="45" cy="20" r="10" fill="#fff176"/>'
            '<path d="M5,35 L20,10 L35,35" fill="none" stroke="#00695c" stroke-width="2"/>')
    body = f"""  <g transform="translate(20,20)">{tile}</g>
  <g transform="translate(110,20) rotate(20 30 20)">{tile}</g>
  <g transform="translate(200,20) skewX(25)">{tile}</g>
  <g transform="translate(290,20) skewY(15)">{tile}</g>
  <g transform="translate(440,60) scale(-1,1)">{tile}</g>
  <g transform="matrix(0.8,0.3,-0.4,0.9,480,20)">{tile}</g>
  <g transform="translate(20,120) scale(1.5,0.7)">{tile}</g>
  <g transform="translate(150,110)"><g transform="rotate(15)"><g transform="scale(0.8)"><g transform="skewX(-10)">
    {tile}</g></g></g></g>
  <svg x="250" y="110" width="90" height="60" viewBox="0 0 60 40" preserveAspectRatio="xMidYMid meet">
    <rect width="90" height="60" fill="#eee"/>{tile}</svg>
  <svg x="360" y="110" width="90" height="60" viewBox="0 0 60 40" preserveAspectRatio="xMinYMin slice">
    {tile}</svg>
  <svg x="470" y="110" width="90" height="60" viewBox="0 0 60 40" preserveAspectRatio="none">{tile}</svg>
  <g transform="translate(300,260) scale(1,-1)"><text x="0" y="0" font-family="sans-serif" font-size="14"
     text-anchor="middle">upside down</text></g>"""
    return svg(580, 280, "Transforms: rotate, skew, mirror, matrix, nested groups, nested svg with viewBox", body)


# --------------------------------------------------------------------- 10: trazados compuestos y líneas


def compound() -> str:
    def ring(cx, cy, r1, r2, reverse):
        sweep = "0" if reverse else "1"
        return (f"M{cx + r1},{cy} A{r1},{r1} 0 1,1 {cx - r1},{cy} A{r1},{r1} 0 1,1 {cx + r1},{cy} Z "
                f"M{cx + r2},{cy} A{r2},{r2} 0 1,{sweep} {cx - r2},{cy} A{r2},{r2} 0 1,{sweep} {cx + r2},{cy} Z")
    caps = ""
    for i, (cap, join) in enumerate((("butt", "miter"), ("round", "round"), ("square", "bevel"))):
        y = 200 + i * 28
        caps += (f'  <path d="M300,{y} L360,{y - 18} L420,{y}" fill="none" stroke="#37474f" stroke-width="10" '
                 f'stroke-linecap="{cap}" stroke-linejoin="{join}"/>\n'
                 f'  <text x="440" y="{y}" font-family="sans-serif" font-size="11">{cap} / {join}</text>\n')
    body = f"""  <path d="{ring(70, 70, 50, 25, False)}" fill="#3949ab" fill-rule="evenodd"/>
  <path d="{ring(190, 70, 50, 25, True)}" fill="#00897b"/>
  <path d="M270,120 L300,20 L330,120 Z M290,90 L310,90 L300,58 Z" fill="#d81b60" fill-rule="evenodd"/>
  <path d="M370,20 h80 v100 h-80 z m15,15 v30 h50 v-30 z m0,40 v30 h50 v-30 z" fill="#6d4c41"
        fill-rule="evenodd"/>
  <path d="M480,70 m-45,0 a45,45 0 1,0 90,0 a45,45 0 1,0 -90,0 M480,70 m-20,0 a20,20 0 1,1 40,0 a20,20 0 1,1 -40,0"
        fill="#fdd835" stroke="#f57f17" stroke-width="2" fill-rule="evenodd" transform="translate(40,0)"/>
  <g fill="none" stroke-width="3">
    <path d="M20,170 H250" stroke="#000" stroke-dasharray="12 6"/>
    <path d="M20,190 H250" stroke="#e53935" stroke-dasharray="2 4 8 4" stroke-linecap="round"/>
    <path d="M20,210 H250" stroke="#1e88e5" stroke-dasharray="10 5" stroke-dashoffset="5"/>
    <path d="M20,240 L80,260 L140,230 L200,265 L250,235" stroke="#43a047" stroke-dasharray="1 6"
          stroke-linecap="round" stroke-width="5"/>
    <path d="M30,280 L60,268 L90,280" stroke="#8e24aa" stroke-width="8" stroke-miterlimit="1"/>
    <path d="M120,280 L150,268 L180,280" stroke="#8e24aa" stroke-width="8" stroke-miterlimit="10"/>
  </g>
{caps}"""
    return svg(560, 300, "Compound paths with holes (even-odd and nonzero), dash patterns, caps, joins, miters",
               body)


# --------------------------------------------------------------------- 11: generativos


def generative() -> str:
    parts = []
    # Hipotrocoide (espirógrafo): una poligonal de 2000 puntos
    R, r, d = 50, 31, 42
    pts = []
    for i in range(2001):
        t = i / 2000 * 2 * math.pi * 31
        pts.append((110 + (R - r) * math.cos(t) + d * math.cos((R - r) / r * t),
                    110 + (R - r) * math.sin(t) - d * math.sin((R - r) / r * t)))
    parts.append(f'<polyline points="{poly(pts)}" fill="none" stroke="#3f51b5" stroke-width="0.8"/>')
    # Curva de Lissajous
    pts = [(330 + 90 * math.sin(3 * t / 400 * 2 * math.pi + math.pi / 2), 110 + 90 * math.sin(4 * t / 400 * 2 * math.pi))
           for t in range(401)]
    parts.append(f'<polyline points="{poly(pts)}" fill="none" stroke="#e91e63" stroke-width="1.5"/>')
    # Rosa de siete pétalos, rellena
    pts = [(520 + 85 * math.cos(7 * t / 700 * math.pi) * math.cos(t / 700 * math.pi),
            110 + 85 * math.cos(7 * t / 700 * math.pi) * math.sin(t / 700 * math.pi)) for t in range(700)]
    parts.append(f'<polygon points="{poly(pts)}" fill="#ffc107" fill-opacity="0.7" stroke="#ff6f00"/>')
    # Árbol fractal: segmentos con grosores que bajan
    lines = []

    def branch(x, y, a, length, depth):
        if depth == 0:
            return
        x2, y2 = x + length * math.cos(a), y + length * math.sin(a)
        lines.append(f'<line x1="{f(x)}" y1="{f(y)}" x2="{f(x2)}" y2="{f(y2)}" stroke-width="{f(depth * 0.7)}"/>')
        branch(x2, y2, a - 0.45, length * 0.72, depth - 1)
        branch(x2, y2, a + 0.35, length * 0.72, depth - 1)
    branch(130, 430, -math.pi / 2, 70, 10)
    parts.append('<g stroke="#5d4037" stroke-linecap="round">' + "".join(lines) + "</g>")
    # Copo de nieve de Koch (cuatro iteraciones)
    def koch(p, q, n):
        if n == 0:
            return [p]
        dx, dy = (q[0] - p[0]) / 3, (q[1] - p[1]) / 3
        a = (p[0] + dx, p[1] + dy)
        b = (p[0] + 2 * dx, p[1] + 2 * dy)
        c = (a[0] + dx * 0.5 - dy * math.sqrt(3) / 2, a[1] + dy * 0.5 + dx * math.sqrt(3) / 2)
        return koch(p, a, n - 1) + koch(a, c, n - 1) + koch(c, b, n - 1) + koch(b, q, n - 1)
    tri = [(330, 250), (460, 250), (395, 362.6)]
    pts = []
    for i in range(3):
        pts += koch(tri[i], tri[(i + 1) % 3], 4)
    parts.append(f'<polygon points="{poly(pts)}" fill="#b3e5fc" stroke="#0277bd" stroke-width="1"/>')
    # Espiral de Arquímedes, con color que cambia por tramos
    for k in range(12):
        seg = [(530 + (2 + 3 * t / 30) * math.cos(t / 30 * 1.0) * 1.0, 330 + (2 + 3 * t / 30) * math.sin(t / 30))
               for t in range(k * 30, k * 30 + 31)]
        parts.append(f'<polyline points="{poly(seg)}" fill="none" stroke="hsl({k * 30},80%,45%)" '
                     f'stroke-width="2.5" stroke-linecap="round"/>')
    return svg(640, 450, "Generative: a spirograph of 2000 points, Lissajous, a rose, a fractal tree, Koch, a "
                         "spiral", "  " + "\n  ".join(parts))


# --------------------------------------------------------------------- 12: calco con ruido


def traced_c(cx, cy, r_out, r_in, amp) -> str:
    """The outline of a thick letter C, with noise: the outer arc, a cut, the inner arc back, a cut."""
    a0, a1 = math.radians(45), math.radians(315)
    pts = [(cx + r_out * math.cos(a0 + (a1 - a0) * i / 80), cy + r_out * math.sin(a0 + (a1 - a0) * i / 80))
           for i in range(81)]
    pts += [(cx + r_in * math.cos(a1 - (a1 - a0) * i / 50), cy + r_in * math.sin(a1 - (a1 - a0) * i / 50))
            for i in range(51)]
    return "M" + " L".join(f"{f(x + random.uniform(-amp, amp))},{f(y + random.uniform(-amp, amp))}"
                           for x, y in pts) + "Z"


def traced() -> str:
    random.seed(12)

    def noisy(points, amp=0.8, steps=10):
        out = []
        for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
            for t in range(steps):
                out.append((x0 + (x1 - x0) * t / steps + random.uniform(-amp, amp),
                            y0 + (y1 - y0) * t / steps + random.uniform(-amp, amp)))
        return "M" + " L".join(f"{f(x)},{f(y)}" for x, y in out) + "Z"

    def noisy_curve(fn, n, amp=0.7):
        pts = [fn(i / n) for i in range(n)]
        return "M" + " L".join(f"{f(x + random.uniform(-amp, amp))},{f(y + random.uniform(-amp, amp))}"
                               for x, y in pts) + "Z"

    parts = [
        # Un cuadrado y un triángulo calcados: lados con ruido, esquinas de verdad
        f'<path d="{noisy([(20, 20), (140, 20), (140, 120), (20, 120)], steps=24)}" fill="#263238"/>',
        f'<path d="{noisy([(170, 120), (230, 20), (290, 120)], steps=20)}" fill="#263238"/>',
        # Un círculo y una mancha calcados: curvas lisas con ruido
        f'<path d="{noisy_curve(lambda t: (380 + 55 * math.cos(2 * math.pi * t), 70 + 55 * math.sin(2 * math.pi * t)), 160)}" '
        'fill="#263238"/>',
        f'<path d="{noisy_curve(lambda t: (510 + (45 + 15 * math.sin(6 * math.pi * t)) * math.cos(2 * math.pi * t), 75 + (45 + 15 * math.sin(6 * math.pi * t)) * math.sin(2 * math.pi * t)), 220)}" '
        'fill="#263238"/>',
        # Una letra C calcada: dos arcos y cuatro esquinas de verdad
        '<path d="' + traced_c(95, 230, 62, 36, 0.8) + '" fill="#263238"/>',
    ]
    # Polvo: motas del escáner
    for _ in range(40):
        x, y = random.uniform(180, 600), random.uniform(150, 300)
        r = random.uniform(0.4, 1.6)
        parts.append(f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(r)}" fill="#263238"/>')
    # Una línea dibujada a mano: una poligonal muy densa
    hand = [(200 + t * 1.5, 230 + 30 * math.sin(t / 25) + 10 * math.sin(t / 7) + random.uniform(-0.6, 0.6))
            for t in range(260)]
    parts.append(f'<polyline points="{poly(hand)}" fill="none" stroke="#263238" stroke-width="3" '
                 'stroke-linejoin="round" stroke-linecap="round"/>')
    return svg(620, 320, "A traced drawing: noisy outlines with real corners, smooth blobs, dust, a hand-drawn "
                         "line", "  " + "\n  ".join(parts))


# --------------------------------------------------------------------- 13: documento de Inkscape


def inkscape() -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<svg {NS}
   xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape"
   xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd"
   xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:dc="http://purl.org/dc/elements/1.1/"
   xmlns:cc="http://creativecommons.org/ns#"
   width="160mm" height="90mm" viewBox="0 0 160 90" version="1.1" inkscape:version="1.4.2" sodipodi:docname="map.svg">
  <title>An Inkscape document: layers (one hidden), markers by name, metadata, millimetres</title>
  <sodipodi:namedview id="namedview1" pagecolor="#ffffff" inkscape:zoom="2.1" inkscape:document-units="mm"/>
  <metadata><rdf:RDF><cc:Work rdf:about=""><dc:title>A small map</dc:title></cc:Work></rdf:RDF></metadata>
  <defs id="defs1">
    <marker style="overflow:visible" id="Arrow1Lend" refX="0" refY="0" orient="auto" inkscape:stockid="Arrow1Lend">
      <path transform="matrix(-0.8,0,0,-0.8,-10,0)" style="fill:context-stroke;fill-rule:evenodd;stroke:context-stroke;stroke-width:1pt"
            d="M 0,0 5,-5 -12.5,0 5,5 Z" id="path1"/>
    </marker>
    <marker style="overflow:visible" id="Dot" refX="0" refY="0" orient="auto" inkscape:stockid="Dot">
      <path transform="scale(0.5)" style="fill:context-stroke;stroke:none"
            d="M 5,0 C 5,2.76 2.76,5 0,5 -2.76,5 -5,2.76 -5,0 -5,-2.76 -2.76,-5 0,-5 2.76,-5 5,-2.76 5,0 Z" id="path2"/>
    </marker>
  </defs>
  <g inkscape:label="Land" inkscape:groupmode="layer" id="layer1">
    <path style="fill:#dcedc8;stroke:#7cb342;stroke-width:0.6"
          d="m 10,20 c 15,-12 40,-8 55,-2 12,5 30,-6 48,-2 20,4 35,12 38,28 3,18 -10,30 -30,34 -25,5 -45,-6 -65,0 -20,6 -40,4 -46,-14 -6,-18 -8,-34 0,-44 z"
          id="path3" inkscape:label="island"/>
    <path style="fill:#bbdefb;stroke:#1e88e5;stroke-width:0.5" d="m 70,40 c 6,-6 16,-4 18,2 2,7 -6,12 -12,11 -7,-1 -11,-8 -6,-13 z"
          id="lake" inkscape:label="lake"/>
  </g>
  <g inkscape:label="Routes" inkscape:groupmode="layer" id="layer2">
    <path style="fill:none;stroke:#d84315;stroke-width:0.8;stroke-dasharray:2.4,1.2;marker-end:url(#Arrow1Lend);marker-start:url(#Dot)"
          d="M 25,60 C 40,45 55,70 70,58 85,46 100,62 120,40" id="path4"/>
    <text xml:space="preserve" style="font-size:5.6px;font-family:'DejaVu Sans';fill:#424242" x="96" y="72" id="text1"><tspan
       sodipodi:role="line" id="tspan1" x="96" y="72">Harbour</tspan><tspan sodipodi:role="line" x="96" y="79"
       id="tspan2" style="font-size:3.5px;fill:#757575">(since 1820)</tspan></text>
  </g>
  <g inkscape:label="Draft notes" inkscape:groupmode="layer" id="layer3" style="display:none">
    <rect x="5" y="5" width="40" height="20" style="fill:#ff0000" id="rect1"/>
  </g>
</svg>
"""


# --------------------------------------------------------------------- 14: CSS de un programa de dibujo


def css_export() -> str:
    classes = "\n".join(f"    .st{i}{{fill:#{c};}}" for i, c in enumerate(
        ["1f3b4d", "2e5e7e", "3e81af", "6fa8dc", "a4c8ec", "d6e6f5", "f2f7fc", "f6b26b", "e69138", "b45f06"]))
    body = f"""  <style type="text/css">
{classes}
    .ln{{fill:none;stroke:#1f3b4d;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;}}
    #title{{font-family:'Helvetica Neue',Arial,sans-serif;font-size:18px;font-weight:bold;fill:#1f3b4d;}}
    g.legend text{{font-family:Arial,sans-serif;font-size:11px;fill:#555;}}
    .strong{{fill:#b45f06 !important;}}
    .muted{{opacity:.5}}
    /* un comentario, y una regla que no se entiende: */
    a:hover{{fill:red}}
  </style>
  <text id="title" x="20" y="32">Quarterly results</text>
  <g style="color:#e69138">
    {"".join(f'<rect class="st{i}" x="{30 + i * 50}" y="{250 - (i + 3) * 18}" width="40" height="{(i + 3) * 18}"/>' for i in range(10))}
    <rect class="st2 strong" x="530" y="80" width="40" height="170"/>
    <circle cx="600" cy="60" r="18" fill="currentColor"/>
    <circle cx="600" cy="110" r="18" style="fill:inherit" class="st7"/>
    <circle cx="600" cy="160" r="18" class="st9 muted"/>
  </g>
  <path class="ln" d="M50,190 L100,170 150,175 200,140 250,150 300,110 350,105 400,80 450,90 500,60"/>
  <g class="legend">
    <rect class="st3" x="30" y="270" width="12" height="12"/><text x="48" y="280">Revenue</text>
    <path class="ln" d="M130,276 h20"/><text x="156" y="280">Trend</text>
  </g>"""
    return svg(640, 300, "A drawing program's export: classes .st0 to .st9, ids, !important, inherit, "
                         "currentColor", body)


EXAMPLES = {
    "01-arcs": arcs, "02-bezier": bezier, "03-flowchart": flowchart, "04-chart": chart,
    "05-transparency": transparency, "06-clipping": clipping, "07-symbols": symbols, "08-typography": typography,
    "09-transforms": transforms, "10-compound": compound, "11-generative": generative, "12-traced": traced,
    "13-inkscape": inkscape, "14-css-export": css_export,
}


def main() -> int:
    OUT.mkdir(exist_ok=True)
    for name, make in EXAMPLES.items():
        (OUT / f"{name}.svg").write_text(make(), encoding="utf-8")
        print(f"Wrote examples/{name}.svg")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
