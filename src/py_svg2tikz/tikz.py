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
from .colors import BLACK, Color, ColorNames, ColorTransform, parse_replacements, spec
from .geometry import Arc, Cubic, Line, SubPath, dist, subpaths_bbox
from .model import Drawing, Gradient, ImageItem, Item, Marker, PathItem, Pattern, PicUse, Scope, TextItem, TextRun
from .options import Options
from .shapes import Ellipse, Rect, arc_angles, clean, recognise
from .simplify import LEVELS, Params, is_speck, simplify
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

    kind: str  # draw, fill, filldraw, shade, shadedraw, node, image, pic, scope, clip, group
    opts: list[str] = field(default_factory=list)  # opciones de estilo (se pueden juntar en estilos)
    extra: list[str] = field(default_factory=list)  # opciones propias (rotación...)
    state: dict[str, str] = field(default_factory=dict)  # grosor, extremos, uniones
    body: str = ""
    comment: str = ""
    classes: tuple[str, ...] = ()
    children: list[Cmd] = field(default_factory=list)
    font: str | None = None  # para los nodos de texto
    box: tuple | None = None  # la caja de un trazado, con su grosor (para juntar rellenos que no se tocan)


class Writer:
    def __init__(self, drawing: Drawing, options: Options, source: str | None = None):
        self.d = drawing
        self.o = options  # (write() fija los decimales, si son automáticos)
        self.sp = Params()
        self.stats = {"segments in": 0, "segments out": 0, "specks": 0, "repeats": 0, "merged": 0}
        self.source = source
        self.colors = ColorNames(options.colors, options.color_model)
        # Los cambios de color, para todos los colores del dibujo
        self.fx = ColorTransform(options.color_filter, options.brightness, options.contrast, options.saturation,
                                 options.hue, parse_replacements(options.replace_colors))
        self.libraries: set[str] = set()
        self.shadings: dict[str, str] = {}  # especificación -> nombre
        self.declarations: list[str] = []
        # Lo que se declara dentro del dibujo: las máscaras (fuera, standalone[tikz] haría una página de cada una)
        self.inner_declarations: list[str] = []
        self.picture_opts: list[str] = []
        self.has_nodes = False
        self.style_defs: list[tuple[str, list[str]]] = []
        self.pics: dict[str, list[Cmd]] = {}

    # ----------------------------------------------------------------- números

    def warn(self, message: str):
        if message not in self.d.warnings:
            self.d.warnings.append(message)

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
        cmd = Cmd("scope", children=children, comment=(s.label or s.comment) if not s.overlay or self.o.comments
                  else "")
        if s.opacity < 1:
            cmd.extra = ["transparency group", f"opacity={fmt(s.opacity, 3)}"]
        if s.clip:
            body = self.path_body(s.clip, single_extra=None, oriented=not s.clip_even_odd and len(s.clip) > 1)
            opts = "[even odd rule]" if s.clip_even_odd else ""
            cmd.children.insert(0, Cmd("clip", body=f"\\clip{opts} {body};"))
        if s.mask:
            # (la atenuación de un scope la fija un trazado dentro de él)
            cmd.children.insert(0, Cmd("fading", body=f"\\path[overlay, {', '.join(self.mask(s.mask))}] (0,0);"))
        if s.overlay:
            # (Beamer: la capa solo en sus diapositivas; sin scope si no tiene opciones)
            inner = cmd.children if not (cmd.opts or cmd.extra) else [cmd]
            comment, cmd.comment = cmd.comment, ""
            return Cmd("overlay", body=s.overlay, children=inner, comment=comment)
        return cmd

    def code(self, items, indent: str = "    ") -> str:
        """The commands of ITEMS for a picture of their own (a pattern's tile, a fading): each command with all
        its options, since the drawing's common ones don't reach there."""
        cmds = self.commands(items)
        for c in self.all_cmds(cmds):
            for k, v in c.state.items():
                if v != TIKZ_DEFAULTS[k] and not (k == "miter limit" and c.state.get("line join") != "miter"):
                    c.opts.append(f"{k}={v}")
            c.state = {}
        return "\n".join(self.render_cmds(cmds, indent))

    def mask(self, mask) -> list[str]:
        """Options that fade a scope by MASK: a fading picture of its content in grey (the luminance of each
        colour), on black where the region has nothing, placed back where the mask is."""
        x0, y0, x1, y1 = mask.region
        u = self.o.unit
        fx = self.fx

        def luminance(c):
            c = fx(c)
            v = 0.2125 * c.r + 0.7154 * c.g + 0.0721 * c.b
            return Color(v, v, v)

        # Los colores del contenido, en gris (también los de sus degradados)
        self.fx = luminance
        try:
            code = self.code(mask.items)
        finally:
            self.fx = fx
        region = f"{self.coord((x0, y0))} rectangle {self.coord((x1, y1))}"
        key = f"mask|{region}|{code}"
        if key not in self.shadings:
            name = f"svgmask{sum(1 for k in self.shadings if k.startswith('mask|')) + 1}"
            self.shadings[key] = name
            scale_opts = f", x=1{u}, y=1{u}" if u != "cm" else ""
            self.inner_declarations.append(
                f"\\begin{{tikzfadingfrompicture}}[name={name}{scale_opts}]\n"
                f"  \\path[use as bounding box] {region};\n  \\clip {region};\n"
                f"  \\fill[black] {region};\n{code}\n\\end{{tikzfadingfrompicture}}")
        self.libraries.add("fadings")
        cx, cy = self.n((x0 + x1) / 2), self.n((y0 + y1) / 2)
        return [f"scope fading={self.shadings[key]}", "fit fading=false",
                f"fading transform={{shift={{({cx}{u},{cy}{u})}}}}"]

    def path_cmd(self, it: PathItem) -> Cmd | None:
        st = it.style
        stroke = st.stroke.average() if isinstance(st.stroke, (Gradient, Pattern)) else st.stroke
        stroke = self.fx(stroke) if stroke is not None else None
        fill = st.fill if isinstance(st.fill, (Gradient, Pattern)) or st.fill is None else self.fx(st.fill)
        pattern = None
        if isinstance(fill, Pattern):
            pattern = self.pattern(fill)
            fill = None
        shading = None
        if isinstance(fill, Gradient):
            shading = self.shading(fill, it.subpaths)
            if shading is None:
                fill = self.fx(fill.average())
        if stroke is None and fill is None and pattern is None:
            return None
        extra: list[str] = []
        # Con la regla nonzero y varias partes, el sentido de cada parte hace agujeros o no: se conserva
        oriented = (st.fill is not None) and not st.even_odd and len(it.subpaths) > 1
        body = self.path_body(it.subpaths, extra, oriented)
        if not body:
            return None
        fill_opts: list[str] = []
        if (fill is not None or shading) and st.fill_opacity < 1:
            fill_opts.append(f"fill opacity={fmt(st.fill_opacity, 3)}")
        # La regla par-impar cambia algo si hay varias partes, o una sola que se corta a sí misma (una estrella)
        eo = ["even odd rule"] if st.even_odd and (len(it.subpaths) > 1 or crosses_itself(it.subpaths[0])) else []
        whole = [f"opacity={fmt(st.opacity, 3)}"] if st.opacity < 1 else []
        stroke_opts, state = self.stroke_opts(st, stroke, it.subpaths) if stroke is not None else ([], {})
        if shading and "rect" in shading:
            # Sombreado exacto: el trazado recorta un rectángulo sombreado a la medida del degradado
            x0, y0, x1, y1 = shading["rect"]
            clip = Cmd("clip", body=f"\\clip{self.optlist(extra + eo)} {body};")
            shade = Cmd("shade", opts=shading["opts"] + fill_opts,
                        body=f"{self.coord((x0, y0))} rectangle {self.coord((x1, y1))}")
            group = [Cmd("scope", extra=whole, children=[clip, shade])]
            if stroke is not None:
                group.append(Cmd("draw", opts=self.bare(stroke_opts, stroke) + whole, extra=extra, state=state,
                                 body=body))
            return Cmd("group", children=group)
        if pattern:
            # (un relleno con patrón: \path, o \draw si además tiene trazo)
            stroke_opts = self.bare(stroke_opts, stroke) if stroke is not None else []
            kind = "draw" if stroke is not None else "path"
            opts = stroke_opts + [f"pattern={pattern}"] + fill_opts + eo + whole
            return Cmd(kind, opts=opts, extra=extra, state=state, body=body)
        if shading:
            kind = "shadedraw" if stroke is not None else "shade"
        elif stroke is not None and fill is not None:
            kind = "filldraw"
        elif stroke is not None:
            kind = "draw"
        else:
            kind = "fill"
        opts: list[str] = []
        if kind == "fill":
            if fill != BLACK:
                opts.append(self.color_opt("fill", fill, True))
        elif kind == "filldraw":
            opts.append(self.color_opt("fill", fill, False))
        elif kind in ("shade", "shadedraw"):
            opts.extend(shading["opts"])
        if kind == "draw":
            stroke_opts = self.bare(stroke_opts, stroke)
        elif stroke == BLACK and stroke_opts:
            # (el negro es el color de TikZ: no hace falta decirlo)
            stroke_opts = stroke_opts[1:]
        if stroke is not None and stroke != BLACK:
            opts = stroke_opts[:1] + opts + stroke_opts[1:]
        elif stroke is not None:
            opts = opts + stroke_opts
        opts += fill_opts + eo + whole
        cmd = Cmd(kind, opts=opts, extra=extra, state=state, body=body)
        box = subpaths_bbox(it.subpaths)
        if box:
            # (con medio grosor de línea a cada lado, en unidades de salida)
            pad = (st.line_width / self.pt_per_unit() / 2) if stroke is not None else 0.0
            cmd.box = (box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad)
        return cmd

    def pattern(self, p: Pattern) -> str:
        """The name of a TikZ pattern for P (declared once, with patterns.meta): its tile drawn by this writer."""
        key = f"pattern|{p.key}"
        if key in self.shadings:
            return self.shadings[key]
        name = f"svgpattern{sum(1 for k in self.shadings if k.startswith('pattern|')) + 1}"
        self.shadings[key] = name
        self.libraries.add("patterns.meta")
        code = self.code(p.items)
        u = self.o.unit
        if u != "cm":
            code = f"    \\begin{{scope}}[x=1{u}, y=1{u}]\n{code}\n    \\end{{scope}}"
        a, b, c, d, e, f = p.cm
        w, h = self.n(p.width), self.n(p.height)
        tfm = (f"cm={{{fmt(a, 6)},{fmt(b, 6)},{fmt(c, 6)},{fmt(d, 6)},({self.n(e)}{u},{self.n(f)}{u})}}")
        self.declarations.append(
            f"\\tikzdeclarepattern{{name={name}, type=colored,\n"
            f"  bounding box={{(0{u},-{h}{u}) and ({w}{u},0{u})}}, tile size={{({w}{u},{h}{u})}},\n"
            f"  tile transformation={{{tfm}}},\n  code={{\n{code}\n  }}}}")
        return name

    def stroke_opts(self, st, stroke: Color, subpaths) -> tuple[list[str], dict[str, str]]:
        """The options of a stroke (its colour first) and its line settings, kept apart for hoisting."""
        opts = [self.color_opt("draw", stroke, False)]
        state = {"line width": self.pt(st.line_width), "line cap": st.cap}
        # Uniones solo donde hay esquinas
        if any(len(sp.segments) > 1 or sp.closed for sp in subpaths):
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
        if arrows:
            if any(isinstance(seg, (Cubic, Arc)) for sp in subpaths for seg in sp.segments):
                # Puntas sobre curvas: que se doblen con ellas (si no, una punta grande se tuerce)
                self.libraries.add("bending")
            opts.append(arrows)
            # Como en SVG, la punta puede pasar del final del trazado
            if st.start and st.start.extend > 0.3:
                opts.append(f"shorten <=-{self.pt(st.start.extend)}")
            if st.end and st.end.extend > 0.3:
                opts.append(f"shorten >=-{self.pt(st.end.extend)}")
        return opts, state

    def bare(self, stroke_opts: list[str], stroke: Color) -> list[str]:
        """In a \\draw the colour goes without draw=, as a person writes it, and black (the default) not at all."""
        if stroke == BLACK:
            return stroke_opts[1:]
        name = self.color(stroke)
        return ([name] if not name.startswith("{") else stroke_opts[:1]) + stroke_opts[1:]

    @staticmethod
    def optlist(options: list[str]) -> str:
        return f"[{', '.join(options)}]" if options else ""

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
            if m.color is not None and self.fx(m.color) != stroke:
                name = self.color(self.fx(m.color))
                args.append(f"color={name}, fill={name}")
            if m.tip in ("Circle", "Square") or m.tip == "Bar":
                args = args[1:] if m.tip == "Bar" else args
            return f"{m.tip}[{', '.join(args)}]"

        left = f"{{{tip(start)}}}" if start else ""
        right = f"{{{tip(end)}}}" if end else ""
        return f"{left}-{right}"

    # ----------------------------------------------------------------- trazados

    # ----------------------------------------------------------------- juntar órdenes

    def merge(self, cmds: list[Cmd]) -> list[Cmd]:
        """Consecutive commands that draw alike become one, and exact repeats go (inside scopes too). A merged
        command holds at most about MERGE_LIMIT characters of path, so that TeX's memory is not exhausted."""
        out: list[Cmd] = []
        bodies: list[str] = []  # los caminos de la orden que se está juntando (se envuelven una vez, al final)
        size = 0

        def flush():
            if out and bodies and len(bodies) > 1:
                out[-1].body = self.wrap(" ".join(b.replace("\n    ", " ") for b in bodies))

        for c in cmds:
            if c.children:
                c.children = self.merge(c.children)
            prev = out[-1] if out else None
            if prev is not None and bodies and c.kind in MERGEABLE and prev.kind == c.kind and mergeable(prev, c):
                if c.body == bodies[-1]:
                    self.stats["repeats"] += 1
                    continue
                if size + len(c.body) <= MERGE_LIMIT and (c.kind == "draw" or disjoint(prev.box, c.box)):
                    bodies.append(c.body)
                    size += len(c.body)
                    prev.box = union_box(prev.box, c.box)
                    self.stats["merged"] += 1
                    continue
            flush()
            out.append(c)
            bodies = [c.body] if c.kind in MERGEABLE else []
            size = len(c.body)
        flush()
        return out

    def summary(self, commands_before: int):
        """What --simplify did, as a note (not a warning)."""
        st = self.stats
        if self.o.simplify == "none" and not self.sp.speck:
            return
        commands_after = sum(1 for c in self.every() if c.kind in MERGEABLE)
        parts = [f"segments {st['segments in']} -> {st['segments out']}",
                 f"path commands {commands_before} -> {commands_after}"]
        if st["specks"]:
            parts.append(f"{st['specks']} specks removed")
        if st["repeats"]:
            parts.append(f"{st['repeats']} repeated commands removed")
        self.d.notes.append(f"simplified (tolerance {fmt(self.sp.tol, 4)}{self.o.unit}): " + ", ".join(parts))

    def pt_per_unit(self) -> float:
        from .units import PT_PER

        return PT_PER[self.o.unit]

    def eps(self, subpaths) -> float:
        box = subpaths_bbox(subpaths)
        diag = math.hypot(box[2] - box[0], box[3] - box[1]) if box else 0.0
        return max(diag * self.o.tolerance, 0.5 * 10 ** -self.o.precision)

    def path_body(self, subpaths: list[SubPath], single_extra, oriented: bool = False) -> str:
        """The path of a command: rectangles, circles and ellipses where they are, segments elsewhere."""
        sp_params = self.sp
        eps = max(self.eps(subpaths), sp_params.tol)
        o = self.o
        parts = []
        if sp_params.speck > 0:
            # Fuera las motas (un trazado hecho solo de motas desaparece entero)
            kept = [sp for sp in subpaths if not is_speck(sp, sp_params.speck)]
            self.stats["specks"] += len(subpaths) - len(kept)
            subpaths = kept
        for sp in subpaths:
            self.stats["segments in"] += len(sp.segments)
            sp = clean(sp, eps) if o.shapes else sp
            if sp_params.tol:
                sp = simplify(sp, sp_params)
            self.stats["segments out"] += len(sp.segments)
            if not sp.segments:
                continue
            shape = recognise(sp, eps) if o.shapes else None
            only = len(subpaths) == 1 and single_extra is not None
            ccw = signed_area(sp) > 0
            if isinstance(shape, Rect) and (shape.radius == 0 or only):
                if shape.radius:
                    single_extra.append(f"rounded corners={self.dim(shape.radius)}")
                if oriented and ccw:
                    # (TikZ va en el sentido del reloj de la esquina inferior izquierda a la superior derecha;
                    # con las esquinas al revés en x, en el contrario)
                    p0, p1 = (shape.p1[0], shape.p0[1]), (shape.p0[0], shape.p1[1])
                else:
                    p0, p1 = shape.p0, shape.p1
                parts.append(f"{self.coord(p0)} rectangle {self.coord(p1)}")
                continue
            if isinstance(shape, Ellipse) and oriented and not ccw:
                # (circle y ellipse van siempre en sentido contrario al del reloj: una parte que va en el otro
                # sentido se escribe con sus segmentos, que lo conservan)
                shape = None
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
                    # Decimales de los ángulos: los que hacen falta para que el final del arco no se corra
                    d = self.angle_decimals(max(rx, ry))
                    out.append(f"arc[start angle={fmt(a0, d)}, end angle={fmt(a1, d)}, {radius}]")
        if sp.closed:
            out.append("-- cycle")
        return " ".join(out)

    def angle_decimals(self, radius: float) -> int:
        """Decimals of an angle so that, on RADIUS, its rounding moves the point less than the coordinates'."""
        if radius <= 0:
            return 2
        need = self.o.precision + math.log10(math.pi * radius / 180)
        return max(2, min(8, math.ceil(need)))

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

    def shading(self, g: Gradient, subpaths) -> dict | None:
        """A PGF shading for a gradient fill (declared once): {"opts": [...]} to shade the path itself, or with
        "rect" too, to shade that rectangle clipped by the path (when the path's box can't hold the gradient
        exactly). None to use one colour."""
        if self.o.gradients != "shade":
            return None
        box = subpaths_bbox(subpaths)
        if not box:
            return None
        w, h = box[2] - box[0], box[3] - box[1]
        if w <= 1e-9 or h <= 1e-9:
            return None
        if g.kind == "linear":
            return self.linear(g, box)
        return self.radial(g, box)

    @staticmethod
    def rgb(c: Color) -> str:
        return f"({fmt(c.r, 4)},{fmt(c.g, 4)},{fmt(c.b, 4)})"

    def linear(self, g: Gradient, box) -> dict | None:
        """PGF scales its shading to the box of the path, unevenly if the box is not square: angles change.
        That is right for a gradient in the units of the box (the SVG does the same); otherwise, unless the
        gradient runs along an axis or the box is square, a square around the path is shaded and clipped."""
        w, h = box[2] - box[0], box[3] - box[1]
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        d = (g.p2[0] - g.p1[0], g.p2[1] - g.p1[1])
        axis = abs(d[0]) <= 1e-9 * math.hypot(*d) or abs(d[1]) <= 1e-9 * math.hypot(*d)
        rect = None
        if not (g.obb or axis or abs(w - h) <= 1e-9 * max(w, h)):
            side = math.hypot(w, h)
            w = h = side
            rect = (cx - side / 2, cy - side / 2, cx + side / 2, cy + side / 2)

        # El espacio normalizado de PGF: la caja es el cuadrado de 50bp del centro
        def norm(p):
            return ((p[0] - cx) / w * 50, (p[1] - cy) / h * 50)

        n1, n2 = norm(g.p1), norm(g.p2)
        v = (n2[0] - n1[0], n2[1] - n1[1])
        length = math.hypot(*v)
        if length < 1e-9:
            return None
        u = (v[0] / length, v[1] / length)
        base = n1[0] * u[0] + n1[1] * u[1]
        positions = [50 + base + s.offset * length for s in g.stops]
        colours = "; ".join(self.spread(positions, g.stops, 0, 100, self.stop_rgb, self.space))
        angle = math.degrees(math.atan2(v[1], v[0])) - 90
        name = self.declare("vertical", colours, "{100bp}")
        out = {"opts": [f"shading={name}", f"shading angle={fmt(angle, 2)}"]}
        out["opts"] += self.fading(g, positions, 0, 100, "vertical", "{100bp}", angle)
        if rect:
            out["rect"] = rect
        return out

    def radial(self, g: Gradient, box) -> dict | None:
        """Centred on the path's box and round in its normalised space: the path is shaded. Otherwise a
        rectangle centred on the gradient, with the gradient's proportions, is shaded and clipped."""
        w, h = box[2] - box[0], box[3] - box[1]
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        ax = (g.p2[0] - g.p1[0], g.p2[1] - g.p1[1])
        ay = ((g.p3 or g.p2)[0] - g.p1[0], (g.p3 or g.p2)[1] - g.p1[1])
        a, b = math.hypot(*ax), math.hypot(*ay)
        if a < 1e-12 or b < 1e-12:
            return None
        centred = math.hypot((g.p1[0] - cx) / w, (g.p1[1] - cy) / h) * 50 <= 0.25
        aligned = abs(ax[1]) <= 1e-6 * a and abs(ay[0]) <= 1e-6 * b
        if not aligned and abs(a - b) <= 1e-6 * a and abs(ax[0] * ay[0] + ax[1] * ay[1]) <= 1e-6 * a * b:
            # Un círculo girado sigue siendo el mismo círculo
            aligned = True
        if not aligned and abs(ax[0]) <= 1e-6 * a and abs(ay[1]) <= 1e-6 * b:
            # Ejes cambiados (un giro de 90 grados): lo mismo, con los radios trocados
            aligned = True
            a, b = b, a
        round_ = aligned and abs(a / w - b / h) <= 1e-6 * (a / w)
        if centred and round_:
            rx, k, rect = a, 1.0, None
            scale_bp = 25 * 2 * rx / w  # radio del degradado, en bp
        elif aligned:
            # Cuántos radios hasta la esquina más lejana de la caja: así el rectángulo la cubre
            k = max(1.0, max(math.hypot((x - g.p1[0]) / a, (y - g.p1[1]) / b)
                             for x in (box[0], box[2]) for y in (box[1], box[3])))
            rect = (g.p1[0] - a * k, g.p1[1] - b * k, g.p1[0] + a * k, g.p1[1] + b * k)
            scale_bp = 25 / k
            w, h, cx, cy = 2 * a * k, 2 * b * k, g.p1[0], g.p1[1]
        else:
            self.warn("a radial gradient turned on its shape is drawn as if it were not turned")
            rect, scale_bp = None, 25 * 2 * a / w
        positions = [s.offset * scale_bp for s in g.stops]
        specs = self.spread(positions, g.stops, 0, 50, self.stop_rgb, self.space)
        f = g.focus or g.p1
        # El foco, en bp desde el centro, en el espacio normalizado
        fx, fy = (f[0] - g.p1[0]) / w * 50, (f[1] - g.p1[1]) / h * 50
        name = self.declare("radial", "; ".join(specs), f"{{\\pgfpoint{{{fmt(fx, 2)}bp}}{{{fmt(fy, 2)}bp}}}}")
        out = {"opts": [f"shading={name}"]}
        out["opts"] += self.fading(g, positions, 0, 50, "radial",
                                   f"{{\\pgfpoint{{{fmt(fx, 2)}bp}}{{{fmt(fy, 2)}bp}}}}", None)
        if rect:
            out["rect"] = rect
        return out

    @staticmethod
    def spread(positions, stops, lo, hi, value, space: str = "rgb") -> list[str]:
        """Colour specs from LO to HI bp: the first and last stops carried to the ends. VALUE gives the
        values of a stop in SPACE (rgb, cmyk, gray): its colour for a shading, its opacity as a grey for a
        fading."""
        specs = [f"{space}({lo}bp)={value(stops[0])}"]
        last = lo
        for p, s in zip(positions, stops):
            p = min(hi, max(lo, p))
            if p <= last:
                p = last + 0.01 if last + 0.01 <= hi else last
            if p > hi:
                continue
            specs.append(f"{space}({fmt(p, 2)}bp)={value(s)}")
            last = p
        if last < hi:
            specs.append(f"{space}({hi}bp)={value(stops[-1])}")
        return specs

    def stop_rgb(self, s) -> str:
        """The colour of a stop, changed by the colour settings, in the space of the shading."""
        c = self.fx(s.color)
        if self.space == "cmyk":
            return f"({spec(c, 'cmyk')})"
        if self.space == "gray":
            return f"({spec(c, 'gray')})"
        return self.rgb(c)

    @property
    def space(self) -> str:
        """The colour space of the shadings: that of the colours, where PGF has it."""
        return {"cmyk": "cmyk", "gray": "gray"}.get(self.o.color_model, "rgb")

    def fading(self, g: Gradient, positions, lo, hi, kind: str, arg: str, angle) -> list[str]:
        """Options of a PGF fading for the stops' opacities, when they differ (none otherwise).

        A fading is a grey picture, white where opaque and black where transparent, which PGF fits to the
        box of the path as it fits a shading: so it is made as a grey shading with the same positions, and
        turned by the same angle.
        """
        if len({round(s.opacity, 3) for s in g.stops}) < 2:
            return []

        def grey(s) -> str:
            v = fmt(max(0.0, min(1.0, s.opacity)), 4)
            return f"({v},{v},{v})"

        shade = self.declare(kind, "; ".join(self.spread(positions, g.stops, lo, hi, grey)), arg)
        key = f"fade|{shade}"
        if key not in self.shadings:
            name = f"svgfade{sum(1 for k in self.shadings if k.startswith('fade|')) + 1}"
            self.shadings[key] = name
            self.declarations.append(f"\\pgfdeclarefading{{{name}}}{{\\pgfuseshading{{{shade}}}}}")
        self.libraries.add("fadings")
        out = [f"path fading={self.shadings[key]}"]
        if angle is not None:
            out.append(f"fading angle={fmt(angle, 2)}")
        return out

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

    def text_path_cmd(self, t: TextItem) -> Cmd | None:
        """Text on a path: decorations.text, with the letters one by one (a command in braces, or it loops)."""
        from .geometry import sample

        chars = []
        for r in t.runs:
            for ch in r.text:
                e = latex_escape(ch, "escape", self.o.unicode)
                chars.append(e if e == ch and ch != "~" else "{" + e + "}")
        text = "".join(chars).strip()
        if not text:
            return None
        u = self.o.unit
        total = sum(math.dist(a, b) for sp in t.path for pts in [sample(sp, 16)] for a, b in zip(pts, pts[1:]))
        s = max(0.0, min(t.start, total))
        if t.anchor == "middle":
            left, right = max(0.0, 2 * s - total), max(0.0, total - 2 * s)
            align = f"center, left indent={self.n(left)}{u}, right indent={self.n(right)}{u}"
        elif t.anchor == "end":
            align = f"right, right indent={self.n(total - s)}{u}"
        else:
            align = f"left, left indent={self.n(s)}{u}"
        font = self.font(t.size, t.family, t.bold, t.italic) if self.o.font_size != "none" or t.family else ""
        deco = ["text along path", f"text align={{{align}}}"]
        color = self.fx(t.color) if t.color is not None else None
        if color is not None and color != BLACK:
            deco.append(f"text color={self.color(color)}")
        deco.append(f"text={{|{font}|{text}}}" if font else f"text={{{text}}}")
        self.libraries.add("decorations.text")
        body = self.path_body(t.path, None)
        return Cmd("path", opts=["decorate", f"decoration={{{', '.join(deco)}}}"], body=body)

    def text_cmd(self, t: TextItem) -> Cmd | None:
        if t.path:
            return self.text_path_cmd(t)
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
        color = self.fx(t.color) if t.color is not None else None
        if color is not None and color != BLACK:
            opts.append(self.color_opt("text", color, False))
        if t.opacity < 1:
            opts.append(f"text opacity={fmt(t.opacity, 3)}")
        extra = []
        if abs(t.rotation) > 0.005:
            extra.append(f"rotate={fmt(t.rotation, 2)}")
        if t.width:
            # Texto fluido: LaTeX corta las líneas, en el ancho de la región
            opts += [f"text width={self.n(t.width)}{self.o.unit}", f"align={t.align}"]
        font = self.font(t.size, t.family, t.bold, t.italic)
        return Cmd("node", opts=opts, extra=extra, body=f"at {self.coord(t.pos)} {{{body}}};", font=font)

    def run(self, r: TextRun, t: TextItem) -> str:
        if r.par:
            return "\\par "
        text = latex_escape(r.text, t.mode or self.o.text_mode, self.o.unicode)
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
            color = self.fx(r.color)
            name = self.color(color)
            if name.startswith("{"):
                # Sin nombre: \textcolor con el modelo de los colores
                model = self.o.color_model
                text = f"\\textcolor[{model}]{{{spec(color, model)}}}{{{text}}}"
            else:
                text = f"\\textcolor{{{name}}}{{{text}}}"
        return text

    def image_cmd(self, im: ImageItem) -> Cmd | None:
        self.has_nodes = True
        if self.fx.active:
            self.warn("the colour settings do not change raster images")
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
        # Las órdenes agrupadas por su clave, en una sola pasada
        groups: dict[tuple, list[Cmd]] = {}
        keys = []
        for c in cmds:
            key = key_of(c)
            keys.append(key)
            if key:
                groups.setdefault(key, []).append(c)
        names: dict[tuple, str] = {}
        for c, key in zip(cmds, keys):
            if not key or len(groups[key]) < self.o.style_threshold or (len(key) < 2 and len(key[0]) < 20):
                continue
            if key not in names:
                names[key] = self.style_name(c.kind, groups[key])
                self.style_defs.append((names[key], list(key)))
            if part:
                # El estilo en el lugar de esas opciones; las demás quedan
                inside = set(key)
                rest = [o for o in c.opts if o not in inside]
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
            elif c.kind == "overlay":
                lines.append(f"{indent}\\only<{c.body}>{{")
                lines.extend(self.render_cmds(c.children, indent + "  "))
                lines.append(f"{indent}}}")
            elif c.kind == "group":
                # (varias órdenes que salen de un solo objeto: el comentario va antes de todas)
                lines.extend(self.render_cmds(c.children, indent))
            elif c.kind in ("clip", "pic", "fading"):
                lines.append(indent + c.body.replace("\n", "\n" + indent))
            elif c.kind in ("node", "image"):
                lines.append(f"{indent}\\node{opt} {c.body}".replace("\n", "\n" + indent))
            else:
                lines.append(f"{indent}\\{c.kind}{opt} {c.body};".replace("\n", "\n" + indent))
        return lines

    def overlays(self) -> int:
        """Beamer slides for the Inkscape layers (--overlays): the bottom one first; a layer whose name ends in
        <...> keeps that. How many layers got one."""
        if self.o.overlays == "none":
            return 0

        def layers(items):
            for it in items:
                if isinstance(it, Scope) and it.layer:
                    yield it
                elif isinstance(it, Scope):
                    yield from layers(it.children)

        found = list(layers(self.d.items))
        for k, s in enumerate(found, 1):
            own = re.search(r"<([^<>]+)>\s*$", s.label or "")
            s.overlay = own.group(1).strip() if own else f"{k}-" if self.o.overlays == "accumulate" else str(k)
        if not found:
            self.warn("--overlays: the drawing has no Inkscape layers")
        return len(found)

    def write(self) -> str:
        import dataclasses

        from .geometry import union_bbox

        d = self.d
        box = union_bbox([d.canvas] + [i.bbox() for i in d.items])
        size = max(box[2] - box[0], box[3] - box[1]) if box else 0.0
        precision = self.o.precision
        if precision is None:
            precision = auto_precision(size)
        # Los niveles altos de --simplify escriben menos decimales
        cap = LEVELS[self.o.simplify].decimals
        if cap is not None:
            precision = min(precision, cap)
        self.o = o = dataclasses.replace(self.o, precision=precision)
        diagonal = math.hypot(box[2] - box[0], box[3] - box[1]) if box else 0.0
        self.sp = simplify_params(o, diagonal)
        overlays = self.overlays()
        self.main = self.commands(d.items)
        for name, content in d.pics.items():
            self.pics[name] = self.commands(content)
        commands_before = sum(1 for _ in self.every() if _.kind in MERGEABLE)
        if self.sp.merge:
            self.main = self.merge(self.main)
            for name in self.pics:
                self.pics[name] = self.merge(self.pics[name])
        self.summary(commands_before)
        self.hoist()
        self.factor()
        body = []
        if o.bbox in ("canvas", "clip") and d.canvas:
            c = d.canvas
            rect = f"{self.coord((c[0], c[1]))} rectangle {self.coord((c[2], c[3]))}"
            body.append(f"  \\useasboundingbox {rect};" if o.bbox == "canvas" else f"  \\clip {rect};")
        elif overlays:
            # Que el dibujo no salte de una diapositiva a otra: la caja de todas las capas
            items_box = union_bbox(i.bbox() for i in d.items)
            if items_box:
                rect = f"{self.coord(items_box[:2])} rectangle {self.coord(items_box[2:])}"
                body.append(f"  \\useasboundingbox {rect};")
        body.extend(self.render_cmds(self.main, "  "))
        popts = []
        if o.unit != "cm":
            popts.append(f"x=1{o.unit}, y=1{o.unit}")
        popts.extend(self.picture_opts)
        if o.picture_options:
            popts.append(o.picture_options)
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
        # (los colores antes: el código de un patrón puede usarlos)
        out.extend(colors)
        out.extend(self.declarations)
        if popts:
            if sum(len(p) for p in popts) < 60 and not self.pics:
                out.append(f"\\begin{{tikzpicture}}[{', '.join(popts)}]")
            else:
                out.append("\\begin{tikzpicture}[")
                out.extend(f"    {p}," for p in popts)
                out.append("  ]")
        else:
            out.append("\\begin{tikzpicture}")
        if self.inner_declarations:
            # (sin que cuenten para la caja del dibujo)
            out.append("\\begin{pgfinterruptboundingbox}")
            out.extend(self.inner_declarations)
            out.append("\\end{pgfinterruptboundingbox}")
        out.extend(body)
        out.append("\\end{tikzpicture}")
        text = "\n".join(out) + "\n"
        if o.standalone:
            libs = f"\\usetikzlibrary{{{','.join(sorted(self.libraries))}}}\n" if self.libraries else ""
            text = (f"\\documentclass[tikz,border=1pt]{{standalone}}\n{libs}\\begin{{document}}\n{text}"
                    "\\end{document}\n")
        return text


