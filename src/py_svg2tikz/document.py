"""Lectura del documento SVG: recorre el árbol, resuelve estilos y transformaciones, y llena el modelo intermedio.

Cada elemento se lleva entero al espacio de salida (la matriz acumulada incluye el viewBox, el cambio de unidades
y la inversión del eje y), así que lo que sale de aquí ya está en las coordenadas de TikZ. Los grupos solo se
conservan como scope cuando hace falta (opacidad de grupo, recorte); las transformaciones se aplican a las
coordenadas.
"""

from __future__ import annotations

import base64
import math
import os
import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

from . import pathdata
from .colors import BLACK, parse_color
from .css import StyleSheet, parse_declarations
from .geometry import (IDENTITY, Arc, Cubic, Line, Matrix, SubPath, bbox, rotate, sample, scale, subpaths_bbox,
                       transform_subpaths, translate, union_bbox)
from .model import (Drawing, Gradient, ImageItem, Item, Marker, Mask, PathItem, PicUse, Scope, Stop, Style,
                    TextItem)
from .options import UNIT_PER_PX, Options
from .units import PT_PER, length, numbers

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
INKSCAPE_NS = "http://www.inkscape.org/namespaces/inkscape"

# Propiedades que se heredan (las demás valen solo para el elemento)
INHERITED = {
    "fill", "fill-opacity", "fill-rule", "stroke", "stroke-width", "stroke-opacity", "stroke-dasharray",
    "stroke-dashoffset", "stroke-linecap", "stroke-linejoin", "stroke-miterlimit", "font-family", "font-size",
    "font-weight", "font-style", "text-anchor", "dominant-baseline", "visibility", "color", "marker-start",
    "marker-mid", "marker-end", "clip-rule", "letter-spacing", "xml:space", "white-space", "text-decoration",
    "text-align",
}
PROPERTIES = INHERITED | {
    "opacity", "clip-path", "mask", "filter", "display", "stop-color", "stop-opacity", "baseline-shift",
    "alignment-baseline", "marker", "font",
}
# Elementos que no se dibujan por sí mismos
NOT_DRAWN = {
    "defs", "symbol", "marker", "clipPath", "mask", "pattern", "linearGradient", "radialGradient", "style",
    "title", "desc", "metadata", "script", "filter", "font", "font-face", "cursor", "view", "foreignObject",
    "animate", "animateTransform", "animateMotion", "set", "stop",
}
SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}
# Ids que pone Inkscape por su cuenta: no valen como comentario
AUTO_ID = re.compile(r"^(path|rect|g|text|tspan|circle|ellipse|layer|use|image|polygon|polyline|line|svg|"
                     r"defs|stop|linearGradient|radialGradient|marker|clipPath|mask|pattern|symbol|flowRoot|"
                     r"namedview|metadata|a|switch)[-_]?\d+(-\d+)?$")


def local(tag) -> str:
    """The tag without its namespace ("" for comments and processing instructions)."""
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]


def is_svg(el) -> bool:
    tag = el.tag if isinstance(el.tag, str) else ""
    return tag.startswith(f"{{{SVG_NS}}}") or not tag.startswith("{")


def href(el) -> str | None:
    return el.get(f"{{{XLINK_NS}}}href") or el.get("href")


def url_id(value: str | None) -> str | None:
    """The id in url(#id), or in a plain #id."""
    if not value:
        return None
    m = re.match(r"\s*url\(\s*['\"]?#([^'\")]+)['\"]?\s*\)", value)
    if m:
        return m.group(1)
    m = re.match(r"\s*#(\S+)", value)
    return m.group(1) if m else None


class SVGError(ValueError):
    pass


