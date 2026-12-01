"""El texto de SVG: <text> y <tspan> pasan a nodos de TikZ (o a contornos, con --text path).

Cada trozo de texto con posición propia (el <text> mismo, o un <tspan> con x o y, como las líneas de Inkscape) es
un nodo. Dentro de un nodo, los cambios de estilo de un <tspan> (negrita, cursiva, tamaño, color, índices) se
escriben con las órdenes de LaTeX correspondientes.
"""

from __future__ import annotations

import math
import re

from .colors import Color, parse_color
from .model import Style, TextItem, TextRun
from .units import numbers

_SPECIAL = {
    "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "%": r"\%", "#": r"\#",
    "_": r"\_", "^": r"\textasciicircum{}", "~": r"\textasciitilde{}",
}
# Familias reconocidas por su nombre
_MONO = ("mono", "courier", "consolas", "menlo", "code", "typewriter", "inconsolata")
_SANS = ("sans", "arial", "helvetica", "verdana", "tahoma", "calibri", "segoe", "roboto", "open sans", "lato",
         "futura", "gill", "myriad", "frutiger", "trebuchet", "ubuntu", "cantarell", "inter", "fira sans",
         "source sans", "noto sans", "dejavu sans", "liberation sans", "nimbus sans", "avenir", "franklin")
_SERIF = ("serif", "times", "georgia", "garamond", "palatino", "cambria", "book", "roman", "baskerville",
          "caslon", "bodoni", "minion", "charter", "century", "didot", "noto serif", "dejavu serif",
          "liberation serif", "nimbus roman", "tex gyre", "computer modern", "latin modern", "cmr", "lmroman")


# Letras griegas y símbolos que las letras de LaTeX no suelen tener (y que pdfLaTeX no acepta sin más): como
# órdenes de LaTeX, que valen con cualquier motor y cualquier letra
_GREEK = ("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi o pi rho sigma tau upsilon "
          "phi chi psi omega").split()
_UNICODE = {chr(0x3B1 + i): name for i, name in enumerate(_GREEK[:17])}
_UNICODE.update({chr(0x3C3 + i): name for i, name in enumerate(_GREEK[17:])})
_UNICODE["ς"] = "varsigma"
_UNICODE["ο"] = None  # (ómicron: es una o)
_UNICODE.update({"Γ": "Gamma", "Δ": "Delta", "Θ": "Theta", "Λ": "Lambda", "Ξ": "Xi", "Π": "Pi", "Σ": "Sigma",
                 "Υ": "Upsilon", "Φ": "Phi", "Ψ": "Psi", "Ω": "Omega", "×": "times", "±": "pm", "≤": "leq",
                 "≥": "geq", "≠": "neq", "≈": "approx", "∞": "infty", "−": "-", "→": "rightarrow",
                 "←": "leftarrow", "↔": "leftrightarrow", "⇒": "Rightarrow", "·": "cdot", "√": "surd",
                 "∑": "sum", "∫": "int", "∂": "partial", "∇": "nabla", "∈": "in", "∅": "emptyset", "µ": "mu"})
_TEXT_SYMBOLS = {"°": r"\textdegree{}", "ο": "o"}


def latex_escape(text: str, mode: str = "math", unicode: str = "latex") -> str:
    """TEXT made safe for LaTeX. In "math" mode, $...$ pass as they are; in "raw" mode nothing is changed.
    With UNICODE "latex", Greek letters and some symbols become LaTeX commands; with "keep", they stay."""
    if mode == "raw":
        return text
    if mode == "math":
        parts = re.split(r"(?<!\\)(\$[^$]+\$)", text)
        if len(parts) > 1:
            return "".join(p if i % 2 else _escape(p, unicode) for i, p in enumerate(parts))
    return _escape(text, unicode)


def _symbol(ch: str) -> str:
    if ch in _TEXT_SYMBOLS:
        return _TEXT_SYMBOLS[ch]
    name = _UNICODE[ch]
    return "\\ensuremath{-}" if name == "-" else f"\\ensuremath{{\\{name}}}"


