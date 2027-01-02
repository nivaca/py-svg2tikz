"""La línea de comandos de py-svg2tikz.

Convierte uno o varios SVG (o SVGZ) en TikZ: a la salida estándar, a un archivo (-o) o, con varios archivos, a un
.tex junto a cada uno (o en la carpeta de -d). Los avisos (lo que no se pudo convertir del todo) van a la salida de
errores. Con --check, el resultado se compila con LaTeX para comprobar que funciona.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import __version__, convert
from .document import SVGError, read_file
from .options import UNITS, Options
from .simplify import LEVELS
from .units import parse_dimension

# El texto de --help, en inglés (la descripción del módulo está en español)
DESCRIPTION = """Convert SVG drawings into TikZ code for LaTeX.

Shapes are recognised (rectangles, rounded rectangles, circles, ellipses,
elliptical arcs), repeated styles become named TikZ styles, colours get
xcolor names, text becomes TikZ nodes, gradients become PGF shadings,
markers become arrows.meta tips, clip paths become \\clip scopes and
repeated <use> elements become pics."""

EPILOG = """examples:
  py-svg2tikz drawing.svg                    TikZ code on standard output
  py-svg2tikz drawing.svg -o drawing.tex     to a file
  py-svg2tikz -s drawing.svg -o fig.tex      a whole document (standalone)
  py-svg2tikz --width 8cm --simplify medium drawing.svg
  py-svg2tikz *.svg -d tikz/                 many files, one .tex each
  py-svg2tikz drawing.svg --check            compile the result with lualatex"""


CONFIG_HINT = "~/.config/py-svg2tikz/config.toml"
# Las opciones que un archivo de configuración no puede fijar
NOT_IN_CONFIG = {"inputs", "output", "help", "version", "config", "no_config", "id", "preset", "save_preset",
                 "list_presets", "delete_preset", "reset_defaults"}
# Lo que --save-preset no guarda: a dónde va la salida y cómo se corre, no cómo se convierte
NOT_IN_PRESET = NOT_IN_CONFIG | {"output_dir", "jobs", "check", "clipboard", "quiet", "image_dir"}


def precision_arg(text: str) -> int | None:
    if str(text).strip().lower() == "auto":
        return None
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number of decimals: {text!r} (or 'auto')") from None
    if not 0 <= value <= 10:
        raise argparse.ArgumentTypeError("the decimals go from 0 to 10")
    return value


def config_path() -> Path:
    from . import settings

    return settings.path()


def load_config(p: argparse.ArgumentParser, path: Path) -> dict:
    """The defaults in a TOML file: long option names as keys ("unit = 'mm'", "no-comments = true")."""
    import tomllib

    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise ValueError(f"{path}: {e.strerror}") from None
    except tomllib.TOMLDecodeError as e:
        raise ValueError(f"{path}: {e}") from None
    actions = {a.dest: a for a in p._actions}
    out = {}
    for key, value in data.items():
        if key in ("gui", "programs"):
            # (la tabla de la ventana, y la de los programas de fuera, que programs.py lee aparte)
            continue
        dest = key.lstrip("-").replace("-", "_")
        action = actions.get(dest)
        if action is None or dest in NOT_IN_CONFIG:
            raise ValueError(f"{path}: unknown option {key!r}")
        if isinstance(action, argparse._AppendAction):
            # (una opción que se repite: un texto o una lista de textos)
            items = [value] if isinstance(value, str) else value
            if not isinstance(items, list) or not all(isinstance(x, str) for x in items):
                raise ValueError(f"{path}: {key} takes a text or a list of texts")
            value = items
        elif action.nargs == 0:
            # Las opciones sin valor (--no-styles...) piden true o false
            if not isinstance(value, bool):
                raise ValueError(f"{path}: {key} takes true or false")
        elif action.type is not None:
            try:
                value = action.type(value if isinstance(value, str) else value)
            except (TypeError, ValueError, argparse.ArgumentTypeError) as e:
                raise ValueError(f"{path}: {key}: {e}") from None
        if action.choices and value not in action.choices:
            raise ValueError(f"{path}: {key} must be one of {', '.join(map(str, action.choices))}")
        out[dest] = value
    return out


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="py-svg2tikz", description=DESCRIPTION, epilog=EPILOG,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("inputs", nargs="*", metavar="SVG", help="SVG or SVGZ files ('-' reads standard input)")
    p.add_argument("-V", "--version", action="version", version=f"py-svg2tikz {__version__}")

    out = p.add_argument_group("output")
    out.add_argument("-o", "--output", metavar="FILE", help="write here ('-' is standard output; one input only)")
    out.add_argument("-d", "--output-dir", metavar="DIR", help="write NAME.tex for each input in DIR")
    kind = out.add_mutually_exclusive_group()
    kind.add_argument("-s", "--standalone", action="store_true", help="a whole LaTeX document (standalone class)")
    kind.add_argument("--code-only", action="store_true",
                      help="only the drawing commands, without the tikzpicture environment (implies "
                           "--no-styles, --no-hoist and --colors inline)")
    out.add_argument("--no-header", action="store_true", help="no comment lines at the top")
    out.add_argument("--no-comments", action="store_true", help="no comments with the ids and layer names")
    out.add_argument("--wrap", type=int, default=100, metavar="N",
                     help="break long paths at N characters (0: never; default 100)")
    out.add_argument("--clipboard", action="store_true", help="also copy the result to the clipboard")
    out.add_argument("--check", nargs="?", const="lualatex", metavar="ENGINE",
                     help="compile the result to check it (lualatex by default, or pdflatex, xelatex)")
    out.add_argument("-q", "--quiet", action="store_true", help="do not show warnings")
    out.add_argument("-j", "--jobs", type=int, default=0, metavar="N",
                     help="convert several files N at a time (default: as many as there are processors)")
    out.add_argument("--picture-options", metavar="OPTIONS", default="",
                     help="more options for the tikzpicture, e.g. 'scale=0.5, transform shape'")

    st = p.add_argument_group("settings and presets")
    st.add_argument("--config", metavar="FILE",
                    help=f"read default options from FILE (default: {CONFIG_HINT}, if it exists)")
    st.add_argument("--no-config", action="store_true", help="do not read any configuration file")
    st.add_argument("--reset-defaults", action="store_true",
                    help="forget the saved defaults (the options in the configuration file; the window's own "
                         "settings stay)")
    st.add_argument("--preset", action="append", default=[], metavar="NAME",
                    help="use a preset instead of the saved defaults (a name, or a .toml file); several are "
                         "applied in order, and the command line's options go above them")
    st.add_argument("--save-preset", metavar="NAME",
                    help="save the options in effect (those that differ from the usual values) as a preset")
    st.add_argument("--list-presets", action="store_true", help="list the presets, the user's and the built-in ones")
    st.add_argument("--delete-preset", metavar="NAME", help="delete one of the user's presets")

    geo = p.add_argument_group("size and coordinates")
    geo.add_argument("-u", "--unit", choices=UNITS, default="cm", help="unit of the coordinates (default cm)")
    geo.add_argument("-p", "--precision", type=precision_arg, default=None, metavar="N",
                     help="decimals of the coordinates, or 'auto' (default): as many as the size of the drawing "
                          "needs, so that rounding stays within 1/2000 of it")
    geo.add_argument("--scale", type=float, default=1.0, help="scale factor (default 1: the SVG's own size)")
    geo.add_argument("--width", metavar="LENGTH", help="scale to this width (e.g. 8cm, 50mm, 3in)")
    geo.add_argument("--height", metavar="LENGTH", help="scale to this height (with --width: fit in both)")
    geo.add_argument("--keep-canvas", action="store_true",
                     help="keep the SVG's canvas, with its margins: (0,0) at its lower left corner and the "
                          "picture as large as it (by default the picture is cropped to what is drawn)")
    geo.add_argument("--origin", choices=("canvas", "drawing", "center", "svg"), default=None,
                     help="where (0,0) is: the lower left corner of what is drawn (default) or of the canvas "
                          "(default with --keep-canvas), the canvas' centre, or the SVG's origin")
    geo.add_argument("--bbox", choices=("drawing", "canvas", "clip"), default=None,
                     help="size of the picture: what is drawn (default), the whole SVG canvas (default with "
                          "--keep-canvas), or the canvas with what lies outside it clipped")
    geo.add_argument("--no-scale-lines", action="store_true",
                     help="keep line widths as in the SVG when scaling (--scale, --width, --height)")
    geo.add_argument("--no-scale-text", action="store_true", help="keep font sizes as in the SVG when scaling")
    geo.add_argument("--id", metavar="ID", help="convert only the element with this id (and what it holds)")

    sh = p.add_argument_group("shapes and styles")
    sh.add_argument("--simplify", choices=tuple(LEVELS), default="none",
                    help="simplify paths: fewer points and curves, within a tolerance that grows with the "
                         "level (default none: exact)")
    sh.add_argument("--simplify-tolerance", metavar="LENGTH",
                    help="the tolerance of --simplify instead of its level's: a length (0.5mm, 1pt) or a part "
                         "of the drawing's diagonal (0.3%%); alone, it simplifies as the level medium does")
    sh.add_argument("--corner-angle", type=float, default=35.0, metavar="DEGREES",
                    help="where the way turns more than this, --simplify keeps a corner (default 35)")
    sh.add_argument("--despeckle", metavar="LENGTH",
                    help="remove specks smaller than LENGTH (0.2mm, 0.1%%): dust of traced drawings (by default "
                         "only with --simplify high or extreme)")
    sh.add_argument("--no-fit-curves", action="store_true",
                    help="with --simplify, do not fit curves to dense lines and chains of curves")
    sh.add_argument("--no-merge-paths", action="store_true",
                    help="with --simplify, do not join consecutive commands that draw alike")
    sh.add_argument("--no-shapes", action="store_true",
                    help="do not recognise rectangles, circles and ellipses: plain paths")
    sh.add_argument("--tolerance", type=float, default=1e-3,
                    help="relative tolerance of shape recognition (default 0.001)")
    sh.add_argument("--no-styles", action="store_true", help="do not turn repeated options into named styles")
    sh.add_argument("--style-threshold", type=int, default=3, metavar="N",
                    help="uses that make a named style (default 3)")
    sh.add_argument("--no-hoist", action="store_true",
                    help="do not move the most common line width, cap, join and font to the picture")
    sh.add_argument("--colors", choices=("smart", "inline"), default="smart",
                    help="smart: xcolor names and \\definecolor (default); inline: rgb values in the options")
    sh.add_argument("--gradients", choices=("shade", "flat", "ignore"), default="shade",
                    help="gradients as PGF shadings (default), as one colour, or left out")
    sh.add_argument("--overlays", choices=("none", "accumulate", "single"), default="none",
                    help="Beamer: each Inkscape layer on its own slides, from the bottom one: from slide k on "
                         "(accumulate) or on slide k only (single); a layer named like 'Arrows <3->' gives its own")
    sh.add_argument("--filters", choices=("approximate", "ignore"), default="approximate",
                    help="shadows and blurs drawn as layers of growing outline (default), or left out")
    sh.add_argument("--masks", choices=("fade", "ignore"), default="fade",
                    help="masks as TikZ fadings made of the mask's content (default), or left out")
    sh.add_argument("--patterns", choices=("tile", "flat"), default="tile",
                    help="pattern fills as TikZ patterns made of the SVG's tile (default), or as one colour")
    sh.add_argument("--markers", choices=("auto", "arrows", "shapes", "ignore"), default="auto",
                    help="auto: arrows.meta tips where one has the marker's shape, the exact shape elsewhere (default); arrows: always tips; shapes: always the exact shape; ignore: left out")
    sh.add_argument("--no-pics", action="store_true", help="repeat what <use> repeats instead of making pics")

    co = p.add_argument_group("colours")
    co.add_argument("--color-model", choices=("HTML", "rgb", "RGB", "cmyk", "gray"), default="HTML",
                    help="the model of \\definecolor, of inline colours and of shadings (default HTML; cmyk for "
                         "print: by the usual naive conversion, without a colour profile)")
    co.add_argument("--color-filter", choices=("none", "grayscale", "sepia", "invert", "monochrome"),
                    default="none", help="change every colour: to greys, to sepia, to its negative, or to black "
                                         "and white (default none)")
    co.add_argument("--brightness", type=float, default=1.0, metavar="F",
                    help="multiply every colour by F (default 1; 0.8 darker, 1.2 lighter)")
    co.add_argument("--contrast", type=float, default=1.0, metavar="F",
                    help="spread the colours away from mid grey by F (default 1)")
    co.add_argument("--saturation", type=float, default=1.0, metavar="F",
                    help="multiply the saturation by F (default 1; 0 greys, 2 brighter colours)")
    co.add_argument("--hue", type=float, default=0.0, metavar="DEGREES",
                    help="turn every colour's hue by DEGREES (default 0)")
    co.add_argument("--replace-color", action="append", default=[], metavar="FROM=TO", dest="replace_color",
                    help="replace a colour, before the other changes: red=navy, '#ff8800=black' (several "
                         "times, or several separated by commas)")

    gt = p.add_argument_group("transformations (of the whole drawing, around the centre of its canvas)")
    gt.add_argument("--mirror", choices=("none", "horizontal", "vertical", "both"), default="none",
                    help="flip the drawing left to right, upside down, or both (default none)")
    gt.add_argument("--rotate", type=float, default=0.0, metavar="DEGREES",
                    help="turn the drawing counter-clockwise by DEGREES")
    gt.add_argument("--perspective", type=float, default=0.0, metavar="F",
                    help="narrow the top edge by F (0 to 0.95; negative: the bottom edge), as seen in perspective")
    gt.add_argument("--wave", type=str, default="", metavar="A[,L]",
                    help="bend the drawing in a wave A times the height of the canvas high, L times its width long "
                         "(default 1)")
    gt.add_argument("--bulge", type=float, default=0.0, metavar="F",
                    help="swell the middle by F (0 to 0.95; negative: pinch it)")
    gt.add_argument("--skew-x", type=float, default=0.0, metavar="DEGREES", help="slant it along x (as SVG's skewX)")
    gt.add_argument("--skew-y", type=float, default=0.0, metavar="DEGREES", help="slant it along y (as SVG's skewY)")
    gt.add_argument("--stretch-x", type=float, default=1.0, metavar="F", help="stretch it along x by F")
    gt.add_argument("--stretch-y", type=float, default=1.0, metavar="F", help="stretch it along y by F")
    gt.add_argument("--transform", default="", metavar="LIST",
                    help="any SVG transform list, applied last: 'matrix(1 0 0.3 1 0 0)', 'rotate(30) scale(2 1)'")

    tx = p.add_argument_group("text")
    tx.add_argument("--text", choices=("node", "path", "ignore"), default="node",
                    help="text as TikZ nodes (default), as outlines (needs fontTools), or left out")
    tx.add_argument("--texmode", choices=("math", "escape", "raw"), default="math",
                    help="math: escape LaTeX's special characters but keep $...$ (default); escape: escape "
                         "everything; raw: the text is LaTeX already")
    tx.add_argument("--texmode-attribute", metavar="NAME",
                    help="an attribute (e.g. data-texmode) that sets the text mode of an element and what it "
                         "holds")
    tx.add_argument("--unicode", choices=("latex", "keep"), default="latex",
                    help="Greek letters and symbols such as ×, ±, ≤, ° as LaTeX commands, for any engine "
                         "(default), or kept as they are (for LuaLaTeX or XeLaTeX with a font that has them)")
    tx.add_argument("--subsup", choices=("text", "math"), default="text",
                    help="superscripts and subscripts as \\textsuperscript (default) or $^{...}$")
    tx.add_argument("--font-size", choices=("exact", "latex", "none"), default="exact",
                    help="exact: \\fontsize (default); latex: the nearest size command (\\small, \\large...); "
                         "none: the document's size")
    tx.add_argument("--no-font-family", action="store_true",
                    help="do not map font families to \\rmfamily, \\sffamily, \\ttfamily")

    im = p.add_argument_group("images")
    im.add_argument("--images", choices=("include", "ignore"), default="include",
                    help="raster images as \\includegraphics (default) or left out")
    im.add_argument("--image-dir", metavar="DIR",
                    help="where to write embedded images (default: beside the output file)")
    return p


def wave_args(text: str) -> tuple[float, float]:
    """(amplitude, length) from --wave A[,L]."""
    text = (text or "").strip()
    if not text:
        return 0.0, 1.0
    parts = [p.strip() for p in text.split(",")]
    try:
        amp = float(parts[0])
        length = float(parts[1]) if len(parts) > 1 and parts[1] else 1.0
    except ValueError:
        raise ValueError(f"--wave takes A or A,L (numbers), not {text!r}") from None
    return amp, length


def options_from(args) -> Options:
    o = Options(
        unit=args.unit, precision=args.precision, scale=args.scale, origin=args.origin, bbox=args.bbox,
        keep_canvas=args.keep_canvas,
        simplify=args.simplify, simplify_tolerance=(args.simplify_tolerance or "").strip(),
        corner_angle=args.corner_angle, despeckle=(args.despeckle or "").strip(), fit_curves=not args.no_fit_curves,
        merge_paths=not args.no_merge_paths, shapes=not args.no_shapes, styles=not args.no_styles,
        style_threshold=max(2, args.style_threshold), hoist=not args.no_hoist, text=args.text,
        text_mode=args.texmode, text_mode_attribute=args.texmode_attribute, subsup=args.subsup, unicode=args.unicode,
        font_size=args.font_size, fonts="none" if args.no_font_family else "map", gradients=args.gradients, patterns=args.patterns, masks=args.masks, filters=args.filters, overlays=args.overlays,
        markers=args.markers, images=args.images, image_dir=args.image_dir, pics=not args.no_pics,
        comments=not args.no_comments, colors=args.colors, scale_lines=not args.no_scale_lines,
        scale_text=not args.no_scale_text, only_id=args.id, tolerance=args.tolerance,
        standalone=args.standalone, header=not args.no_header, wrap=max(0, args.wrap),
        picture_options=args.picture_options.strip().strip(","),
        color_model=args.color_model, color_filter=args.color_filter, brightness=args.brightness,
        contrast=args.contrast, saturation=args.saturation, hue=args.hue, replace_colors=tuple(args.replace_color),
        mirror=args.mirror, rotate=args.rotate, skew_x=args.skew_x, skew_y=args.skew_y, stretch_x=args.stretch_x,
        stretch_y=args.stretch_y, transform=args.transform.strip(),
        perspective=args.perspective, wave=wave_args(args.wave)[0], wave_length=wave_args(args.wave)[1],
        bulge=args.bulge,
    )
    for name in ("width", "height"):
        value = getattr(args, name)
        if value:
            v, unit = parse_dimension(value)
            # A la unidad de salida
            from .options import UNIT_PER_PX
            from .units import PX_PER

            setattr(o, name, v * PX_PER[unit] * UNIT_PER_PX[o.unit])
    if args.code_only:
        o.styles = False
        o.hoist = False
        o.colors = "inline"
        o.header = False
    return o


class ImageWriter:
    """Writes the embedded images beside the output, as NAME-image1.png..."""

    def __init__(self, folder: Path, stem: str, tex_dir: Path, prefix: str = "image"):
        self.folder = folder
        self.stem = stem
        self.tex_dir = tex_dir
        self.prefix = prefix
        self.count = 0

    def refer(self, path: Path) -> str:
        """How the .tex refers to an image file: relative to its folder if it can."""
        try:
            return Path(path).resolve().relative_to(self.tex_dir.resolve()).as_posix()
        except ValueError:
            import os

            return Path(os.path.relpath(Path(path).resolve(), self.tex_dir.resolve())).as_posix()

    def __call__(self, data: bytes, ext: str) -> str:
        self.count += 1
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.folder / f"{self.stem}-{self.prefix}{self.count}.{ext}"
        path.write_bytes(data)
        try:
            return path.resolve().relative_to(self.tex_dir.resolve()).as_posix()
        except ValueError:
            return path.resolve().as_posix()


def code_only(text: str) -> str:
    """The lines between \\begin{tikzpicture} and \\end{tikzpicture}, without their first indentation."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("\\begin{tikzpicture}"))
    # Las opciones pueden ocupar varias líneas, hasta "  ]"
    if lines[start].endswith("["):
        while not lines[start].strip() == "]":
            start += 1
    end = max(i for i, line in enumerate(lines) if line.startswith("\\end{tikzpicture}"))
    return "\n".join(line[2:] if line.startswith("  ") else line for line in lines[start + 1:end]) + "\n"


