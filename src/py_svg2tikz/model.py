"""El modelo intermedio: lo que el SVG dibuja, ya en el espacio de salida (unidades de TikZ, y hacia arriba).

El lector (document.py) llena estos objetos y el escritor (tikz.py) los convierte en órdenes de TikZ. Entre uno y
otro, shapes.py reconoce figuras (rectángulos, círculos...) en los trazados.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .colors import Color
from .geometry import Point, SubPath, subpaths_bbox, transform_subpaths, translate


@dataclass
class Stop:
    offset: float
    color: Color
    opacity: float


@dataclass
class Gradient:
    """A gradient already placed: its stops and its geometry in output space."""

    kind: str  # "linear" o "radial"
    stops: list[Stop]
    p1: Point  # lineal: inicio del vector; radial: centro
    p2: Point  # lineal: fin del vector; radial: un punto del círculo exterior
    focus: Point | None = None
    spread: str = "pad"
    p3: Point | None = None  # radial: el punto del círculo exterior en la otra dirección (el eje y)
    obb: bool = True  # en unidades de la caja del objeto (objectBoundingBox)

    def average(self) -> Color:
        """A single colour for when a gradient cannot be used (strokes, --gradients flat)."""
        if not self.stops:
            return Color(0, 0, 0)
        if len(self.stops) == 1:
            return self.stops[0].color
        return self.stops[0].color.mix(self.stops[-1].color, 0.5)


@dataclass
class Pattern:
    """A pattern fill: the content of one tile (already in output units, y up, its corner at the origin), the
    tile's size, and the transform that places the tiles (rotation, skew, and where the first tile starts)."""

    key: str  # el id del patrón, más lo que lo hace distinto (para declararlo una vez)
    items: list
    width: float
    height: float
    cm: tuple  # (a, b, c, d, e, f)

    def average(self):
        """A single colour for when the pattern cannot be drawn: the first fill or stroke of its content."""
        for it in self.items:
            st = getattr(it, "style", None)
            for paint in (getattr(st, "fill", None), getattr(st, "stroke", None)):
                if isinstance(paint, Color):
                    return paint
        return Color(0.5, 0.5, 0.5)


@dataclass
class Marker:
    """An arrow tip for TikZ, guessed from an SVG marker."""

    tip: str  # nombre de arrows.meta: Latex, Stealth, Triangle, Circle...
    open: bool
    length: float  # en pt
    width: float  # en pt
    color: Color | None = None  # si el marcador tiene color propio
    extend: float = 0.0  # pt que la punta sobresale del final del trazado
    reversed: bool = False  # la punta mira hacia dentro del trazado
    exact: bool = False  # si la punta de TikZ tiene la misma forma que el marcador (--markers auto la usa solo así)


@dataclass
class Style:
    """The paint of a path, with SVG's values already resolved."""

    fill: Color | Gradient | None = None
    stroke: Color | Gradient | None = None
    fill_opacity: float = 1.0
    stroke_opacity: float = 1.0
    opacity: float = 1.0
    line_width: float = 0.75  # pt
    dash: list[float] | None = None  # pt
    dash_offset: float = 0.0
    cap: str = "butt"
    join: str = "miter"
    miter_limit: float = 4.0
    even_odd: bool = False
    start: Marker | None = None
    end: Marker | None = None


@dataclass
class Item:
    comment: str = ""
    classes: tuple[str, ...] = ()
    source: str = ""  # el id del elemento más interno que lo dibuja (para elegirlo en la ventana)

    def translated(self, dx: float, dy: float):
        raise NotImplementedError

    def bbox(self):
        return None


@dataclass
class PathItem(Item):
    subpaths: list[SubPath] = field(default_factory=list)
    style: Style = field(default_factory=Style)

    def translated(self, dx, dy):
        m = translate(dx, dy)
        g = self.style
        for attr in ("fill", "stroke"):
            paint = getattr(g, attr)
            if isinstance(paint, Gradient):
                setattr(g, attr, Gradient(paint.kind, paint.stops, m.apply(paint.p1), m.apply(paint.p2),
                                          m.apply(paint.focus) if paint.focus else None, paint.spread,
                                          m.apply(paint.p3) if paint.p3 else None, paint.obb))
            elif isinstance(paint, Pattern):
                # (el mosaico empieza donde empezaba, movido con el trazado)
                a, b, c, d, e, f = paint.cm
                setattr(g, attr, Pattern(paint.key + f"|{dx},{dy}", paint.items, paint.width, paint.height,
                                         (a, b, c, d, e + dx, f + dy)))
        self.subpaths = transform_subpaths(self.subpaths, m)
        return self

    def bbox(self):
        return subpaths_bbox(self.subpaths)