def _escape(text: str, unicode: str = "latex") -> str:
    if unicode == "latex":
        out = "".join(_SPECIAL.get(ch) or (_symbol(ch) if ch in _UNICODE or ch in _TEXT_SYMBOLS else ch)
                      for ch in text)
    else:
        out = "".join(_SPECIAL.get(ch, ch) for ch in text)
    # Espacios seguidos o del principio: que LaTeX no los junte
    return re.sub(r"  +", lambda m: " " + "~" * (len(m.group()) - 1), out)


def family_of(value: str | None) -> str:
    """serif, sans, mono or "" (the document's font) for a font-family list."""
    if not value:
        return ""
    for name in value.split(","):
        n = name.strip().strip("'\"").lower()
        if any(k in n for k in _MONO):
            return "mono"
        # (sans antes que serif: "sans-serif" contiene "serif")
        if any(k in n for k in _SANS):
            return "sans"
        if any(k in n for k in _SERIF):
            return "serif"
    return ""


def is_bold(style: dict) -> bool:
    w = style.get("font-weight", "normal").strip().lower()
    return w in ("bold", "bolder") or (w.isdigit() and int(w) >= 600)


def is_italic(style: dict) -> bool:
    return style.get("font-style", "normal").strip().lower() in ("italic", "oblique")


PAR = "\u2029"  # separa los párrafos del texto fluido