MERGEABLE = ("draw", "fill", "filldraw")
MERGE_LIMIT = 20000  # caracteres de camino en una orden juntada


def mergeable(a: Cmd, b: Cmd) -> bool:
    """Whether two path commands may become one: the same options, nothing transparent, no arrow tips (they go
    on the ends of the whole path), no options of their own (rounded corners would reach the other's corners)."""
    if a.opts != b.opts or a.state != b.state or a.extra or b.extra or b.comment:
        return False
    for o in a.opts:
        if "opacity" in o or "-{" in o or "}-" in o or o == "even odd rule":
            return False
    return True


def disjoint(a, b) -> bool:
    """Whether two boxes do not touch (fills of one path that overlap could make holes)."""
    if a is None or b is None:
        return False
    return a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1]


def union_box(a, b):
    if a is None or b is None:
        return None
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def length_option(text: str, diagonal: float, unit: str) -> float | None:
    """A length of --simplify-tolerance or --despeckle in output units: 0.3% (of the diagonal), 0.5mm, 2pt."""
    from .options import UNIT_PER_PX
    from .units import PX_PER, parse_dimension

    text = (text or "").strip()
    if not text:
        return None
    if text.endswith("%"):
        return float(text[:-1]) / 100 * diagonal
    value, u = parse_dimension(text)
    return value * PX_PER[u] * UNIT_PER_PX[unit]