def check(code: str, engine: str, standalone: bool, folder: Path | None = None) -> tuple[bool, str]:
    """Compiles CODE (made into a standalone document if it is not one). (ok, the first error)."""
    from . import programs, searchpath

    # (también las carpetas de TeX Live que el PATH no tenga, y la ruta fijada en la configuración)
    searchpath.add(searchpath.known() + searchpath.saved())
    program = programs.find(engine) if engine in programs.PROGRAMS else shutil.which(engine)
    if not program:
        return False, programs.missing(engine) if engine in programs.PROGRAMS else f"{engine} is not installed"
    if not standalone:
        # (las bibliotecas que el código pueda usar)
        libs = "\\usetikzlibrary{arrows.meta,bending}\n"
        code = f"\\documentclass[tikz,border=1pt]{{standalone}}\n{libs}\\begin{{document}}\n{code}\\end{{document}}\n"
    with tempfile.TemporaryDirectory(prefix="py-svg2tikz-") as tmp:
        (Path(tmp) / "check.tex").write_text(code, encoding="utf-8")
        try:
            import os

            # Las imágenes se buscan también en la carpeta del .tex
            env = dict(os.environ)
            if folder is not None:
                env["TEXINPUTS"] = f"{Path(folder).resolve()}{os.pathsep}{env.get('TEXINPUTS', '')}"
            done = subprocess.run([program, "-interaction=nonstopmode", "-halt-on-error", "check.tex"], cwd=tmp,
                                  capture_output=True, text=True, errors="replace", timeout=300, env=env)
        except subprocess.TimeoutExpired:
            return False, f"{engine} took too long"
        if done.returncode == 0 and (Path(tmp) / "check.pdf").is_file():
            return True, ""
        log = done.stdout.splitlines()
        errors = [i for i, line in enumerate(log) if line.startswith("!")]
        if errors:
            i = errors[0]
            return False, "\n".join(log[i:i + 4])
        return False, "\n".join(log[-5:])


