"""Los ajustes que la ventana muestra: cada uno es una opción de la línea de comandos, con su rótulo y su control.

La ventana guarda sus valores por el nombre largo de la opción (unit, keep-canvas...), como el archivo de
configuración; para convertir arma con ellos los argumentos de la línea de comandos y los lee con el mismo
analizador (cli.parser), así que la ventana y py-svg2tikz no pueden entender una opción de dos maneras.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..interface import N_


@dataclass(frozen=True)
class Setting:
    key: str  # nombre largo de la opción (sin --)
    kind: str  # bool, choice, int, float, text
    label: str  # en inglés: se traduce al mostrarlo
    choices: tuple = ()
    invert: bool = False  # casilla marcada = la opción --no-... sin dar
    default: object = None  # el valor de la línea de comandos sin la opción
    minimum: float = 0
    maximum: float = 1000
    tip: str = ""


# Grupos de ajustes, en el orden de la ventana
GROUPS: list[tuple[str, list[Setting]]] = [
    (N_("Size and coordinates"), [
        Setting("keep-canvas", "bool", N_("Keep the SVG's canvas, margins included"), default=False,
                tip=N_("By default the picture is cropped to what is drawn")),
        Setting("unit", "choice", N_("Unit"), ("cm", "mm", "pt", "bp", "in"), default="cm"),
        Setting("precision", "choice", N_("Decimals"), ("auto", "0", "1", "2", "3", "4", "5", "6"),
                default="auto", tip=N_("auto: as many as the size of the drawing needs")),
        Setting("scale", "float", N_("Scale"), default=1.0, minimum=0.001, maximum=1000),
        Setting("width", "text", N_("Width"), default="", tip=N_("For example 8cm, 50mm or 3in (empty: none)")),
        Setting("height", "text", N_("Height"), default="", tip=N_("For example 8cm, 50mm or 3in (empty: none)")),
        Setting("origin", "choice", N_("Origin"), ("", "drawing", "canvas", "center", "svg"), default="",
                tip=N_("Where (0,0) is (empty: as the canvas setting says)")),
        Setting("bbox", "choice", N_("Picture size"), ("", "drawing", "canvas", "clip"), default="",
                tip=N_("What the picture covers (empty: as the canvas setting says)")),
        Setting("no-scale-lines", "bool", N_("Scale line widths with the drawing"), invert=True, default=False),
        Setting("no-scale-text", "bool", N_("Scale font sizes with the drawing"), invert=True, default=False),
    ]),
    (N_("Shapes and styles"), [
        Setting("simplify", "choice", N_("Simplify"), ("none", "low", "medium", "high", "extreme"), default="none",
                tip=N_("Shorter code, with small differences that grow with the level")),
        Setting("simplify-tolerance", "text", N_("Tolerance of simplifying"), default="",
                tip=N_("Instead of the level's: a length (0.5mm) or a part of the drawing's diagonal (0.3%)")),
        Setting("corner-angle", "float", N_("Corner angle (degrees)"), default=35.0, minimum=1, maximum=179,
                tip=N_("Where the way turns more than this, simplifying keeps a corner")),
        Setting("despeckle", "text", N_("Remove specks smaller than"), default="",
                tip=N_("A length (0.2mm) or a percentage (0.1%); empty: as the level says")),
        Setting("no-fit-curves", "bool", N_("Fit curves when simplifying"), invert=True, default=False),
        Setting("no-merge-paths", "bool", N_("Join commands that draw alike"), invert=True, default=False),
        Setting("no-shapes", "bool", N_("Recognise rectangles, circles and ellipses"), invert=True,
                default=False),
        Setting("tolerance", "float", N_("Tolerance of recognition"), default=0.001, minimum=0.00001,
                maximum=0.1),
        Setting("no-styles", "bool", N_("Named styles for repeated options"), invert=True, default=False),
        Setting("style-threshold", "int", N_("Uses that make a style"), default=3, minimum=2, maximum=100),
        Setting("no-hoist", "bool", N_("Common settings once, in the picture"), invert=True, default=False),
        Setting("colors", "choice", N_("Colours"), ("smart", "inline"), default="smart"),
        Setting("gradients", "choice", N_("Gradients"), ("shade", "flat", "ignore"), default="shade"),
        Setting("markers", "choice", N_("Markers"), ("auto", "arrows", "shapes", "ignore"), default="auto",
                tip=N_("auto: TikZ's tips where they have the marker's shape, the exact shape elsewhere; arrows: "
                       "always tips; shapes: always the exact shape")),
        Setting("patterns", "choice", N_("Pattern fills"), ("tile", "flat"), default="tile",
                tip=N_("tile: a TikZ pattern made of the SVG's tile; flat: one colour")),
        Setting("masks", "choice", N_("Masks"), ("fade", "ignore"), default="fade",
                tip=N_("fade: a TikZ fading made of the mask")),
        Setting("filters", "choice", N_("Shadows and blurs"), ("approximate", "ignore"), default="approximate",
                tip=N_("approximate: drawn as layers of growing outline")),
        Setting("no-pics", "bool", N_("Pics for repeated elements"), invert=True, default=False),
    ]),
    (N_("Colours"), [
        Setting("color-model", "choice", N_("Colour model"), ("HTML", "rgb", "RGB", "cmyk", "gray"), default="HTML",
                tip=N_("cmyk for print (a plain conversion, without a colour profile)")),
        Setting("color-filter", "choice", N_("Filter"), ("none", "grayscale", "sepia", "invert", "monochrome"),
                default="none"),
        Setting("brightness", "float", N_("Brightness"), default=1.0, minimum=0.01, maximum=10),
        Setting("contrast", "float", N_("Contrast"), default=1.0, minimum=0.01, maximum=10),
        Setting("saturation", "float", N_("Saturation"), default=1.0, minimum=0, maximum=10),
        Setting("hue", "float", N_("Hue rotation (degrees)"), default=0.0, minimum=-360, maximum=360),
        Setting("replace-color", "text", N_("Replace colours"), default="",
                tip=N_("For example: red=navy, #ff8800=black")),
    ]),
    (N_("Transformations"), [
        Setting("mirror", "choice", N_("Mirror"), ("none", "horizontal", "vertical", "both"), default="none"),
        Setting("rotate", "float", N_("Rotation (degrees)"), default=0.0, minimum=-360, maximum=360,
                tip=N_("Counter-clockwise, around the centre of the canvas")),
        Setting("skew-x", "float", N_("Skew along x (degrees)"), default=0.0, minimum=-89, maximum=89),
        Setting("skew-y", "float", N_("Skew along y (degrees)"), default=0.0, minimum=-89, maximum=89),
        Setting("stretch-x", "float", N_("Stretch along x"), default=1.0, minimum=0.01, maximum=100),
        Setting("stretch-y", "float", N_("Stretch along y"), default=1.0, minimum=0.01, maximum=100),
        Setting("perspective", "float", N_("Perspective"), default=0.0, minimum=-0.95, maximum=0.95,
                tip=N_("How much the top edge narrows (negative: the bottom edge)")),
        Setting("wave", "text", N_("Wave"), default="",
                tip=N_("Its height as a part of the canvas's, and its length as a part of its width: 0.05,0.5")),
        Setting("bulge", "float", N_("Bulge"), default=0.0, minimum=-0.95, maximum=0.95,
                tip=N_("Swells the middle (negative: pinches it)")),
        Setting("transform", "text", N_("SVG transform"), default="",
                tip=N_("Any SVG transform list, applied last, e.g. matrix(1 0 0.3 1 0 0)")),
    ]),
    (N_("Text"), [
        Setting("text", "choice", N_("Text as"), ("node", "path", "ignore"), default="node",
                tip=N_("path needs fontTools")),
        Setting("texmode", "choice", N_("Special characters"), ("math", "escape", "raw"), default="math",
                tip=N_("math keeps $...$; escape escapes all; raw leaves the text as it is")),
        Setting("texmode-attribute", "text", N_("Attribute with the text mode"), default=""),
        Setting("subsup", "choice", N_("Superscripts"), ("text", "math"), default="text"),
        Setting("unicode", "choice", N_("Greek letters and symbols"), ("latex", "keep"), default="latex",
                tip=N_("latex: as LaTeX commands, for any engine; keep: as they are")),
        Setting("font-size", "choice", N_("Font sizes"), ("exact", "latex", "none"), default="exact"),
        Setting("no-font-family", "bool", N_("Font families"), invert=True, default=False),
    ]),
    (N_("Output"), [
        Setting("standalone", "bool", N_("A whole document (standalone)"), default=False),
        Setting("no-header", "bool", N_("Comments at the top"), invert=True, default=False),
        Setting("no-comments", "bool", N_("Comments with ids and layer names"), invert=True, default=False),
        Setting("wrap", "int", N_("Break paths at (characters)"), default=100, minimum=0, maximum=1000),
        Setting("picture-options", "text", N_("More picture options"), default="",
                tip=N_("For example: scale=0.5, transform shape")),
        Setting("images", "choice", N_("Images"), ("include", "ignore"), default="include"),
        Setting("id", "text", N_("Only the element with id"), default="",
                tip=N_("Empty: the whole drawing. A click on the SVG picks one")),
        Setting("overlays", "choice", N_("Beamer overlays"), ("none", "accumulate", "single"), default="none",
                tip=N_("Each Inkscape layer on its own slides: from slide k on, or on slide k only")),
    ]),
]

SETTINGS: dict[str, Setting] = {s.key: s for _, group in GROUPS for s in group}
# Las secciones cerradas la primera vez: todas (se abren las que se usan, y eso queda guardado)
CLOSED = tuple(title for title, _ in GROUPS)
TRANSIENT = {"id"}  # ajustes que no se guardan con los valores propios ni en los conjuntos
ENGINES = ("lualatex", "pdflatex", "xelatex")


def defaults() -> dict:
    return {s.key: s.default for s in SETTINGS.values()}


def from_config(data: dict) -> dict:
    """The window's values from a configuration file's top level (unknown or bad keys are passed over)."""
    values = defaults()
    for key, value in data.items():
        s = SETTINGS.get(key)
        if s is None:
            continue
        if s.kind == "bool" and isinstance(value, bool):
            values[key] = value
        elif s.kind == "choice" and str(value) in s.choices:
            values[key] = str(value)
        elif s.kind == "int" and isinstance(value, int) and not isinstance(value, bool):
            values[key] = value
        elif s.kind == "float" and isinstance(value, (int, float)) and not isinstance(value, bool):
            values[key] = float(value)
        elif s.kind == "text" and isinstance(value, str):
            values[key] = value
        elif s.kind == "text" and isinstance(value, list) and all(isinstance(x, str) for x in value):
            # (--replace-color puede venir como lista)
            values[key] = ", ".join(value)
    return values


def to_config(values: dict) -> dict:
    """What differs from the defaults, for the configuration file."""
    out = {}
    for key, value in values.items():
        s = SETTINGS[key]
        # (el elemento elegido es de un archivo: no se guarda)
        if value == s.default or key in TRANSIENT:
            continue
        out[key] = int(value) if key == "precision" and value != "auto" else value
    return out


def argv(values: dict) -> list[str]:
    """The command line's arguments for VALUES (only what differs from its defaults)."""
    out: list[str] = []
    for key, value in values.items():
        s = SETTINGS[key]
        if value == s.default or (s.kind in ("text",) and not str(value).strip()) or (
                s.kind == "choice" and value == ""):
            continue
        if s.kind == "bool":
            if value:
                out.append(f"--{key}")
        else:
            out.append(f"--{key}={value}")
    return out


def options(values: dict):
    """Options for VALUES, through the command line's own parser (raises ValueError if a value is wrong)."""
    from .. import cli

    p = cli.parser()
    try:
        args = p.parse_args(["x.svg", "--no-config", *argv(values)])
    except SystemExit:
        raise ValueError("bad value") from None
    return cli.options_from(args).validate()