def simplify_params(o, diagonal: float) -> Params:
    """The parameters of the simplification: the level's, with the options that change them."""
    level = LEVELS[o.simplify]
    tol = length_option(o.simplify_tolerance, diagonal, o.unit)
    if tol is not None and o.simplify == "none":
        # (una tolerancia sin nivel: las herramientas del nivel medio)
        level = LEVELS["medium"]
    if tol is None:
        tol = level.tolerance * diagonal
    speck = length_option(o.despeckle, diagonal, o.unit)
    if speck is None:
        speck = level.speck * diagonal
    return Params(tol=tol, fit=level.fit and o.fit_curves, snap=level.snap, merge=level.merge and o.merge_paths,
                  speck=speck, corner=o.corner_angle)


def auto_precision(size: float) -> int:
    """Decimals for a drawing of SIZE (in the output unit): its coordinates within 1/2000 of it."""
    if size <= 0:
        return 3
    return max(1, min(6, math.ceil(-math.log10(size * 5e-4))))


def crosses_itself(sp: SubPath, limit: int = 600) -> bool:
    """Whether a subpath crosses itself (on its sampled outline; a very long one is assumed to)."""
    from .geometry import sample

    pts = sample(sp, 6)
    if sp.closed:
        pts = pts + [pts[0]]
    n = len(pts) - 1
    if n > limit:
        return True

    def orient(a, b, c):
        v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return 0 if abs(v) < 1e-12 else (1 if v > 0 else -1)

    for i in range(n):
        a, b = pts[i], pts[i + 1]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1 and sp.closed:
                continue  # (el último lado toca al primero en el comienzo)
            c, d = pts[j], pts[j + 1]
            if orient(a, b, c) * orient(a, b, d) < 0 and orient(c, d, a) * orient(c, d, b) < 0:
                return True
    return False


def signed_area(sp: SubPath) -> float:
    """Twice the signed area of a subpath (positive: counter-clockwise, with y going up)."""
    from .geometry import sample

    pts = sample(sp, 4)
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))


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