class TextBuilder:
    """Turns one <text> element into items."""

    def __init__(self, reader, el, m, style: dict, chain: list):
        self.r = reader
        self.el = el
        self.m = m
        self.style = style
        self.chain = chain
        self.chunks: list[dict] = []
        self.x = 0.0
        self.y = 0.0

    def items(self):
        el = self.el
        xs, ys = numbers(self.el.get("x")), numbers(self.el.get("y"))
        dx, dy = numbers(el.get("dx")), numbers(el.get("dy"))
        self.x = (xs[0] if xs else 0.0) + (dx[0] if dx else 0.0)
        self.y = (ys[0] if ys else 0.0) + (dy[0] if dy else 0.0)
        if len(xs) > 1 or len(ys) > 1:
            self.r.warn("text with a position for each letter is placed by its first letter only")
        self.new_chunk(self.style)
        self.walk(el, self.style, self.chain + [self.r.chain_entry(el)])
        out = []
        for chunk in self.chunks:
            out.extend(self.chunk_items(chunk))
        return out

    def flow(self, region, paras) -> list:
        """Flowed text: one chunk, at the top left corner of REGION (user space), as wide as it, with PARAS."""
        x0, y0, x1, y1 = region
        self.chunks = [{"pos": (x0, y0), "style": self.style, "runs": [], "flow": (x1 - x0)}]
        chain = self.chain + [self.r.chain_entry(self.el)]
        first = True
        for para in paras:
            cs = self.r.compute_style(para, self.style, chain)
            if not "".join(para.itertext()).strip():
                continue
            if not first:
                self.chunks[-1]["runs"].append((PAR, cs))
            first = False
            self.walk(para, cs, chain + [self.r.chain_entry(para)])
        return self.chunk_items(self.chunks[0])

    def new_chunk(self, style: dict):
        self.chunks.append({"pos": (self.x, self.y), "style": style, "runs": []})

    def walk(self, el, style: dict, chain: list):
        if el.text:
            self.chunks[-1]["runs"].append((el.text, style))
        for child in el:
            if not isinstance(child.tag, str):
                if child.tail:
                    self.chunks[-1]["runs"].append((child.tail, style))
                continue
            tag = child.tag.rsplit("}", 1)[-1]
            if tag in ("tspan", "a", "textPath", "flowSpan"):
                cs = self.r.compute_style(child, style, chain)
                if cs.get("display") == "none":
                    pass
                else:
                    if tag == "textPath":
                        path = self.text_path(child)
                        if path is not None:
                            # Un trozo aparte, sobre el trazado; lo que sigue, otro
                            self.chunks.append({"pos": path[0].start, "style": cs, "runs": [], "path": path,
                                                "offset": child.get("startOffset", "0")})
                            self.walk(child, cs, chain + [self.r.chain_entry(child)])
                            self.new_chunk(style)
                            if child.tail:
                                self.chunks[-1]["runs"].append((child.tail, style))
                            continue
                        self.r.warn("text on a path whose path is missing is set on a straight line")
                    xs, ys = numbers(child.get("x")), numbers(child.get("y"))
                    dx, dy = numbers(child.get("dx")), numbers(child.get("dy"))
                    if xs or ys:
                        # Posición propia: un nodo aparte (las líneas de Inkscape)
                        self.x = (xs[0] if xs else self.x) + (dx[0] if dx else 0.0)
                        self.y = (ys[0] if ys else self.y) + (dy[0] if dy else 0.0)
                        self.new_chunk(cs)
                    elif dy and abs(dy[0]) > 1e-9 and not cs.get("baseline-shift"):
                        self.r.warn("a vertical shift (dy) inside a line of text is left out")
                    self.walk(child, cs, chain + [self.r.chain_entry(child)])
            if child.tail:
                self.chunks[-1]["runs"].append((child.tail, style))

    def text_path(self, el):
        """The path a textPath follows, in the text's user space, or None."""
        from . import pathdata
        from .document import href, local, url_id
        from .geometry import transform_subpaths

        target = self.r.ids.get(url_id(href(el)) or "")
        if target is None:
            return None
        tag = local(target.tag)
        subs = self.r.shape_subpaths(target, tag)
        if not subs:
            return None
        return transform_subpaths(subs, pathdata.parse_transform(target.get("transform")))

    # ------------------------------------------------------------- un trozo

    def chunk_items(self, chunk) -> list:
        base = chunk["style"]
        preserve = base.get("xml:space") == "preserve" or base.get("white-space", "").startswith("pre")
        runs = self.clean(chunk["runs"], preserve)
        if not "".join(t for t, _ in runs).strip():
            return []
        if base.get("visibility") in ("hidden", "collapse"):
            return []
        r = self.r
        m = self.m
        o = r.o
        size_factor = m.scale * r.pt_per_unit / (1 if o.scale_text else r.user_scale)
        color, opacity = self.color(base)
        if color is None:
            return []
        if o.text == "path" and (chunk.get("path") or chunk.get("flow")):
            r.warn("text on a path, or flowed, is set as text, not as outlines")
        elif o.text == "path":
            from . import fonts

            item = fonts.outline_chunk(self, chunk["pos"], runs, base)
            if item is not None:
                return [item]
        if not m.is_similarity(1e-4):
            r.warn("text under a skew or non-uniform scale is set without it")
        if m.det > 0:
            r.warn("mirrored text is set unmirrored")
        pos = m.apply(chunk["pos"])
        v = m.apply_vector((1, 0))
        anchor = base.get("text-anchor", "start")
        if m.det > 0 and v[0] < 0:
            # Texto reflejado: se escribe sin reflejar, leyendo de izquierda a derecha; su línea va entonces al
            # revés, y el principio y el fin del ancla se truecan
            v = (-v[0], -v[1])
            anchor = {"start": "end", "end": "start"}.get(anchor, anchor)
        rotation = math.degrees(math.atan2(v[1], v[0]))
        size = base["_font_px"] * size_factor
        item = TextItem(pos=pos, anchor=anchor, rotation=rotation, size=size,
                        family=family_of(base.get("font-family")) if o.fonts == "map" else "",
                        bold=is_bold(base), italic=is_italic(base), color=color,
                        opacity=opacity * float_or(base.get("fill-opacity"), 1.0))
        item.mode = self.mode()
        if chunk.get("flow"):
            # Texto fluido: un nodo del ancho de la región, colgado de su esquina de arriba a la izquierda
            item.width = chunk["flow"] * m.scale
            item.baseline, item.anchor = "top", "start"
            item.rotation = rotation if abs(rotation) > 0.005 else 0.0
            align = base.get("text-align", "") or {"middle": "center", "end": "end"}.get(anchor, "start")
            item.align = {"center": "center", "end": "right", "right": "right",
                          "justify": "justify"}.get(align, "left")
        if chunk.get("path"):
            from .geometry import sample, transform_subpaths

            item.path = transform_subpaths(chunk["path"], m)
            item.pos = item.path[0].start
            total = sum(math.dist(a, b) for sp in item.path for pts in [sample(sp, 16)]
                        for a, b in zip(pts, pts[1:]))
            off = str(chunk.get("offset") or "0").strip()
            if off.endswith("%"):
                item.start = float_or(off[:-1], 0.0) / 100 * total
            else:
                from .units import length

                item.start = (length(off, 0.0) or 0.0) * m.scale
        baseline = base.get("dominant-baseline") or base.get("alignment-baseline") or ""
        if baseline in ("middle", "central"):
            item.baseline = "mid"
        elif baseline in ("hanging", "text-before-edge", "text-top"):
            item.baseline = "top"
        for text, st in runs:
            if PAR in text:
                # (los saltos de párrafo, aparte)
                for k, piece in enumerate(text.split(PAR)):
                    if k:
                        item.runs.append(TextRun("", par=True))
                    if piece:
                        item.runs.append(TextRun(piece))
                continue
            run = TextRun(text)
            if is_bold(st) != item.bold:
                run.bold = is_bold(st)
            if is_italic(st) != item.italic:
                run.italic = is_italic(st)
            s = st["_font_px"] * size_factor
            shift = st.get("baseline-shift", "")
            if shift in ("super", "sub"):
                run.shift = shift
            elif abs(s - size) > 0.01:
                run.size = s
            c, _ = self.color(st)
            if c is not None and c != color:
                run.color = c
            if item.runs and _same(item.runs[-1], run):
                item.runs[-1].text += run.text
            else:
                item.runs.append(run)
        return [item]

    def mode(self) -> str:
        """The text mode an attribute gives this element or an ancestor (--texmode-attribute), or ""."""
        name = self.r.o.text_mode_attribute
        el = self.el
        while name and el is not None:
            value = (el.get(name) or "").strip().lower()
            if value in ("math", "escape", "raw"):
                return value
            el = self.r.parent.get(el)
        return ""

    def clean(self, runs, preserve: bool):
        """The white space of the runs as SVG treats it (collapsed, unless xml:space="preserve")."""
        out = []
        last_space = True
        for text, st in runs:
            t = text.replace("\r", "").replace("\t", " ")
            if preserve:
                t = t.replace("\n", " ")
            else:
                t = t.replace("\n", "")
                t = re.sub(r" +", " ", t)
                if last_space and t.startswith(" "):
                    t = t[1:]
            if t:
                last_space = t.endswith(" ")
                out.append((t, st))
        # Sin el espacio del final
        if out and not preserve:
            t, st = out[-1]
            out[-1] = (t.rstrip(" "), st)
            if not out[-1][0]:
                out.pop()
        return out

    def color(self, style: dict) -> tuple[Color | None, float]:
        """The colour of text: its fill or, if it has none, its stroke."""
        for prop in ("fill", "stroke"):
            value = style.get(prop, "black" if prop == "fill" else "none").strip()
            if value == "none":
                continue
            if value.startswith("url("):
                paint, _ = self.r.paint(value, style, self.m, [], "stroke")
                if isinstance(paint, Color):
                    return paint, 1.0
                continue
            if value == "currentColor":
                value = style.get("color", "black")
            c = parse_color(value)
            if c:
                return c
        return None, 1.0

    def outline_style(self, base: dict) -> Style:
        color, alpha = self.color(base)
        st = Style(fill=color, fill_opacity=alpha * float_or(base.get("fill-opacity"), 1.0))
        return st


def _same(a: TextRun, b: TextRun) -> bool:
    return (not a.par and not b.par
            and (a.bold, a.italic, a.size, a.color, a.shift) == (b.bold, b.italic, b.size, b.color, b.shift))


def float_or(text, default: float) -> float:
    try:
        t = str(text).strip()
        return float(t[:-1]) / 100 if t.endswith("%") else float(t)
    except (TypeError, ValueError):
        return default