def copy_to_clipboard(text: str) -> bool:
    for command in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"],
                    ["pbcopy"], ["clip"]):
        if shutil.which(command[0]):
            try:
                subprocess.run(command, input=text, text=True, check=True, timeout=10)
                return True
            except (OSError, subprocess.SubprocessError):
                continue
    return False


def targets(args) -> list[Path | None]:
    """Where each input goes: -o, -d, beside each SVG (if there are several) or standard output (None).

    With -d, inputs of the same name (icons of several sizes, say) would overwrite each other: those get the
    folders they come from in their names (16x16_apps_edit.tex).
    """
    names = args.inputs
    if args.output and args.output != "-":
        return [Path(args.output)]
    if args.output_dir:
        stems = [Path(n).stem if n != "-" else "stdin" for n in names]
        counts: dict[str, int] = {}
        for stem in stems:
            counts[stem] = counts.get(stem, 0) + 1
        clash = [n for n, stem in zip(names, stems) if counts[stem] > 1 and n != "-"]
        common = Path(_common_parent(clash)) if clash else None
        out = []
        for n, stem in zip(names, stems):
            if counts[stem] > 1 and n != "-":
                rel = Path(n).absolute().relative_to(common).with_suffix("")
                stem = "_".join(rel.parts)
            out.append(Path(args.output_dir) / f"{stem}.tex")
        return out
    if len(names) > 1:
        return [Path(n).with_suffix(".tex") if n != "-" else None for n in names]
    return [None]