@dataclass
class TextRun:
    text: str
    bold: bool | None = None
    italic: bool | None = None
    size: float | None = None  # pt, si difiere del nodo
    color: Color | None = None
    shift: str = ""  # "super" o "sub"
    par: bool = False  # un salto de párrafo (texto fluido)


@dataclass
class TextItem(Item):
    pos: Point = (0.0, 0.0)
    runs: list[TextRun] = field(default_factory=list)
    anchor: str = "start"  # start, middle, end
    rotation: float = 0.0
    size: float = 12.0  # pt
    family: str = ""  # serif, sans, mono o vacío
    bold: bool = False
    italic: bool = False
    color: Color | None = None
    opacity: float = 1.0
    baseline: str = "base"  # base, mid, top (dominant-baseline)
    mode: str = ""  # modo del texto, si un atributo lo cambia (--texmode-attribute)
    path: list[SubPath] | None = None  # texto sobre un trazado (textPath), en el espacio de salida
    start: float = 0.0  # dónde empieza (o se centra, o acaba) sobre el trazado, en unidades de salida
    width: float | None = None  # texto fluido: el ancho de su región, en unidades de salida
    align: str = "left"  # texto fluido: left, center, right, justify

    def translated(self, dx, dy):
        self.pos = (self.pos[0] + dx, self.pos[1] + dy)
        if self.path:
            self.path = transform_subpaths(self.path, translate(dx, dy))
        return self

    def bbox(self):
        if self.path:
            return subpaths_bbox(self.path)
        # Solo el punto de anclaje: el tamaño del texto lo sabe LaTeX
        return (self.pos[0], self.pos[1], self.pos[0], self.pos[1])


@dataclass
class ImageItem(Item):
    pos: Point = (0.0, 0.0)  # esquina inferior izquierda
    width: float = 0.0
    height: float = 0.0
    rotation: float = 0.0
    filename: str = ""
    opacity: float = 1.0

    def translated(self, dx, dy):
        self.pos = (self.pos[0] + dx, self.pos[1] + dy)
        return self

    def bbox(self):
        return (self.pos[0], self.pos[1], self.pos[0] + self.width, self.pos[1] + self.height)


@dataclass
class Mask:
    """An SVG mask: its content (in output space; its luminance gives the opacity) and the region it covers."""

    items: list
    region: tuple  # (x0, y0, x1, y1)

    def translated(self, dx, dy):
        for it in self.items:
            it.translated(dx, dy)
        x0, y0, x1, y1 = self.region
        self.region = (x0 + dx, y0 + dy, x1 + dx, y1 + dy)
        return self


@dataclass
class Scope(Item):
    children: list[Item] = field(default_factory=list)
    clip: list[SubPath] | None = None
    clip_even_odd: bool = False
    opacity: float = 1.0
    label: str = ""  # nombre de capa de Inkscape
    mask: Mask | None = None
    layer: bool = False  # una capa de Inkscape
    overlay: str = ""  # las diapositivas de Beamer en que se ve (--overlays), como "2-"

    def translated(self, dx, dy):
        for c in self.children:
            c.translated(dx, dy)
        if self.clip:
            self.clip = transform_subpaths(self.clip, translate(dx, dy))
        if self.mask:
            self.mask.translated(dx, dy)
        return self

    def bbox(self):
        from .geometry import union_bbox

        box = union_bbox(c.bbox() for c in self.children)
        if self.clip and box:
            clip = subpaths_bbox(self.clip)
            if clip:
                box = (max(box[0], clip[0]), max(box[1], clip[1]), min(box[2], clip[2]), min(box[3], clip[3]))
        if self.mask and box:
            # (fuera de la región de la máscara no se ve nada)
            r = self.mask.region
            box = (max(box[0], r[0]), max(box[1], r[1]), min(box[2], r[2]), min(box[3], r[3]))
            if box[0] > box[2] or box[1] > box[3]:
                return None
        return box


@dataclass
class PicUse(Item):
    name: str = ""
    pos: Point = (0.0, 0.0)
    content_bbox: tuple | None = None

    def translated(self, dx, dy):
        self.pos = (self.pos[0] + dx, self.pos[1] + dy)
        return self

    def bbox(self):
        b = self.content_bbox
        if not b:
            return None
        return (b[0] + self.pos[0], b[1] + self.pos[1], b[2] + self.pos[0], b[3] + self.pos[1])


@dataclass
class Drawing:
    """Everything that is drawn, and what was learnt on the way."""

    items: list[Item] = field(default_factory=list)
    pics: dict[str, list[Item]] = field(default_factory=dict)  # nombre -> contenido
    width: float = 0.0  # tamaño del lienzo, en unidades de salida
    height: float = 0.0
    canvas: tuple | None = None  # (xmin, ymin, xmax, ymax) del lienzo
    warnings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # lo que se hizo (no son avisos): el resumen de --simplify
    title: str = ""
