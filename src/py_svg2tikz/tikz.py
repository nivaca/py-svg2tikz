"""Escritura del código de TikZ a partir del modelo intermedio.

Se hace en dos pasos. Primero cada objeto pasa a una orden (\\draw, \\fill, \\node...) con sus opciones; después se
mira el conjunto: los valores de línea más frecuentes (grosor, extremos, uniones) pasan a las opciones del
tikzpicture, las listas de opciones que se repiten pasan a estilos con nombre (\\tikzset dentro del dibujo), los
colores se definen una vez, y los degradados se declaran como sombreados de PGF antes del dibujo.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

from . import __version__
from .colors import BLACK, Color, ColorNames
from .geometry import Arc, Cubic, Line, SubPath, dist, subpaths_bbox
from .model import Drawing, Gradient, ImageItem, Item, Marker, PathItem, PicUse, Scope, TextItem, TextRun
from .options import Options
from .shapes import Ellipse, Rect, arc_angles, clean, recognise
from .simplify import LEVELS, is_speck, simplify, tolerance
from .text import latex_escape
from .units import fmt

# Valores por omisión de TikZ: lo que no hace falta escribir
TIKZ_DEFAULTS = {"line width": "0.4pt", "line cap": "butt", "line join": "miter", "miter limit": "10"}
# Claves de TikZ que una clase de CSS no puede tapar
_RESERVED = {
    "draw", "fill", "red", "green", "blue", "black", "white", "gray", "thick", "thin", "dashed", "dotted", "solid",
    "rotate", "scale", "shift", "font", "text", "opacity", "color", "help", "lines", "pattern", "shading", "node",
    "circle", "rectangle", "ellipse", "line", "label", "pin", "path", "clip", "every", "left", "right", "above",
    "below", "anchor", "double", "transparent", "sharp", "rounded",
}
LATEX_SIZES = ((5, r"\tiny"), (7, r"\scriptsize"), (8, r"\footnotesize"), (9, r"\small"), (10, r"\normalsize"),
               (12, r"\large"), (14.4, r"\Large"), (17.28, r"\LARGE"), (20.74, r"\huge"), (24.88, r"\Huge"))
KIND_PREFIX = {"draw": "line", "fill": "area", "filldraw": "shape", "shade": "shaded", "shadedraw": "shaded",
               "node": "label"}


@dataclass
class Cmd:
    """One TikZ command, before it is written."""

    kind: str  # draw, fill, filldraw, shade, shadedraw, node, image, pic, scope, clip
    opts: list[str] = field(default_factory=list)  # opciones de estilo (se pueden juntar en estilos)
    extra: list[str] = field(default_factory=list)  # opciones propias (rotación...)
    state: dict[str, str] = field(default_factory=dict)  # grosor, extremos, uniones
    body: str = ""
    comment: str = ""
    classes: tuple[str, ...] = ()
    children: list[Cmd] = field(default_factory=list)
    font: str | None = None  # para los nodos de texto


class Writer:
    def __init__(self, drawing: Drawing, options: Options, source: str | None = None):
        import dataclasses

        self.d = drawing
        # Los niveles altos de --simplify escriben menos decimales
        cap = LEVELS[options.simplify][1]
        if cap is not None and options.precision > cap:
            options = dataclasses.replace(options, precision=cap)
        self.o = options
        self.tol = 0.0
        self.source = source
        self.colors = ColorNames(options.colors)
        self.libraries: set[str] = set()
        self.shadings: dict[str, str] = {}  # especificación -> nombre
        self.declarations: list[str] = []
        self.picture_opts: list[str] = []
        self.has_nodes = False
        self.style_defs: list[tuple[str, list[str]]] = []
        self.pics: dict[str, list[Cmd]] = {}

    # ----------------------------------------------------------------- números

    def n(self, v: float) -> str:
        return fmt(v, self.o.precision)

    def pt(self, v: float) -> str:
        return fmt(v, 2) + "pt"

    def coord(self, p) -> str:
        return f"({self.n(p[0])},{self.n(p[1])})"

    def dim(self, v: float) -> str:
        """A length in the output unit, as a TeX dimension."""
        return self.n(v) + self.o.unit

    def color(self, c: Color) -> str:
        return self.colors.name(c)

    def color_opt(self, key: str, c: Color, bare: bool) -> str:
        name = self.color(c)
        if bare and not name.startswith("{"):
            return name
        return f"{key}={name}"

    # ----------------------------------------------------------------- órdenes

    def commands(self, items: list[Item]) -> list[Cmd]:
        out = []
        for it in items:
            cmd = None
            if isinstance(it, PathItem):
                cmd = self.path_cmd(it)
            elif isinstance(it, TextItem):
                cmd = self.text_cmd(it)
            elif isinstance(it, ImageItem):
                cmd = self.image_cmd(it)
            elif isinstance(it, Scope):
                cmd = self.scope_cmd(it)
            elif isinstance(it, PicUse):
                cmd = Cmd("pic", body=f"\\pic at {self.coord(it.pos)} {{{it.name}}};")
            if cmd is None:
                continue
            cmd.comment = cmd.comment or it.comment
            cmd.classes = it.classes
            out.append(cmd)
        return out

    def scope_cmd(self, s: Scope) -> Cmd | None:
        children = self.commands(s.children)
        if not children:
            return None
        cmd = Cmd("scope", children=children, comment=s.label or s.comment)
        if s.opacity < 1:
            cmd.extra = ["transparency group", f"opacity={fmt(s.opacity, 3)}"]
        if s.clip:
            body = self.path_body(s.clip, single_extra=None)
            opts = "[even odd rule]" if s.clip_even_odd else ""
            cmd.children.insert(0, Cmd("clip", body=f"\\clip{opts} {body};"))
        return cmd

    def path_cmd(self, it: PathItem) -> Cmd | None:
        st = it.style
        stroke = st.stroke
        fill = st.fill
        if isinstance(stroke, Gradient):
            stroke = stroke.average()
        shading = None
        if isinstance(fill, Gradient):
            shading = self.shading(fill, it.subpaths)
            if shading is None:
                fill = fill.average()
        if stroke is None and fill is None:
            return None
        if shading:
            kind = "shadedraw" if stroke is not None else "shade"
        elif stroke is not None and fill is not None:
            kind = "filldraw"
        elif stroke is not None:
            kind = "draw"
        else:
            kind = "fill"
        opts: list[str] = []
        state: dict[str, str] = {}
        if kind == "draw":
            if stroke != BLACK:
                opts.append(self.color_opt("draw", stroke, True))
        elif kind == "fill":
            if fill != BLACK:
                opts.append(self.color_opt("fill", fill, True))
        elif kind == "filldraw":
            opts.append(self.color_opt("draw", stroke, False))
            opts.append(self.color_opt("fill", fill, False))
        else:
            if stroke is not None:
                opts.append(self.color_opt("draw", stroke, False))
            opts.extend(shading)
        if stroke is not None:
            state["line width"] = self.pt(st.line_width)
            state["line cap"] = st.cap
            # Uniones solo donde hay esquinas
            if any(len(sp.segments) > 1 or sp.closed for sp in it.subpaths):
                state["line join"] = st.join
                state["miter limit"] = fmt(st.miter_limit, 2)
            if st.dash:
                pattern = " ".join(f"{'on' if i % 2 == 0 else 'off'} {self.pt(v)}" for i, v in enumerate(st.dash))
                opts.append(f"dash pattern={pattern}")
                if st.dash_offset:
                    opts.append(f"dash phase={self.pt(st.dash_offset)}")
            if st.stroke_opacity < 1:
                opts.append(f"draw opacity={fmt(st.stroke_opacity, 3)}")
            arrows = self.arrows(st.start, st.end, stroke)
            if arrows and any(isinstance(seg, (Cubic, Arc)) for sp in it.subpaths for seg in sp.segments):
                # Puntas sobre curvas: que se doblen con ellas (si no, una punta grande se tuerce)
                self.libraries.add("bending")
            if arrows:
                opts.append(arrows)
                # Como en SVG, la punta puede pasar del final del trazado
                if st.start and st.start.extend > 0.3:
                    opts.append(f"shorten <=-{self.pt(st.start.extend)}")
                if st.end and st.end.extend > 0.3:
                    opts.append(f"shorten >=-{self.pt(st.end.extend)}")
        if fill is not None or shading:
            if st.fill_opacity < 1:
                opts.append(f"fill opacity={fmt(st.fill_opacity, 3)}")
            if st.even_odd and len(it.subpaths) > 1:
                opts.append("even odd rule")
        if st.opacity < 1:
            opts.append(f"opacity={fmt(st.opacity, 3)}")
        extra: list[str] = []
        body = self.path_body(it.subpaths, extra)
        if not body:
            return None
        return Cmd(kind, opts=opts, extra=extra, state=state, body=body)

    def arrows(self, start: Marker | None, end: Marker | None, stroke: Color | None = None) -> str:
        if not start and not end:
            return ""
        self.libraries.add("arrows.meta")

        def tip(m: Marker | None) -> str:
            if not m:
                return ""
            args = [f"length={self.pt(m.length)}", f"width={self.pt(m.width)}"]
            if m.open:
                args.append("open")
            if m.reversed:
                args.append("reversed")
            if m.color is not None and m.color != stroke:
                name = self.color(m.color)
                args.append(f"color={name}, fill={name}")
            if m.tip in ("Circle", "Square") or m.tip == "Bar":
                args = args[1:] if m.tip == "Bar" else args
            return f"{m.tip}[{', '.join(args)}]"

        left = f"{{{tip(start)}}}" if start else ""
        right = f"{{{tip(end)}}}" if end else ""
        return f"{left}-{right}"

    # ----------------------------------------------------------------- trazados

    def eps(self, subpaths) -> float:
        box = subpaths_bbox(subpaths)
        diag = math.hypot(box[2] - box[0], box[3] - box[1]) if box else 0.0
        return max(diag * self.o.tolerance, 0.5 * 10 ** -self.o.precision)

    def path_body(self, subpaths: list[SubPath], single_extra) -> str:
        """The path of a command: rectangles, circles and ellipses where they are, segments elsewhere."""
        eps = max(self.eps(subpaths), self.tol)
        o = self.o
        parts = []
        if self.tol and o.simplify in ("high", "extreme") and len(subpaths) > 1:
            # Fuera las motas (pero no todo el trazado)
            kept = [sp for sp in subpaths if not is_speck(sp, self.tol)]
            subpaths = kept or subpaths
        for sp in subpaths:
            sp = clean(sp, eps) if o.shapes else sp
            if self.tol:
                sp = simplify(sp, self.tol)
            if not sp.segments:
                continue
            shape = recognise(sp, eps) if o.shapes else None
            only = len(subpaths) == 1 and single_extra is not None
            if isinstance(shape, Rect) and (shape.radius == 0 or only):
                if shape.radius:
                    single_extra.append(f"rounded corners={self.dim(shape.radius)}")
                parts.append(f"{self.coord(shape.p0)} rectangle {self.coord(shape.p1)}")
                continue
            if isinstance(shape, Ellipse) and (shape.rotation == 0 or only):
                c = self.coord(shape.center)
                if shape.rotation:
                    single_extra.append(f"rotate around={{{fmt(shape.rotation, 2)}:{c}}}")
                if shape.is_circle:
                    parts.append(f"{c} circle[radius={self.n(shape.rx)}]")
                else:
                    parts.append(f"{c} ellipse[x radius={self.n(shape.rx)}, y radius={self.n(shape.ry)}]")
                continue
            parts.append(self.segments(sp))
        return self.wrap(" ".join(parts))

    def segments(self, sp: SubPath) -> str:
        out = [self.coord(sp.start)]
        segs = list(sp.segments)
        for i, s in enumerate(segs):
            last = i == len(segs) - 1
            # La última curva de un trazado cerrado termina en cycle
            to_cycle = last and sp.closed and dist(s.end, sp.start) < 10 ** -(self.o.precision + 1)
            if isinstance(s, Line):
                out.append(f"-- {self.coord(s.end)}")
            elif isinstance(s, Cubic):
                target = "cycle" if to_cycle else self.coord(s.end)
                out.append(f".. controls {self.coord(s.c1)} and {self.coord(s.c2)} .. {target}")
                if to_cycle:
                    return " ".join(out)
            else:
                angles = arc_angles(s)
                if angles is None:
                    for c in s.to_cubics():
                        out.append(f".. controls {self.coord(c.c1)} and {self.coord(c.c2)} .. {self.coord(c.end)}")
                else:
                    a0, a1, rx, ry = angles
                    if abs(rx - ry) <= 1e-9 + 1e-6 * rx:
                        radius = f"radius={self.n(rx)}"
                    else:
                        radius = f"x radius={self.n(rx)}, y radius={self.n(ry)}"
                    out.append(f"arc[start angle={fmt(a0, 2)}, end angle={fmt(a1, 2)}, {radius}]")
        if sp.closed:
            out.append("-- cycle")
        return " ".join(out)

    def wrap(self, text: str) -> str:
        """Long paths broken into lines (before a -- or a ..), indented."""
        width = self.o.wrap
        if not width or len(text) <= width:
            return text
        tokens = re.split(r" (?=--|\.\. controls|arc\[|\(\S+\) (?:rectangle|circle|ellipse)|\([^)]*\) --)",
                          text)
        lines, line = [], ""
        for tok in tokens:
            if line and len(line) + 1 + len(tok) > width:
                lines.append(line)
                line = tok
            else:
                line = f"{line} {tok}" if line else tok
        lines.append(line)
        return "\n    ".join(lines)

    # ----------------------------------------------------------------- sombreados

    def shading(self, g: Gradient, subpaths) -> list[str] | None:
        """The options of a PGF shading for a gradient fill (declared once), or None to use one colour."""
        if self.o.gradients != "shade":
            return None
        box = subpaths_bbox(subpaths)
        if not box:
            return None
        w, h = box[2] - box[0], box[3] - box[1]
        if w <= 1e-9 or h <= 1e-9:
            return None
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2

        # El espacio normalizado de PGF: la caja del trazado es el cuadrado de 50bp del centro
        def norm(p):
            return ((p[0] - cx) / w * 50, (p[1] - cy) / h * 50)

        def rgb(c: Color) -> str:
            return f"({fmt(c.r, 4)},{fmt(c.g, 4)},{fmt(c.b, 4)})"

        stops = g.stops
        if g.kind == "linear":
            n1, n2 = norm(g.p1), norm(g.p2)
            v = (n2[0] - n1[0], n2[1] - n1[1])
            length = math.hypot(*v)
            if length < 1e-9:
                return None
            u = (v[0] / length, v[1] / length)
            base = n1[0] * u[0] + n1[1] * u[1]
            positions = [50 + base + s.offset * length for s in stops]
            specs = self.spread(positions, stops, 0, 100, rgb)
            spec = "; ".join(specs)
            angle = math.degrees(math.atan2(v[1], v[0])) - 90
            name = self.declare("vertical", spec, "{100bp}")
            return [f"shading={name}", f"shading angle={fmt(angle, 2)}"]
        nc = norm(g.p1)
        if math.hypot(*nc) > 1:
            self.d.warnings.append("a radial gradient off the centre of its shape is drawn centred")
        r = math.hypot(norm(g.p2)[0] - nc[0], norm(g.p2)[1] - nc[1])
        if r < 1e-9:
            return None
        positions = [s.offset * r for s in stops]
        specs = self.spread(positions, stops, 0, 50, rgb)
        f = norm(g.focus) if g.focus else nc
        fx, fy = f[0] - nc[0], f[1] - nc[1]
        name = self.declare("radial", "; ".join(specs), f"{{\\pgfpoint{{{fmt(fx, 2)}bp}}{{{fmt(fy, 2)}bp}}}}")
        return [f"shading={name}"]

    @staticmethod
    def spread(positions, stops, lo, hi, rgb) -> list[str]:
        """Colour specs from LO to HI bp: the first and last colours carried to the ends."""
        specs = [f"rgb({lo}bp)={rgb(stops[0].color)}"]
        last = lo
        for p, s in zip(positions, stops):
            p = min(hi, max(lo, p))
            if p <= last:
                p = last + 0.01 if last + 0.01 <= hi else last
            if p > hi:
                continue
            specs.append(f"rgb({fmt(p, 2)}bp)={rgb(s.color)}")
            last = p
        if last < hi:
            specs.append(f"rgb({hi}bp)={rgb(stops[-1].color)}")
        return specs

    def declare(self, kind: str, spec: str, arg: str) -> str:
        key = f"{kind}|{arg}|{spec}"
        if key not in self.shadings:
            name = f"svgshade{len(self.shadings) + 1}"
            self.shadings[key] = name
            macro = r"\pgfdeclareverticalshading" if kind == "vertical" else r"\pgfdeclareradialshading"
            self.declarations.append(f"{macro}{{{name}}}{arg}{{{spec}}}")
        return self.shadings[key]

    # ----------------------------------------------------------------- texto e imágenes

    def font(self, size: float | None, family: str, bold: bool, italic: bool) -> str:
        o = self.o
        parts = []
        if size is not None and o.font_size == "exact":
            parts.append(f"\\fontsize{{{fmt(size, 2)}}}{{{fmt(size * 1.2, 2)}}}\\selectfont")
        elif size is not None and o.font_size == "latex":
            parts.append(min(LATEX_SIZES, key=lambda s: abs(s[0] - size))[1])
        parts.append({"serif": r"\rmfamily", "sans": r"\sffamily", "mono": r"\ttfamily"}.get(family, ""))
        if bold:
            parts.append(r"\bfseries")
        if italic:
            parts.append(r"\itshape")
        return "".join(parts)

    def text_cmd(self, t: TextItem) -> Cmd | None:
        body = "".join(self.run(r, t) for r in t.runs)
        if not body.strip():
            return None
        self.has_nodes = True
        anchors = {
            "base": {"start": "base west", "middle": "base", "end": "base east"},
            "mid": {"start": "west", "middle": "center", "end": "east"},
            "top": {"start": "north west", "middle": "north", "end": "north east"},
        }[t.baseline]
        opts = []
        anchor = anchors.get(t.anchor, "base west")
        opts.append(f"anchor={anchor}")
        if t.color is not None and t.color != BLACK:
            opts.append(self.color_opt("text", t.color, False))
        if t.opacity < 1:
            opts.append(f"text opacity={fmt(t.opacity, 3)}")
        extra = []
        if abs(t.rotation) > 0.005:
            extra.append(f"rotate={fmt(t.rotation, 2)}")
        font = self.font(t.size, t.family, t.bold, t.italic)
        return Cmd("node", opts=opts, extra=extra, body=f"at {self.coord(t.pos)} {{{body}}};", font=font)

    def run(self, r: TextRun, t: TextItem) -> str:
        text = latex_escape(r.text, t.mode or self.o.text_mode)
        if r.shift:
            if self.o.subsup == "math":
                text = f"$^{{{text}}}$" if r.shift == "super" else f"$_{{{text}}}$"
            else:
                text = f"\\text{r.shift}script{{{text}}}"
        if r.size is not None and self.o.font_size != "none":
            text = f"{{{self.font(r.size, '', False, False)} {text}}}"
        if r.bold is not None:
            text = f"{{\\{'bfseries' if r.bold else 'mdseries'} {text}}}"
        if r.italic is not None:
            text = f"{{\\{'itshape' if r.italic else 'upshape'} {text}}}"
        if r.color is not None:
            name = self.color(r.color)
            if name.startswith("{"):
                # Sin nombre: \textcolor con el modelo RGB
                rgb = ",".join(str(round(v * 255)) for v in (r.color.r, r.color.g, r.color.b))
                text = f"\\textcolor[RGB]{{{rgb}}}{{{text}}}"
            else:
                text = f"\\textcolor{{{name}}}{{{text}}}"
        return text

    def image_cmd(self, im: ImageItem) -> Cmd | None:
        self.has_nodes = True
        opts = ["anchor=south west"]
        extra = []
        if abs(im.rotation) > 0.005:
            extra.append(f"rotate={fmt(im.rotation, 2)}")
        if im.opacity < 1:
            extra.append(f"opacity={fmt(im.opacity, 3)}")
        graphic = f"\\includegraphics[width={self.dim(im.width)}, height={self.dim(im.height)}]{{{im.filename}}}"
        return Cmd("image", opts=opts, extra=extra, body=f"at {self.coord(im.pos)} {{{graphic}}};")

    # ----------------------------------------------------------------- el conjunto

    def all_cmds(self, cmds: list[Cmd]):
        for c in cmds:
            yield c
            yield from self.all_cmds(c.children)

    def every(self):
        """Every command, in the drawing and in the pics."""
        yield from self.all_cmds(self.main)
        for content in self.pics.values():
            yield from self.all_cmds(content)

    def hoist(self):
        """The most common line settings and font go to the picture; commands keep only what differs."""
        defaults = dict(TIKZ_DEFAULTS)
        stroked = [c for c in self.every() if c.state]
        if self.o.hoist and stroked:
            for key in ("line width", "line cap", "line join", "miter limit"):
                values = [c.state[key] for c in stroked if key in c.state
                          and (key != "miter limit" or c.state["line join"] == "miter")]
                if not values:
                    continue
                value, count = Counter(values).most_common(1)[0]
                if value != defaults[key] and popular(values):
                    defaults[key] = value
                    self.picture_opts.append(f"{key}={value}")
        for c in stroked:
            for key in ("line width", "line cap", "line join", "miter limit"):
                if key not in c.state or (key == "miter limit" and c.state["line join"] != "miter"):
                    continue
                if c.state[key] != defaults[key]:
                    c.opts.append(f"{key}={c.state[key]}")
        nodes = [c for c in self.every() if c.kind == "node"]
        node_style = ["inner sep=0pt", "outer sep=0pt"] if self.has_nodes else []
        if nodes:
            fonts = Counter(c.font for c in nodes)
            common, count = fonts.most_common(1)[0]
            if self.o.hoist and common and popular([c.font for c in nodes]):
                node_style.append(f"font={{{common}}}")
            else:
                common = ""
            for c in nodes:
                if c.font != common:
                    c.opts.append(f"font={{{c.font}}}")
        if node_style:
            self.picture_opts.append(f"every node/.style={{{', '.join(node_style)}}}")

    def factor(self):
        """Option lists used often become named styles: whole lists first, then the paint they share."""
        if not self.o.styles:
            return
        self.used: set[str] = set()
        self.numbers: Counter = Counter()
        cmds = [c for c in self.every() if c.kind in KIND_PREFIX and c.opts]
        self.factor_by(cmds, lambda c: tuple(c.opts))
        # Segunda pasada: los colores y trazos que comparten órdenes de grosor distinto
        rest = [c for c in cmds if not (len(c.opts) == 1 and c.opts[0] in self.used)]
        self.factor_by(rest, lambda c: tuple(o for o in c.opts if is_paint(o)), part=True)

    def factor_by(self, cmds: list[Cmd], key_of, part: bool = False):
        counts = Counter(key_of(c) for c in cmds)
        names: dict[tuple, str] = {}
        for c in cmds:
            key = key_of(c)
            if not key or counts[key] < self.o.style_threshold or (len(key) < 2 and len(key[0]) < 20):
                continue
            if key not in names:
                group = [x for x in cmds if key_of(x) == key]
                names[key] = self.style_name(c.kind, group)
                self.style_defs.append((names[key], list(key)))
            if part:
                # El estilo en el lugar de esas opciones; las demás quedan
                rest = [o for o in c.opts if o not in key]
                c.opts = [names[key]] + rest
            else:
                c.opts = [names[key]]

    def style_name(self, kind: str, group: list[Cmd]) -> str:
        """The CSS class all of GROUP share, if it can be a name; else line1, area2..."""
        common = set(group[0].classes)
        for x in group[1:]:
            common &= set(x.classes)
        for cls in sorted(common):
            if re.fullmatch(r"[A-Za-z][A-Za-z0-9-]*", cls) and cls not in _RESERVED and cls not in self.used:
                self.used.add(cls)
                return cls
        prefix = KIND_PREFIX[kind]
        while True:
            self.numbers[prefix] += 1
            name = f"{prefix}{self.numbers[prefix]}"
            if name not in self.used:
                self.used.add(name)
                return name

    # ----------------------------------------------------------------- salida

    def render_cmds(self, cmds: list[Cmd], indent: str) -> list[str]:
        lines = []
        for c in cmds:
            if c.comment and self.o.comments:
                lines.append(f"{indent}% {c.comment}")
            options = c.opts + c.extra
            opt = f"[{', '.join(options)}]" if options else ""
            if c.kind == "scope":
                lines.append(f"{indent}\\begin{{scope}}{opt}")
                lines.extend(self.render_cmds(c.children, indent + "  "))
                lines.append(f"{indent}\\end{{scope}}")
            elif c.kind in ("clip", "pic"):
                lines.append(indent + c.body.replace("\n", "\n" + indent))
            elif c.kind in ("node", "image"):
                lines.append(f"{indent}\\node{opt} {c.body}".replace("\n", "\n" + indent))
            else:
                lines.append(f"{indent}\\{c.kind}{opt} {c.body};".replace("\n", "\n" + indent))
        return lines

    def write(self) -> str:
        d = self.d
        o = self.o
        if o.simplify != "none":
            from .geometry import union_bbox

            box = union_bbox([d.canvas] + [i.bbox() for i in d.items]) if d.canvas else None
            if box:
                self.tol = tolerance(o.simplify, math.hypot(box[2] - box[0], box[3] - box[1]))
        self.main = self.commands(d.items)
        for name, content in d.pics.items():
            self.pics[name] = self.commands(content)
        self.hoist()
        self.factor()
        body = []
        if o.bbox in ("canvas", "clip") and d.canvas:
            c = d.canvas
            rect = f"{self.coord((c[0], c[1]))} rectangle {self.coord((c[2], c[3]))}"
            body.append(f"  \\useasboundingbox {rect};" if o.bbox == "canvas" else f"  \\clip {rect};")
        body.extend(self.render_cmds(self.main, "  "))
        popts = []
        if o.unit != "cm":
            popts.append(f"x=1{o.unit}, y=1{o.unit}")
        popts.extend(self.picture_opts)
        for name, opts in self.style_defs:
            popts.append(f"{name}/.style={{{', '.join(opts)}}}")
        for name, content in self.pics.items():
            inner = "\n".join(self.render_cmds(content, "      "))
            popts.append(f"{name}/.pic={{\n{inner}\n    }}")
        out = []
        colors = self.colors.definitions()
        if o.header:
            src = f" from {self.source}" if self.source else ""
            out.append(f"% Converted{src} by py-svg2tikz {__version__}")
            needs = ["\\usepackage{tikz}"]
            if self.libraries:
                needs.append(f"\\usetikzlibrary{{{','.join(sorted(self.libraries))}}}")
            if not o.standalone:
                out.append("% Needs: " + " ".join(needs))
            if d.title:
                out.append(f"% Title: {d.title}")
        out.extend(self.declarations)
        out.extend(colors)
        if popts:
            if sum(len(p) for p in popts) < 60 and not self.pics:
                out.append(f"\\begin{{tikzpicture}}[{', '.join(popts)}]")
            else:
                out.append("\\begin{tikzpicture}[")
                out.extend(f"    {p}," for p in popts)
                out.append("  ]")
        else:
            out.append("\\begin{tikzpicture}")
        out.extend(body)
        out.append("\\end{tikzpicture}")
        text = "\n".join(out) + "\n"
        if o.standalone:
            libs = f"\\usetikzlibrary{{{','.join(sorted(self.libraries))}}}\n" if self.libraries else ""
            text = (f"\\documentclass[tikz,border=1pt]{{standalone}}\n{libs}\\begin{{document}}\n{text}"
                    "\\end{document}\n")
        return text


def popular(values: list) -> bool:
    """Whether the most common of VALUES is used twice or more, and more than any other."""
    top = Counter(values).most_common(2)
    return top[0][1] >= 2 and (len(top) == 1 or top[0][1] > top[1][1])


_PAINT = re.compile(r"^(draw|fill|text|dash pattern|dash phase|shading|shading angle)=|^[A-Za-z][A-Za-z0-9]*$")


def is_paint(option: str) -> bool:
    """Colours, dashes and shadings: the options that a style of colours gathers."""
    return bool(_PAINT.match(option)) and option not in ("even odd rule",)


def write(drawing: Drawing, options: Options, source: str | None = None) -> str:
    return Writer(drawing, options, source).write()