def _common_parent(paths: list[str]) -> str:
    import os

    return os.path.commonpath([str(Path(p).absolute().parent) for p in paths])


def convert_one(name: str, target: Path | None, args, options: Options, data: bytes | None = None):
    """Converts one input: (code for standard output or "", messages for standard error, exit status)."""
    messages: list[str] = []
    stem = target.stem if target else (Path(name).stem if name != "-" else "svg2tikz")
    tex_dir = target.parent if target else Path.cwd()
    folder = Path(options.image_dir) if options.image_dir else tex_dir
    writer = ImageWriter(folder, stem, tex_dir) if options.images == "include" else None
    try:
        if data is None:
            data = read_file(name)
        notes: list[str] = []
        code, warnings = convert(data, options, None if name == "-" else name, writer, notes)
    except (OSError, SVGError) as e:
        return "", [f"py-svg2tikz: {name}: {e}"], 1
    if args.code_only:
        code = code_only(code)
    if not args.quiet:
        messages += [f"py-svg2tikz: {name}: warning: {w}" for w in warnings]
        messages += [f"py-svg2tikz: {name}: {n}" for n in notes]
    status = 0
    out = ""
    if target:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(code, encoding="utf-8")
        if len(args.inputs) > 1 and not args.quiet:
            messages.append(f"{name} -> {target}")
    else:
        out = code
    if args.check:
        if args.code_only:
            messages.append("py-svg2tikz: --check needs the tikzpicture: left out with --code-only")
        else:
            ok, error = check(code, args.check, options.standalone, tex_dir)
            messages.append(f"py-svg2tikz: {name}: {args.check}: {'OK' if ok else 'FAILED'}")
            if not ok:
                messages.append(error)
                status = 3
    if args.clipboard and not copy_to_clipboard(code):
        messages.append("py-svg2tikz: no clipboard tool found (wl-copy, xclip, xsel, pbcopy)")
    return out, messages, status