class Reader:
    """Reads one SVG document into a Drawing."""

    def __init__(self, root: ET.Element, options: Options, source: str | None = None,
                 image_writer=None):
        if local(root.tag) != "svg":
            raise SVGError("the root element is not <svg>")
        self.root = root
        self.o = options
        self.source = source
        self.image_writer = image_writer
        self.drawing = Drawing()
        self.ids: dict[str, ET.Element] = {}
        self.parent: dict[ET.Element, ET.Element] = {}
        self.sheet = StyleSheet()
        self.use_count: dict[str, int] = {}
        self.pic_keys: dict[tuple, tuple] = {}
        self.marker_cache: dict[tuple, Marker | None] = {}
        self.context: Style | None = None  # el estilo del trazado cuyos marcadores se dibujan
        self.depth = 0
        self._viewport = None
        for el in root.iter():
            for child in el:
                self.parent[child] = el
            ident = el.get("id")
            if ident and ident not in self.ids:
                self.ids[ident] = el
            tag = local(el.tag)
            if tag == "style" and is_svg(el):
                self.sheet.add("".join(el.itertext()))
            elif tag == "use":
                target = url_id(href(el))
                if target:
                    self.use_count[target] = self.use_count.get(target, 0) + 1
        for sel in self.sheet.ignored:
            self.warn(f"CSS selector not supported, ignored: {sel}")

    def warn(self, message: str):
        if message not in self.drawing.warnings:
            self.drawing.warnings.append(message)

    # ----------------------------------------------------------------- el lienzo

    def viewport(self) -> tuple[Matrix, float, float]:
        """The matrix from the root's user space to px, and the canvas size in px (read once)."""
        if self._viewport is None:
            self._viewport = self._read_viewport()
        return self._viewport

    def _read_viewport(self) -> tuple[Matrix, float, float]:
        root = self.root
        vb = numbers(root.get("viewBox"))
        has_vb = len(vb) == 4 and vb[2] > 0 and vb[3] > 0
        w = length(root.get("width"), percent_of=None)
        h = length(root.get("height"), percent_of=None)
        if w is None or w <= 0:
            w = vb[2] if has_vb else 300.0
            if h and h > 0 and has_vb:
                w = h * vb[2] / vb[3]
        if h is None or h <= 0:
            h = w * vb[3] / vb[2] if has_vb else 150.0
        if not has_vb:
            return IDENTITY, w, h
        return viewbox_matrix(vb, w, h, root.get("preserveAspectRatio")), w, h

    def read(self) -> Drawing:
        o = self.o
        vm, w_px, h_px = self.viewport()
        # Las transformaciones pedidas (espejo, giro...), en píxeles, alrededor del centro del lienzo
        geo = user_geometry(o, w_px, h_px)
        corners_px = [geo.apply(p) for p in ((0, 0), (w_px, 0), (0, h_px), (w_px, h_px))]
        x0, y0, x1, y1 = bbox(corners_px)
        k = UNIT_PER_PX[o.unit]
        user_scale = o.scale
        # Con --width o --height, la escala que da ese tamaño (el del lienzo ya transformado)
        fits = []
        if o.width:
            fits.append(o.width / ((x1 - x0) * k))
        if o.height:
            fits.append(o.height / ((y1 - y0) * k))
        if fits:
            user_scale = min(fits)
        self.user_scale = user_scale
        k *= user_scale
        W, H = (x1 - x0) * k, (y1 - y0) * k
        if o.origin == "svg":
            out = Matrix(k, 0, 0, -k, 0, 0)
        elif o.origin == "center":
            out = Matrix(k, 0, 0, -k, -(x0 + x1) / 2 * k, (y0 + y1) / 2 * k)
        else:
            out = Matrix(k, 0, 0, -k, -x0 * k, y1 * k)
        root_ctm = out @ geo @ vm
        self.pt_per_unit = PT_PER[o.unit]
        canvas_corners = [out.apply(p) for p in corners_px]
        self.drawing.canvas = bbox(canvas_corners)
        self.drawing.width, self.drawing.height = W, H
        title = self.root.find(f"{{{SVG_NS}}}title")
        if title is not None and title.text:
            self.drawing.title = " ".join(title.text.split())
        style = self.compute_style(self.root, {}, [])
        if o.only_id:
            target = self.ids.get(o.only_id)
            if target is None:
                raise SVGError(f"there is no element with id {o.only_id!r}")
            items = self.render_target(target, root_ctm, style)
        else:
            chain = [self.chain_entry(self.root)]
            items = []
            for child in self.root:
                items.extend(self.render(child, root_ctm, style, chain))
        if o.distorted:
            from .distort import Distortion

            d = Distortion(self.drawing.canvas, o.perspective, (o.wave, o.wave_length), o.bulge)
            items = d.items(items, self.warn)
            # (el lienzo: la caja de sus esquinas deformadas, y de sus bordes, que la onda curva)
            c = self.drawing.canvas
            edge = [(c[0] + (c[2] - c[0]) * t / 20, y) for t in range(21) for y in (c[1], c[3])]
            edge += [(x, c[1] + (c[3] - c[1]) * t / 20) for t in range(21) for x in (c[0], c[2])]
            self.drawing.canvas = bbox([d(p) for p in edge])
        self.drawing.items = items
        if o.origin == "drawing" or (o.only_id and o.origin == "canvas"):
            box = union_bbox(i.bbox() for i in items)
            if box:
                dx, dy = -box[0], -box[1]
                for i in items:
                    i.translated(dx, dy)
                c = self.drawing.canvas
                self.drawing.canvas = (c[0] + dx, c[1] + dy, c[2] + dx, c[3] + dy)
        return self.drawing

    def render_target(self, target, root_ctm, root_style) -> list[Item]:
        """Only TARGET (--id), with the transforms and styles of its ancestors."""
        path = []
        el = target
        while el is not None and el is not self.root:
            path.append(el)
            el = self.parent.get(el)
        path.reverse()
        ctm, style, chain = root_ctm, root_style, [self.chain_entry(self.root)]
        for anc in path[:-1]:
            style = self.compute_style(anc, style, chain)
            chain = chain + [self.chain_entry(anc)]
            ctm = ctm @ self.element_transform(anc)
        return self.render(target, ctm, style, chain, force=True)

    # ----------------------------------------------------------------- estilos

    def chain_entry(self, el) -> tuple[str, str | None, set[str]]:
        return local(el.tag), el.get("id"), set((el.get("class") or "").split())

    def compute_style(self, el, parent: dict, chain: list) -> dict:
        """The computed properties of EL: inherited ones, presentation attributes, CSS rules, style attribute."""
        style = {k: v for k, v in parent.items() if k in INHERITED}
        style["_font_px"] = parent.get("_font_px", 16.0)
        declared: dict[str, str] = {}
        for name, value in el.attrib.items():
            if name in PROPERTIES:
                declared[name] = value
        if el.get("{http://www.w3.org/XML/1998/namespace}space"):
            declared["xml:space"] = el.get("{http://www.w3.org/XML/1998/namespace}space")
        important: dict[str, str] = {}
        entry = chain + [self.chain_entry(el)]
        for rule in self.sheet.matching(entry):
            for prop, (value, imp) in rule.declarations.items():
                (important if imp else declared)[prop] = value
        for prop, (value, imp) in parse_declarations(el.get("style")).items():
            if imp or prop not in important:
                (important if imp else declared)[prop] = value
        declared.update(important)
        # Atajos: marker y font
        if "marker" in declared:
            for side in ("marker-start", "marker-mid", "marker-end"):
                declared.setdefault(side, declared["marker"])
        if "font" in declared:
            self.font_shorthand(declared.pop("font"), declared)
        for prop, value in declared.items():
            if value.strip() == "inherit":
                if prop in parent:
                    style[prop] = parent[prop]
                continue
            style[prop] = value.strip()
        # Tamaño de letra: relativo al del padre
        if "font-size" in declared:
            style["_font_px"] = self.font_px(declared["font-size"], parent.get("_font_px", 16.0))
        return style

    def font_px(self, value: str, parent_px: float) -> float:
        names = {"xx-small": 9, "x-small": 10, "small": 13, "medium": 16, "large": 18, "x-large": 24,
                 "xx-large": 32}
        v = value.strip().lower()
        if v in names:
            return float(names[v])
        if v == "larger":
            return parent_px * 1.2
        if v == "smaller":
            return parent_px / 1.2
        px = length(v, percent_of=parent_px, font_size=parent_px)
        return px if px and px > 0 else parent_px

    @staticmethod
    def font_shorthand(value: str, declared: dict):
        """The size, family, weight and style in a font shorthand ("bold 12px Arial, sans-serif")."""
        m = re.search(r"(\d*\.?\d+(?:px|pt|em|%|mm|cm|in)?)(?:/\S+)?\s+(.+)$", value)
        if m:
            declared.setdefault("font-size", m.group(1))
            declared.setdefault("font-family", m.group(2))
        if re.search(r"\bbold\b|\b[6-9]00\b", value):
            declared.setdefault("font-weight", "bold")
        if re.search(r"\b(italic|oblique)\b", value):
            declared.setdefault("font-style", "italic")

    def element_transform(self, el) -> Matrix:
        m = pathdata.parse_transform(el.get("transform"))
        tag = local(el.tag)
        if tag == "svg" and el is not self.root:
            # Un <svg> anidado: su posición y su viewBox
            x = length(el.get("x"), 0.0) or 0.0
            y = length(el.get("y"), 0.0) or 0.0
            w = length(el.get("width"), None)
            h = length(el.get("height"), None)
            vb = numbers(el.get("viewBox"))
            m = m @ translate(x, y)
            if len(vb) == 4 and vb[2] > 0 and vb[3] > 0 and w and h:
                m = m @ viewbox_matrix(vb, w, h, el.get("preserveAspectRatio"))
        return m

    # ----------------------------------------------------------------- el recorrido

    def render(self, el, ctm: Matrix, parent_style: dict, chain: list, force: bool = False,
               use_ctx: dict | None = None) -> list[Item]:
        """The items that EL draws."""
        if not isinstance(el.tag, str) or not is_svg(el):
            return []
        tag = local(el.tag)
        if tag in NOT_DRAWN and not force:
            if tag == "foreignObject":
                self.warn("<foreignObject> (HTML inside SVG) is not supported: left out")
            return []
        self.depth += 1
        try:
            if self.depth > 64:
                self.warn("references nested too deep (a <use> that refers to itself?): cut")
                return []
            style = self.compute_style(el, parent_style, chain)
            if style.get("display", "").strip() == "none":
                return []
            if el.get(f"{{{INKSCAPE_NS}}}groupmode") == "layer" and "display:none" in (el.get("style") or "")\
                    .replace(" ", ""):
                return []
            here = chain + [self.chain_entry(el)]
            m = ctm @ self.element_transform(el)
            if abs(m.det) < 1e-18:
                return []
            if tag in ("g", "a", "svg", "switch"):
                children = []
                kids = [c for c in el if isinstance(c.tag, str)]
                if tag == "switch":
                    # Solo el primer hijo que se pueda dibujar
                    kids = [c for c in kids if is_svg(c) and local(c.tag) not in NOT_DRAWN][:1]
                for child in kids:
                    children.extend(self.render(child, m, style, here))
                items = children
            elif tag in SHAPES:
                items = self.render_shape(el, tag, m, style)
            elif tag == "text":
                items = self.render_text(el, m, style, here)
            elif tag == "image":
                items = self.render_image(el, m, style)
            elif tag == "use":
                items = self.render_use(el, m, style, here)
            elif tag == "symbol" and force:
                items = []
                for child in el:
                    items.extend(self.render(child, m, style, here))
            elif tag == "flowRoot":
                items = self.render_flow(el, m, style, here)
            else:
                if tag and not force:
                    self.warn(f"element <{tag}> not supported, left out")
                items = []
            return self.wrap(el, tag, items, m, style)
        finally:
            self.depth -= 1

    def wrap(self, el, tag, items: list[Item], m: Matrix, style: dict) -> list[Item]:
        """Group opacity, clipping, comments and layer names around the items of EL."""
        if not items:
            return items
        if el.get("id") and el is not self.root:
            for it in items:
                if not it.source:
                    it.source = el.get("id")
        mask = None
        if style.get("mask", "none") != "none" and self.o.masks == "fade":
            mask = self.mask(url_id(style.get("mask")), m, items)
        if style.get("filter", "none") != "none" and self.o.filters == "approximate":
            from . import filters

            fel = self.ids.get(url_id(style.get("filter")) or "")
            effect = filters.parse(fel) if fel is not None and local(fel.tag) == "filter" else None
            if effect is None:
                self.warn("filters other than shadows and blurs are left out")
            else:
                items = filters.apply(effect, items, m, self.pt_per_unit)
        opacity = number(style.get("opacity"), 1.0)
        clip_id = url_id(style.get("clip-path"))
        ident = el.get("id") or ""
        label = el.get(f"{{{INKSCAPE_NS}}}label") or ""
        comment = ""
        if self.o.comments:
            if label:
                comment = label
            elif ident and not AUTO_ID.match(ident):
                comment = ident
        clip = None
        clip_eo = False
        if clip_id:
            clip_el = self.ids.get(clip_id)
            if clip_el is None or local(clip_el.tag) != "clipPath":
                self.warn(f"clip-path #{clip_id} not found, not clipped")
            else:
                clip, clip_eo = self.clip_paths(clip_el, m, items)
        classes = tuple((el.get("class") or "").split())
        # Una sola figura con opacidad: va en su estilo, sin scope
        if opacity < 1 and clip is None and mask is None and len(items) == 1 and isinstance(items[0], PathItem):
            items[0].style.opacity *= opacity
            opacity = 1.0
        if (opacity < 1 and clip is None and mask is None and len(items) == 1
                and isinstance(items[0], (TextItem, ImageItem))):
            items[0].opacity *= opacity
            opacity = 1.0
        group = tag in ("g", "a", "svg", "switch", "use")
        layer = tag == "g" and el.get(f"{{{INKSCAPE_NS}}}groupmode") == "layer"
        if opacity < 1 or clip is not None or mask is not None or (group and comment and len(items) > 1) or (
                layer and self.o.overlays != "none"):
            scope = Scope(comment=comment, classes=classes, children=items, clip=clip, clip_even_odd=clip_eo,
                          opacity=opacity, mask=mask)
            if layer:
                scope.label = label
                scope.layer = True
            return [scope]
        if comment and items:
            if not items[0].comment:
                items[0].comment = comment
        if classes:
            for it in items:
                if not it.classes:
                    it.classes = classes
        return items

    def mask(self, mask_id: str | None, m: Matrix, items) -> Mask | None:
        """The Mask of an element: its content drawn by this same reader, and its region, in output space."""
        el = self.ids.get(mask_id or "")
        if el is None or local(el.tag) != "mask":
            self.warn(f"mask #{mask_id} not found, drawn without it")
            return None
        box = union_bbox(i.bbox() for i in items)
        if not box:
            return None
        # La caja del objeto, en el espacio del usuario
        inv = m.inverse()
        ub = bbox([inv.apply(p) for p in ((box[0], box[1]), (box[2], box[3]), (box[0], box[3]),
                                            (box[2], box[1]))])
        bw, bh = ub[2] - ub[0], ub[3] - ub[1]

        def part(name, default, extent, origin):
            v = el.get(name, default)
            if el.get("maskUnits", "objectBoundingBox") == "objectBoundingBox":
                v = str(v).strip()
                f = float(v[:-1]) / 100 if v.endswith("%") else number(v, 0.0)
                return origin + f * extent
            return length(v, 0.0) or 0.0

        x, y = part("x", "-10%", bw, ub[0]), part("y", "-10%", bh, ub[1])
        w, h = part("width", "120%", bw, 0.0), part("height", "120%", bh, 0.0)
        if w <= 0 or h <= 0:
            return None
        region = bbox([m.apply(p) for p in ((x, y), (x + w, y), (x, y + h), (x + w, y + h))])
        cm = m
        if el.get("maskContentUnits", "userSpaceOnUse") == "objectBoundingBox":
            cm = m @ translate(ub[0], ub[1]) @ scale(bw, bh)
        style = self.compute_style(el, {}, [])
        content = []
        for child in el:
            content.extend(self.render(child, cm, style, []))
        if m.a * m.d - m.b * m.c and abs(m.b) + abs(m.c) > 1e-9 * (abs(m.a) + abs(m.d)):
            self.warn("a turned or skewed mask is fitted to its box")
        return Mask(content, region)

    def clip_paths(self, clip_el, m: Matrix, items) -> tuple[list[SubPath] | None, bool]:
        """The geometry of a clipPath, in output space."""
        units = clip_el.get("clipPathUnits", "userSpaceOnUse")
        base = m @ pathdata.parse_transform(clip_el.get("transform"))
        if units == "objectBoundingBox":
            box = union_bbox(i.bbox() for i in items)
            if not box:
                return None, False
            # La caja está en el espacio de salida: se vuelve al del usuario
            inv = m.inverse()
            corners = [inv.apply(p) for p in ((box[0], box[1]), (box[2], box[3]), (box[0], box[3]),
                                               (box[2], box[1]))]
            ub = bbox(corners)
            base = m @ translate(ub[0], ub[1]) @ scale(ub[2] - ub[0], ub[3] - ub[1]) @ \
                pathdata.parse_transform(clip_el.get("transform"))
        subpaths: list[SubPath] = []
        even_odd = False
        style = self.compute_style(clip_el, {}, [])
        for child in clip_el.iter():
            if child is clip_el or not isinstance(child.tag, str):
                continue
            tag = local(child.tag)
            target = child
            cm = base @ pathdata.parse_transform(child.get("transform"))
            if tag == "use":
                target = self.ids.get(url_id(href(child)) or "")
                if target is None:
                    continue
                cm = cm @ translate(length(child.get("x"), 0.0) or 0, length(child.get("y"), 0.0) or 0) @ \
                    pathdata.parse_transform(target.get("transform"))
                tag = local(target.tag)
            if tag in SHAPES:
                cs = self.compute_style(target, style, [])
                if cs.get("clip-rule") == "evenodd":
                    even_odd = True
                subpaths.extend(transform_subpaths(self.shape_subpaths(target, tag), cm))
            elif tag == "text":
                self.warn("text used as a clipping path is not supported: left out of the clip")
        if not subpaths:
            return [SubPath((0, 0), [Line((0, 0))], True)], False
        return subpaths, even_odd

    # ----------------------------------------------------------------- figuras

    def shape_subpaths(self, el, tag: str) -> list[SubPath]:
        """The geometry of a basic shape, in its own user space."""
        g = el.get
        try:
            if tag == "path":
                return pathdata.parse_path(g("d"))
            if tag == "rect":
                w = length(g("width"), 0.0) or 0.0
                h = length(g("height"), 0.0) or 0.0
                rx, ry = length(g("rx"), None), length(g("ry"), None)
                if rx is None and ry is None:
                    rx = ry = 0.0
                elif rx is None:
                    rx = ry
                elif ry is None:
                    ry = rx
                return pathdata.rect(length(g("x"), 0.0) or 0, length(g("y"), 0.0) or 0, w, h, rx, ry)
            if tag == "circle":
                r = length(g("r"), 0.0) or 0.0
                return pathdata.ellipse(length(g("cx"), 0.0) or 0, length(g("cy"), 0.0) or 0, r, r)
            if tag == "ellipse":
                rx = length(g("rx"), None)
                ry = length(g("ry"), None)
                rx = ry if rx is None else rx
                ry = rx if ry is None else ry
                return pathdata.ellipse(length(g("cx"), 0.0) or 0, length(g("cy"), 0.0) or 0, rx or 0, ry or 0)
            if tag == "line":
                p0 = (length(g("x1"), 0.0) or 0, length(g("y1"), 0.0) or 0)
                p1 = (length(g("x2"), 0.0) or 0, length(g("y2"), 0.0) or 0)
                return [SubPath(p0, [Line(p1)])]
            if tag in ("polyline", "polygon"):
                pts = numbers(g("points"))
                return pathdata.polygon(pts[: len(pts) // 2 * 2], tag == "polygon")
        except pathdata.PathError as e:
            ident = g("id")
            self.warn(f"bad path data{' in #' + ident if ident else ''}: {e}; drawn up to the error")
            return []
        return []

    def render_shape(self, el, tag, m: Matrix, style: dict) -> list[Item]:
        if style.get("visibility") in ("hidden", "collapse"):
            return []
        user = self.shape_subpaths(el, tag)
        if not user:
            return []
        st = self.make_style(style, m, user, tag)
        if st.fill is not None and all(flat(sp) for sp in user):
            # Un relleno que no cubre nada (rectas sueltas): fuera
            st.fill = None
        if st.fill is None and st.stroke is None:
            return []
        out = transform_subpaths(user, m)
        items: list[Item] = [PathItem(subpaths=out, style=st)]
        if tag in ("path", "line", "polyline", "polygon") and self.o.markers != "ignore":
            items.extend(self.marker_shapes(user, style, m, st))
        return items

    def marker_shapes(self, user, style: dict, m: Matrix, st: Style) -> list[Item]:
        """The markers that are not arrow tips (those in the middle, and those of closed paths or paths of
        several parts), drawn as shapes at their vertices, turned as the path goes."""
        refs = {side: url_id(style.get(f"marker-{side}")) for side in ("start", "mid", "end")}
        if not any(refs.values()):
            return []
        vertices = path_vertices(user)
        if not vertices:
            return []
        width = length(style.get("stroke-width"), 1.0, percent_of=self.diagonal(), font_size=style["_font_px"])
        width = 1.0 if width is None else width
        items: list[Item] = []
        last = len(vertices) - 1
        for i, (point, d_in, d_out) in enumerate(vertices):
            side = "start" if i == 0 else "end" if i == last else "mid"
            ref = refs[side]
            # (al principio y al final, si ya hay una punta de flecha, no se dibuja otra vez)
            if not ref or (side != "mid" and getattr(st, side) is not None):
                continue
            items.extend(self.marker_at(ref, point, d_in, d_out, side, width, m, st))
        return items

    def marker_at(self, ident: str, point, d_in, d_out, side: str, width: float, m: Matrix, st: Style):
        """The content of marker IDENT placed at POINT (user space), drawn by this same reader."""
        el = self.ids.get(ident)
        if el is None or local(el.tag) != "marker":
            self.warn(f"marker #{ident} not found")
            return []
        orient = (el.get("orient") or "0").strip()
        if orient in ("auto", "auto-start-reverse"):
            angle = bisector(d_in, d_out)
            if orient == "auto-start-reverse" and side == "start":
                angle += 180
        else:
            angle = number(orient.removesuffix("deg"), 0.0)
        mw = length(el.get("markerWidth"), 3.0) or 3.0
        mh = length(el.get("markerHeight"), 3.0) or 3.0
        vb = numbers(el.get("viewBox"))
        vbm = viewbox_matrix(vb, mw, mh, el.get("preserveAspectRatio")) if len(vb) == 4 and vb[2] > 0 \
            and vb[3] > 0 else IDENTITY
        ref = vbm.apply((number(el.get("refX"), 0.0), number(el.get("refY"), 0.0)))
        k = width if el.get("markerUnits", "strokeWidth") == "strokeWidth" else 1.0
        place = m @ translate(*point) @ rotate(angle) @ scale(k) @ translate(-ref[0], -ref[1]) @ vbm
        # context-stroke y context-fill: los colores del trazado
        saved = self.context
        self.context = st
        try:
            mstyle = self.compute_style(el, {}, [])
            out: list[Item] = []
            for child in el:
                out.extend(self.render(child, place, mstyle, []))
        finally:
            self.context = saved
        return out

    def make_style(self, style: dict, m: Matrix, user_subpaths, tag: str = "path") -> Style:
        """The paint of a shape: colours, gradients, line, dashes, markers."""
        st = Style()
        o = self.o
        lw_factor = m.scale * self.pt_per_unit / (1 if o.scale_lines else self.user_scale)
        st.fill, fill_alpha = self.paint(style.get("fill", "black"), style, m, user_subpaths, "fill")
        st.stroke, stroke_alpha = self.paint(style.get("stroke", "none"), style, m, user_subpaths, "stroke")
        st.fill_opacity = number(style.get("fill-opacity"), 1.0) * fill_alpha
        st.stroke_opacity = number(style.get("stroke-opacity"), 1.0) * stroke_alpha
        width = length(style.get("stroke-width"), 1.0, percent_of=self.diagonal(), font_size=style["_font_px"])
        width = 1.0 if width is None else width
        if width <= 0:
            st.stroke = None
        st.line_width = width * lw_factor
        if st.fill_opacity <= 0:
            st.fill = None
        if st.stroke_opacity <= 0:
            st.stroke = None
        dash = style.get("stroke-dasharray", "none")
        if dash and dash != "none":
            vals = [length(v, 0.0, percent_of=self.diagonal()) or 0.0 for v in re.split(r"[\s,]+", dash.strip()) if v]
            if vals and sum(vals) > 0 and all(v >= 0 for v in vals):
                if len(vals) % 2:
                    vals = vals * 2
                st.dash = [v * lw_factor for v in vals]
                st.dash_offset = (length(style.get("stroke-dashoffset"), 0.0) or 0.0) * lw_factor
        st.cap = {"round": "round", "square": "rect"}.get(style.get("stroke-linecap", "butt"), "butt")
        join = style.get("stroke-linejoin", "miter")
        st.join = {"round": "round", "bevel": "bevel"}.get(join, "miter")
        if join in ("miter-clip", "arcs"):
            st.join = "miter"
        st.miter_limit = number(style.get("stroke-miterlimit"), 4.0)
        st.even_odd = style.get("fill-rule", "nonzero") == "evenodd"
        if st.stroke is not None and o.markers in ("arrows", "auto") and tag in ("path", "line", "polyline"):
            open_path = len(user_subpaths) == 1 and not user_subpaths[0].closed
            for side in ("start", "end"):
                ref = url_id(style.get(f"marker-{side}"))
                if not ref:
                    continue
                if not open_path:
                    # (se dibujan como figuras: marker_shapes)
                    continue
                tip = self.marker(ref, width * m.scale * self.pt_per_unit, m, side)
                # (con auto, solo la punta que tiene la forma del marcador; si no, marker_shapes lo dibuja tal cual)
                if tip is not None and (o.markers == "arrows" or tip.exact):
                    setattr(st, side, tip)
        return st

    def diagonal(self) -> float:
        """The normalised diagonal of the canvas, for lengths in % (SVG 1.1, 7.10)."""
        _, w, h = self.viewport()
        return math.hypot(w, h) / math.sqrt(2)

    def paint(self, value: str, style: dict, m: Matrix, user_subpaths, which: str):
        """(colour, Gradient or None; its alpha) for a fill or stroke value."""
        value = (value or "none").strip()
        if value == "none":
            return None, 1.0
        if value in ("context-stroke", "context-fill"):
            # (dentro de un marcador: el trazo o el relleno del trazado que lo lleva)
            ctx = self.context
            paint = None if ctx is None else ctx.stroke if value == "context-stroke" else ctx.fill
            return paint, 1.0
        if value.startswith("url("):
            ident = url_id(value)
            target = self.ids.get(ident or "")
            fallback = value[value.find(")") + 1:].strip()
            if target is None:
                if fallback:
                    return self.paint(fallback, style, m, user_subpaths, which)
                self.warn(f"paint server #{ident} not found: {which} left out")
                return None, 1.0
            tag = local(target.tag)
            if tag in ("linearGradient", "radialGradient"):
                return self.gradient(target, style, m, user_subpaths, which)
            if tag == "pattern":
                pattern = self.pattern(target, style, m, user_subpaths)
                if pattern is None:
                    return None, 1.0
                if which == "stroke" or self.o.patterns == "flat":
                    if which == "stroke":
                        self.warn("pattern strokes are drawn with a single colour")
                    return pattern.average(), 1.0
                return pattern, 1.0
            self.warn(f"paint server <{tag}> not supported")
            return None, 1.0
        if value == "currentColor":
            value = style.get("color", "black")
        c = parse_color(value)
        if c is None:
            self.warn(f"colour not understood: {value!r} (black used)")
            return BLACK, 1.0
        return c

    # ----------------------------------------------------------------- patrones

    def pattern_chain(self, el) -> list:
        """EL and the patterns it refers to (href), the first one first."""
        chain = [el]
        seen = {id(el)}
        while True:
            ref = self.ids.get(url_id(href(chain[-1])) or "")
            if ref is None or id(ref) in seen or local(ref.tag) != "pattern":
                return chain
            seen.add(id(ref))
            chain.append(ref)

    def pattern(self, el, style: dict, m: Matrix, user_subpaths):
        """A Pattern for a fill: its tile drawn by this same reader, in output units, and placed by a transform."""
        from .model import Pattern

        chain = self.pattern_chain(el)

        def attr(name, default=None):
            for p in chain:
                if p.get(name) is not None:
                    return p.get(name)
            return default

        content = next((p for p in chain if any(isinstance(c.tag, str) for c in p)), None)
        if content is None:
            return None
        ub = subpaths_bbox(user_subpaths) or (0, 0, 1, 1)
        bw, bh = max(ub[2] - ub[0], 1e-9), max(ub[3] - ub[1], 1e-9)

        def size(name, default, extent, origin=0.0):
            v = attr(name, default)
            if attr("patternUnits", "objectBoundingBox") == "objectBoundingBox":
                v = str(v).strip()
                f = float(v[:-1]) / 100 if v.endswith("%") else number(v, 0.0)
                return origin + f * extent
            return length(v, 0.0) or 0.0

        x, y = size("x", "0", bw, ub[0]), size("y", "0", bh, ub[1])
        w, h = size("width", "0", bw), size("height", "0", bh)
        if w <= 0 or h <= 0:
            return None
        pt = pathdata.parse_transform(attr("patternTransform"))
        # El contenido: en las unidades del patrón, o de la caja, o de su viewBox
        inner = IDENTITY
        vb = numbers(attr("viewBox"))
        if len(vb) == 4 and vb[2] > 0 and vb[3] > 0:
            inner = viewbox_matrix(vb, w, h, attr("preserveAspectRatio"))
        elif attr("patternContentUnits", "userSpaceOnUse") == "objectBoundingBox":
            inner = scale(bw, bh)
        full = m @ pt  # del espacio del patrón al de salida
        k = full.scale
        if k <= 0:
            return None
        # El contenido se dibuja a la escala de salida, con y hacia arriba y la esquina del mosaico en el origen;
        # lo demás (giro, inclinación, dónde empieza) lo hace la transformación del mosaico
        tile = Matrix(k, 0, 0, -k, 0, 0)
        rest = full.linear() @ tile.inverse()
        origin = full.apply((x, y))
        items = []
        pattern_style = self.compute_style(content, {}, [])
        for child in content:
            items.extend(self.render(child, tile @ inner, pattern_style, [], force=False))
        if not items:
            return None
        key = f"{el.get('id')}|{round(k, 6)}|{rest}|{round(w, 6)}|{round(h, 6)}"
        return Pattern(key, items, w * k, h * k, (rest.a, rest.b, rest.c, rest.d, origin[0], origin[1]))

    # ----------------------------------------------------------------- degradados

    def gradient_chain(self, el) -> list:
        """EL and the gradients it refers to (href), the first one first."""
        chain = [el]
        seen = {id(el)}
        while True:
            ref = self.ids.get(url_id(href(chain[-1])) or "")
            if ref is None or id(ref) in seen or local(ref.tag) not in ("linearGradient", "radialGradient"):
                return chain
            seen.add(id(ref))
            chain.append(ref)

    def gradient(self, el, style, m: Matrix, user_subpaths, which: str):
        chain = self.gradient_chain(el)

        def attr(name, default=None):
            for g in chain:
                if g.get(name) is not None:
                    return g.get(name)
            return default

        stops_el = next((g for g in chain if any(local(c.tag) == "stop" for c in g)), None)
        stops: list[Stop] = []
        last = 0.0
        if stops_el is not None:
            for s in stops_el:
                if local(s.tag) != "stop":
                    continue
                ss = self.compute_style(s, {}, [])
                off = s.get("offset", "0").strip()
                o = float(off[:-1]) / 100 if off.endswith("%") else number(off, 0.0)
                o = max(last, min(1.0, max(0.0, o)))
                last = o
                c = parse_color(ss.get("stop-color", "black")) if ss.get("stop-color") != "currentColor" \
                    else parse_color(style.get("color", "black"))
                color, alpha = c if c else (BLACK, 1.0)
                stops.append(Stop(o, color, alpha * number(ss.get("stop-opacity"), 1.0)))
        if not stops or self.o.gradients == "ignore":
            return None, 1.0
        alpha = 1.0
        opacities = {round(s.opacity, 3) for s in stops}
        if len(opacities) == 1:
            alpha = stops[0].opacity
        elif which == "stroke" or self.o.gradients != "shade":
            # (como sombreado, la opacidad que cambia pasa a un desvanecido de PGF; en un color solo, no)
            self.warn("gradients with varying opacity are drawn opaque when not drawn as shadings")
        return self.place_gradient(el, attr, stops, m, user_subpaths, which), alpha

    def place_gradient(self, el, attr, stops, m, user_subpaths, which):
        """The Gradient in output space, or a single colour when it cannot be one."""
        if len(stops) == 1:
            return stops[0].color
        if which == "stroke" or self.o.gradients == "flat":
            if which == "stroke":
                self.warn("gradient strokes are drawn with a single colour")
            return Gradient("linear", stops, (0, 0), (1, 0)).average()
        units = attr("gradientUnits", "objectBoundingBox")
        gt = pathdata.parse_transform(attr("gradientTransform"))
        if units == "objectBoundingBox":
            ub = subpaths_bbox(user_subpaths)
            if not ub or ub[2] - ub[0] <= 0 or ub[3] - ub[1] <= 0:
                return stops[-1].color
            base = m @ translate(ub[0], ub[1]) @ scale(ub[2] - ub[0], ub[3] - ub[1]) @ gt

            def coord(v, default):
                v = default if v is None else v.strip()
                return float(v[:-1]) / 100 if v.endswith("%") else number(v, 0.0)
        else:
            base = m @ gt
            _, vw, vh = self.viewport()

            def coord(v, default, extent=vw):
                v = default if v is None else v.strip()
                return length(v, 0.0, percent_of=extent) or 0.0
        spread = attr("spreadMethod", "pad")
        if spread != "pad":
            self.warn(f"gradient spreadMethod={spread} is drawn as pad")
        if local(el.tag) == "linearGradient":
            p1 = base.apply((coord(attr("x1"), "0%"), coord(attr("y1"), "0%")))
            p2 = base.apply((coord(attr("x2"), "100%"), coord(attr("y2"), "0%")))
            if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-12:
                return stops[-1].color
            return Gradient("linear", stops, p1, p2, spread=spread, obb=units == "objectBoundingBox")
        cx, cy = coord(attr("cx"), "50%"), coord(attr("cy"), "50%")
        r = coord(attr("r"), "50%")
        fx, fy = coord(attr("fx"), None) if attr("fx") else cx, coord(attr("fy"), None) if attr("fy") else cy
        if r <= 0:
            return stops[-1].color
        return Gradient("radial", stops, base.apply((cx, cy)), base.apply((cx + r, cy)),
                        base.apply((fx, fy)), spread, base.apply((cx, cy + r)), units == "objectBoundingBox")

    # ----------------------------------------------------------------- marcadores

    def marker(self, ident: str, stroke_pt: float, m: Matrix, side: str = "end") -> Marker | None:
        el = self.ids.get(ident)
        if el is None or local(el.tag) != "marker":
            self.warn(f"marker #{ident} not found")
            return None
        key = (ident, round(stroke_pt, 4), side)
        if key in self.marker_cache:
            return self.marker_cache[key]
        units_stroke = el.get("markerUnits", "strokeWidth") == "strokeWidth"
        mw = length(el.get("markerWidth"), 3.0) or 3.0
        mh = length(el.get("markerHeight"), 3.0) or 3.0
        vb = numbers(el.get("viewBox"))
        vbm = viewbox_matrix(vb, mw, mh, el.get("preserveAspectRatio")) if len(vb) == 4 and vb[2] > 0 \
            and vb[3] > 0 else IDENTITY
        subs: list[SubPath] = []
        filled = False
        stroked = False
        kinds = []
        own_color = None  # el color de relleno del marcador (context-stroke no cuenta)
        outline = 0.0
        mstyle = self.compute_style(el, {}, [])
        for child in el.iter():
            if child is el or not isinstance(child.tag, str):
                continue
            tag = local(child.tag)
            if tag not in SHAPES:
                continue
            cs = self.compute_style(child, mstyle, [])
            cm = pathdata.parse_transform(child.get("transform"))
            # (las transformaciones de los grupos dentro del marcador)
            p = self.parent.get(child)
            while p is not None and p is not el:
                cm = pathdata.parse_transform(p.get("transform")) @ cm
                p = self.parent.get(p)
            sub = transform_subpaths(self.shape_subpaths(child, tag), vbm @ cm)
            subs.extend(sub)
            kinds.append(tag)
            if cs.get("fill", "black") != "none":
                filled = True
                c = parse_color(cs.get("fill", "black"))
                if c and own_color is None:
                    own_color = c[0]
            if cs.get("stroke", "none") != "none":
                stroked = True
                # El trazo del contorno agranda el marcador
                outline = max(outline, (length(cs.get("stroke-width"), 1.0) or 0.0) * (vbm @ cm).scale)
        if not subs:
            self.marker_cache[key] = None
            return None
        box = bbox([p for sp in subs for p in sample(sp)])
        # Tamaño: en unidades del marcador, por el grosor de la línea si markerUnits=strokeWidth
        factor = stroke_pt if units_stroke else m.scale * self.pt_per_unit
        length_pt = (box[2] - box[0] + outline) * factor
        width_pt = (box[3] - box[1] + outline) * factor
        tip = marker_by_name(ident) or classify_marker(subs, kinds, filled)
        open_ = not filled and stroked
        if tip in ("Straight Barb", "Bar"):
            open_ = False
        # Lo que la punta sobresale del final: en SVG el marcador se pone en refX, no detrás del final
        ref = vbm.apply((number(el.get("refX"), 0.0), number(el.get("refY"), 0.0)))
        if side == "start" and el.get("orient") != "auto-start-reverse":
            extend = (ref[0] - box[0]) * factor
        else:
            extend = (box[2] - ref[0]) * factor
        # Hacia dónde mira: +x del marcador es el sentido del trazado (al principio, con auto-start-reverse, al revés)
        facing = tip_direction(subs)
        if side == "start" and el.get("orient") != "auto-start-reverse":
            facing = -facing
        # La punta tiene la forma del marcador si es una figura simple que TikZ dibuja igual (un triángulo de lados
        # rectos, un punto, un cuadrado, una barra, una punta abierta) y sin contorno propio que la agrande; los
        # dardos de Inkscape (Arrow1, Arrow2...) y lo demás solo se parecen
        exact = (marker_by_name(ident) is None and tip in ("Triangle", "Circle", "Square", "Bar", "Straight Barb")
                 and (outline == 0 or not filled))
        result = Marker(tip, open_, max(length_pt, 0.5), max(width_pt, 0.5), own_color if filled else None,
                        max(0.0, extend), facing < 0, exact)
        self.marker_cache[key] = result
        return result

    # ----------------------------------------------------------------- <use>

    def render_use(self, el, m: Matrix, style: dict, chain: list) -> list[Item]:
        ident = url_id(href(el))
        target = self.ids.get(ident or "")
        if target is None:
            self.warn(f"<use> refers to #{ident}, which is not there")
            return []
        x = length(el.get("x"), 0.0) or 0.0
        y = length(el.get("y"), 0.0) or 0.0
        full = m @ translate(x, y)
        tag = local(target.tag)
        if tag == "symbol":
            vb = numbers(target.get("viewBox"))
            w = length(el.get("width"), None) or length(target.get("width"), None)
            h = length(el.get("height"), None) or length(target.get("height"), None)
            if len(vb) == 4 and vb[2] > 0 and vb[3] > 0:
                w = w or vb[2]
                h = h or vb[3]
                full = full @ viewbox_matrix(vb, w, h, target.get("preserveAspectRatio"))
        # El contenido hereda el estilo del <use>
        if self.o.pics and not self.o.distorted and self.use_count.get(ident, 0) >= 2:
            signature = tuple(sorted((k, str(v)) for k, v in style.items() if k in INHERITED or k == "_font_px"))
            key = (ident, signature, round(full.a, 9), round(full.b, 9), round(full.c, 9), round(full.d, 9))
            if key not in self.pic_keys:
                lin = full.linear()
                content = self.render(target, lin, style, chain, force=True)
                if not content:
                    return []
                name = self.pic_name(ident)
                self.drawing.pics[name] = content
                self.pic_keys[key] = (name, union_bbox(i.bbox() for i in content))
            name, box = self.pic_keys[key]
            return [PicUse(name=name, pos=(full.e, full.f), content_bbox=box)]
        return self.render(target, full, style, chain, force=True)

    def pic_name(self, ident: str) -> str:
        base = re.sub(r"[^A-Za-z0-9]+", "", ident) or "pic"
        name = base
        n = 2
        while name in self.drawing.pics:
            name = f"{base}{n}"
            n += 1
        return name

    # ----------------------------------------------------------------- texto

    def render_text(self, el, m: Matrix, style: dict, chain: list) -> list[Item]:
        if self.o.text == "ignore":
            return []
        from .text import TextBuilder

        return TextBuilder(self, el, m, style, chain).items()

    def render_flow(self, el, m: Matrix, style: dict, chain: list) -> list[Item]:
        """Inkscape's flowed text (flowRoot): a node as wide as its region, with its paragraphs."""
        if self.o.text == "ignore":
            return []
        from .text import TextBuilder

        region = None
        for reg in el:
            if local(reg.tag) != "flowRegion":
                continue
            for shape in reg.iter():
                tag = local(shape.tag)
                if tag in SHAPES:
                    subs = transform_subpaths(self.shape_subpaths(shape, tag),
                                              pathdata.parse_transform(shape.get("transform")))
                    region = subpaths_bbox(subs)
                    break
            break
        if region is None:
            self.warn("flowed text without a region is left out")
            return []
        paras = []
        for c in el:
            if local(c.tag) == "flowPara":
                paras.append(c)
            elif local(c.tag) == "flowDiv":
                paras.extend(p for p in c if local(p.tag) == "flowPara")
        return TextBuilder(self, el, m, style, chain).flow(region, paras)

    # ----------------------------------------------------------------- imágenes

    def render_image(self, el, m: Matrix, style: dict) -> list[Item]:
        if self.o.images == "ignore" or style.get("visibility") in ("hidden", "collapse"):
            return []
        ref = href(el) or ""
        x = length(el.get("x"), 0.0) or 0.0
        y = length(el.get("y"), 0.0) or 0.0
        w = length(el.get("width"), None)
        h = length(el.get("height"), None)
        data = None
        ext = ""
        if ref.startswith("data:"):
            mm = re.match(r"data:image/(png|jpeg|jpg|gif|svg\+xml)(;base64)?,(.*)$", ref, re.S)
            if not mm or not mm.group(2):
                self.warn("an embedded image in a format other than base64 PNG or JPEG was left out")
                return []
            ext = {"jpeg": "jpg"}.get(mm.group(1), mm.group(1))
            if ext not in ("png", "jpg"):
                self.warn(f"embedded {mm.group(1)} images are not supported by LaTeX: left out")
                return []
            try:
                data = base64.b64decode(re.sub(r"\s+", "", mm.group(3)))
            except ValueError:
                self.warn("an embedded image could not be decoded: left out")
                return []
        else:
            path = Path(ref.removeprefix("file://"))
            if not path.is_absolute() and self.source:
                path = Path(self.source).parent / path
            ext = path.suffix.lower().lstrip(".")
            if ext not in ("png", "jpg", "jpeg", "pdf"):
                self.warn(f"image {ref} is not PNG, JPEG or PDF: left out")
                return []
            try:
                with open(path, "rb") as f:
                    data_head = f.read(1 << 16)
            except OSError:
                data_head = b""
                self.warn(f"image {ref} not found; it is referred to anyway")
            data = None
            intrinsic = image_size(data_head) if data_head else None
        if data is not None:
            intrinsic = image_size(data)
        if w is None or h is None:
            if intrinsic:
                w = w or intrinsic[0]
                h = h or intrinsic[1]
            else:
                self.warn("an image without width or height was left out")
                return []
        if w <= 0 or h <= 0:
            return []
        # preserveAspectRatio: la imagen dentro de su caja
        if intrinsic and el.get("preserveAspectRatio", "xMidYMid meet").split()[0] != "none":
            fit = viewbox_matrix([0, 0, intrinsic[0], intrinsic[1]], w, h, el.get("preserveAspectRatio"))
            iw, ih = intrinsic[0] * fit.a, intrinsic[1] * fit.d
            x, y = x + fit.e, y + fit.f
            w, h = iw, ih
        if data is not None:
            filename = self.image_writer(data, ext) if self.image_writer else ""
            if not filename:
                self.warn("embedded images need an output file or --image-dir: left out")
                return []
        else:
            filename = self.image_writer.refer(path) if self.image_writer else ref
        if not m.is_similarity(1e-4):
            self.warn("images under a skew or non-uniform scale are drawn without it")
        corner = m.apply((x, y + h))
        xv = m.apply_vector((w, 0))
        yv = m.apply_vector((0, h))
        rot = math.degrees(math.atan2(xv[1], xv[0]))
        return [ImageItem(pos=corner, width=math.hypot(*xv), height=math.hypot(*yv), rotation=rot,
                          filename=filename)]


# --------------------------------------------------------------------- ayudas


def user_geometry(o: Options, w: float, h: float) -> Matrix:
    """The transformation asked for (--stretch-x/y, --skew-x/y, --mirror, --rotate, --transform, applied in
    that order) in the SVG's pixels, around the centre of its W x H canvas. Rotation is counter-clockwise, as
    seen; skews and --transform are as in SVG (y going down)."""
    from .geometry import rotate, scale, skew_x, skew_y

    m = scale(o.stretch_x, o.stretch_y)
    if o.skew_x:
        m = skew_x(o.skew_x) @ m
    if o.skew_y:
        m = skew_y(o.skew_y) @ m
    flip = {"horizontal": (-1, 1), "vertical": (1, -1), "both": (-1, -1)}.get(o.mirror)
    if flip:
        m = scale(*flip) @ m
    if o.rotate:
        # (en SVG el eje y va hacia abajo: un giro visto en sentido antihorario es negativo)
        m = rotate(-o.rotate) @ m
    if o.transform:
        m = pathdata.parse_transform(o.transform) @ m
    if m.is_translation(1e-15) and not (m.e or m.f):
        return IDENTITY
    return translate(w / 2, h / 2) @ m @ translate(-w / 2, -h / 2)


def number(text, default: float) -> float:
    if text is None:
        return default
    try:
        t = str(text).strip()
        if t.endswith("%"):
            return float(t[:-1]) / 100
        return float(t)
    except ValueError:
        return default


def viewbox_matrix(vb, width: float, height: float, par: str | None) -> Matrix:
    """The matrix that puts the viewBox VB in a viewport of WIDTH x HEIGHT (preserveAspectRatio)."""
    vx, vy, vw, vh = vb
    sx, sy = width / vw, height / vh
    par = (par or "xMidYMid meet").split()
    align = par[0] if par else "xMidYMid"
    if align == "defer" and len(par) > 1:
        par = par[1:]
        align = par[0]
    slice_ = len(par) > 1 and par[1] == "slice"
    if align == "none":
        return Matrix(sx, 0, 0, sy, -vx * sx, -vy * sy)
    s = max(sx, sy) if slice_ else min(sx, sy)
    tx = -vx * s
    ty = -vy * s
    if "xMid" in align:
        tx += (width - vw * s) / 2
    elif "xMax" in align:
        tx += width - vw * s
    if "YMid" in align:
        ty += (height - vh * s) / 2
    elif "YMax" in align:
        ty += height - vh * s
    return Matrix(s, 0, 0, s, tx, ty)


def image_size(data: bytes) -> tuple[int, int] | None:
    """Width and height in pixels of a PNG or JPEG, from its header."""
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return struct.unpack(">II", data[16:24])
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return w, h
            seg = struct.unpack(">H", data[i + 2:i + 4])[0]
            i += 2 + seg
    return None


# Marcadores de Inkscape por su nombre (la idea viene de svg2tikz, de xyz2tex: Arrow1, Arrow2, Stop)
_MARKER_NAMES = (("arrow1", "Latex"), ("arrow2", "Stealth"), ("arrowwide", "Straight Barb"),
                 ("arrowtrianglestylized", "Stealth"), ("trianglein", "Triangle"), ("triangleout", "Triangle"),
                 ("stop", "Bar"), ("dot", "Circle"), ("ellipse", "Circle"), ("square", "Square"),
                 ("diamond", "Kite"))


def marker_by_name(ident: str) -> str | None:
    """The tip that the usual names of Inkscape's markers stand for, or None."""
    low = ident.lower()
    for prefix, tip in _MARKER_NAMES:
        if low.startswith(prefix):
            return tip
    return None


def classify_marker(subs: list[SubPath], kinds: list[str], filled: bool) -> str:
    """The arrows.meta tip that looks most like a marker's shape."""
    from .geometry import Arc, Cubic

    if kinds and all(k in ("circle", "ellipse") for k in kinds):
        return "Circle"
    if len(subs) == 1:
        sp = subs[0]
        curves = any(isinstance(s, (Cubic, Arc)) for s in sp.segments)
        pts = sp.points()
        # Sin el punto final repetido
        if len(pts) > 1 and math.dist(pts[0], pts[-1]) < 1e-9:
            pts = pts[:-1]
        if not curves:
            if len(pts) == 2:
                return "Bar"
            if len(pts) == 3 and not sp.closed and not filled:
                return "Straight Barb"
            if len(pts) == 3:
                return "Triangle"
            if len(pts) == 4:
                if _convex(pts):
                    xs = {round(p[0], 6) for p in pts}
                    ys = {round(p[1], 6) for p in pts}
                    return "Square" if len(xs) == 2 and len(ys) == 2 else "Kite"
                return "Stealth"
        else:
            # Un círculo hecho con curvas
            box = bbox(sample(sp))
            if box and sp.closed:
                cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
                r = [(math.dist((cx, cy), p)) for p in sample(sp)]
                if r and max(r) - min(r) < 0.05 * max(r):
                    return "Circle"
            return "Stealth" if not _convex(pts) and len(pts) >= 4 else "Latex"
    return "Latex"


def flat(sp: SubPath) -> bool:
    """Whether SP encloses no area: all its points on one straight line.

    The control points are enough: a cubic stays inside them, so if they all lie on a line, so does the curve.
    An arc is never flat.
    """
    from .geometry import Arc, Cubic, point_line_distance

    pts = [sp.start]
    for s in sp.segments:
        if isinstance(s, Arc):
            return False
        if isinstance(s, Cubic):
            pts += [s.c1, s.c2]
        pts.append(s.end)
    far = max(pts, key=lambda p: math.dist(p, pts[0]))
    if math.dist(far, pts[0]) < 1e-12:
        return True
    return all(point_line_distance(p, pts[0], far) < 1e-9 * (1 + math.dist(far, pts[0])) for p in pts)


def path_vertices(subpaths: list[SubPath]) -> list[tuple]:
    """(point, direction in, direction out) of each vertex of a path, as SVG puts markers on them: a closed
    part ends again at its start, and its ends take the directions of the closing segment."""
    out = []
    for sp in subpaths:
        segs = list(sp.segments)
        if sp.closed and segs and math.dist(sp.end, sp.start) > 1e-9:
            segs.append(Line(sp.start))
        if not segs:
            out.append((sp.start, None, None))
            continue
        cur = sp.start
        dirs = []
        for s in segs:
            dirs.append(segment_directions(cur, s))
            cur = s.end
        first_in = dirs[-1][1] if sp.closed else None
        out.append((sp.start, first_in, dirs[0][0]))
        cur = sp.start
        for i, s in enumerate(segs):
            nxt = dirs[i + 1][0] if i + 1 < len(segs) else (dirs[0][0] if sp.closed else None)
            out.append((s.end, dirs[i][1], nxt))
    return out


def segment_directions(start, s) -> tuple:
    """The directions of segment S where it starts and where it ends."""
    def vec(a, b):
        return (b[0] - a[0], b[1] - a[1])

    def nonzero(*vs):
        for v in vs:
            if abs(v[0]) + abs(v[1]) > 1e-12:
                return v
        return (1.0, 0.0)

    if isinstance(s, Cubic):
        return (nonzero(vec(start, s.c1), vec(start, s.c2), vec(start, s.end)),
                nonzero(vec(s.c2, s.end), vec(s.c1, s.end), vec(start, s.end)))
    if isinstance(s, Arc):
        n11, n21, n12, n22 = s.n
        sign = 1 if s.dt >= 0 else -1

        def tangent(t):
            st, ct = math.sin(t), math.cos(t)
            return (sign * (-n11 * st + n12 * ct), sign * (-n21 * st + n22 * ct))

        return nonzero(tangent(s.t0)), nonzero(tangent(s.t0 + s.dt))
    v = nonzero(vec(start, s.end))
    return v, v


def bisector(d_in, d_out) -> float:
    """The angle in degrees halfway between two directions (or that of the one there is)."""
    def unit(v):
        n = math.hypot(*v)
        return (v[0] / n, v[1] / n)

    if d_in is None and d_out is None:
        return 0.0
    if d_in is None or d_out is None:
        v = d_in or d_out
        return math.degrees(math.atan2(v[1], v[0]))
    a, b = unit(d_in), unit(d_out)
    s = (a[0] + b[0], a[1] + b[1])
    if math.hypot(*s) < 1e-9:
        return math.degrees(math.atan2(a[1], a[0]))
    return math.degrees(math.atan2(s[1], s[0]))


def tip_direction(subs: list[SubPath]) -> int:
    """+1 if a marker's shape points to +x (its narrow end there), -1 if to -x, 0 if it is symmetric."""
    pts = [p for sp in subs for p in sample(sp)]
    box = bbox(pts)
    if not box or box[2] - box[0] < 1e-12:
        return 0
    band = (box[2] - box[0]) * 0.15

    def spread(near):
        ys = [p[1] for p in pts if abs(p[0] - near) <= band]
        return max(ys) - min(ys) if ys else 0.0

    hi, lo = spread(box[2]), spread(box[0])
    if hi < lo * 0.6:
        return 1
    if lo < hi * 0.6:
        return -1
    return 0


def _convex(pts) -> bool:
    signs = set()
    n = len(pts)
    for i in range(n):
        a, b, c = pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        if abs(cross) > 1e-12:
            signs.add(cross > 0)
    return len(signs) <= 1


def parse_svg(data: bytes) -> ET.Element:
    """The root element of an SVG document (entities defined in the DOCTYPE are refused)."""
    if b"<!ENTITY" in data[:4096]:
        raise SVGError("documents that define XML entities are not read")
    try:
        return ET.fromstring(data)
    except ET.ParseError as e:
        raise SVGError(f"not well-formed XML: {e}") from None


def read_file(path: str | os.PathLike) -> bytes:
    """The bytes of an SVG, or of an SVGZ, uncompressed."""
    import gzip

    with open(path, "rb") as f:
        data = f.read()
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    return data