def manage(args, settings) -> int | None:
    """The options that manage settings and presets. An exit status when there is nothing to convert after
    them, None to go on converting."""
    managing = args.list_presets or args.delete_preset or args.reset_defaults or args.save_preset
    try:
        if args.reset_defaults:
            forgot = settings.reset_defaults()
            print("py-svg2tikz: " + ("the saved defaults are forgotten" if forgot else "there were no saved defaults"),
                  file=sys.stderr)
        if args.delete_preset:
            gone = settings.delete_preset(args.delete_preset)
            print(f"py-svg2tikz: deleted {gone}", file=sys.stderr)
        if args.save_preset:
            target = settings.save_preset(args.save_preset, effective(args))
            print(f"py-svg2tikz: saved {target}", file=sys.stderr)
        if args.list_presets:
            for name, (path, builtin) in settings.presets().items():
                where = "built in" if builtin else str(path)
                about = settings.preset_description(path)
                print(f"{name}\t({where}){chr(9) + about if about else ''}")
    except (OSError, ValueError) as e:
        print(f"py-svg2tikz: {e}", file=sys.stderr)
        return 2
    if not args.inputs:
        if managing:
            return 0
        print("py-svg2tikz: no SVG given (py-svg2tikz --help)", file=sys.stderr)
        return 2
    return None


def effective(args) -> dict:
    """The options in effect that differ from the usual values, by their long names (for a preset)."""
    pristine = parser()
    out = {}
    for action in pristine._actions:
        if action.dest in NOT_IN_PRESET or not action.option_strings:
            continue
        value = getattr(args, action.dest, None)
        if value == action.default or value is None:
            continue
        name = next((o for o in action.option_strings if o.startswith("--")), action.option_strings[0]).lstrip("-")
        if action.dest == "precision":
            value = "auto" if value is None else value
        out[name] = list(value) if isinstance(value, list) else value
    return out


def _worker(job):
    return convert_one(*job)


def wants_svg(argv: list[str]) -> bool:
    """Whether ARGV asks for TikZ to SVG: --to-svg, or LaTeX files as inputs and no SVG among them (an .svg after
    -o is the output)."""
    if "--to-svg" in argv:
        return True
    inputs = []
    for prev, a in zip([""] + argv, argv):
        if a.startswith("-") or prev in ("-o", "--output", "-d", "--output-dir"):
            continue
        inputs.append(a.lower())
    return bool(inputs) and any(a.endswith((".tex", ".tikz")) for a in inputs) and not any(
        a.endswith((".svg", ".svgz")) for a in inputs)


def main(argv=None) -> int:
    import os

    from . import settings

    argv = list(sys.argv[1:] if argv is None else argv)
    # Al revés, de TikZ a SVG: con “tikz2svg” delante, o si todas las entradas son de LaTeX
    if argv[:1] == ["tikz2svg"]:
        from . import tikz2svg

        return tikz2svg.main(argv[1:])
    if wants_svg(argv):
        from . import tikz2svg

        return tikz2svg.main([a for a in argv if a != "--to-svg"])
    p = parser()
    # Primero los valores por omisión: los de los conjuntos pedidos, uno tras otro, o si no los guardados
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--config")
    pre.add_argument("--no-config", action="store_true")
    pre.add_argument("--preset", action="append", default=[])
    known, _ = pre.parse_known_args(argv)
    try:
        if known.preset:
            for name in known.preset:
                p.set_defaults(**load_config(p, settings.preset_path(name)))
        elif not known.no_config:
            path = Path(known.config).expanduser() if known.config else config_path()
            if known.config or path.is_file():
                p.set_defaults(**load_config(p, path))
    except ValueError as e:
        print(f"py-svg2tikz: {e}", file=sys.stderr)
        return 2
    args = p.parse_args(argv)
    done = manage(args, settings)
    if done is not None:
        return done
    try:
        options = options_from(args)
        options.validate()
    except ValueError as e:
        print(f"py-svg2tikz: {e}", file=sys.stderr)
        return 2
    if args.output and len(args.inputs) > 1:
        print("py-svg2tikz: -o takes one input; use -d for several", file=sys.stderr)
        return 2
    if args.inputs.count("-") > 1:
        print("py-svg2tikz: standard input can be read only once", file=sys.stderr)
        return 2
    jobs = []
    for name, target in zip(args.inputs, targets(args)):
        data = sys.stdin.buffer.read() if name == "-" else None
        jobs.append((name, target, args, options, data))
    workers = args.jobs if args.jobs > 0 else (os.cpu_count() or 1)
    workers = min(workers, len(jobs))
    if workers > 1:
        # Varios archivos a la vez, cada uno en un proceso propio; los mensajes salen en el orden de la entrada
        from concurrent.futures import ProcessPoolExecutor

        with ProcessPoolExecutor(workers) as pool:
            results = pool.map(_worker, jobs, chunksize=max(1, len(jobs) // (workers * 8)))
            return report(results)
    return report(map(_worker, jobs))


def report(results) -> int:
    status = 0
    for out, messages, st in results:
        if out:
            sys.stdout.write(out)
        for m in messages:
            print(m, file=sys.stderr)
        status = max(status, st)
    return status
