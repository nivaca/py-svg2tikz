"""La línea de órdenes de py-svg2tikz.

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


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="py-svg2tikz", description=DESCRIPTION, epilog=EPILOG,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("inputs", nargs="+", metavar="SVG", help="SVG or SVGZ files ('-' reads standard input)")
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
    out.add_argument("-q", "--quiet", action="store_true", help="don't show warnings")

    geo = p.add_argument_group("size and coordinates")
    geo.add_argument("-u", "--unit", choices=UNITS, default="cm", help="unit of the coordinates (default cm)")
    geo.add_argument("-p", "--precision", type=int, default=3, metavar="N",
                     help="decimals of the coordinates (default 3)")
    geo.add_argument("--scale", type=float, default=1.0, help="scale factor (default 1: the SVG's own size)")
    geo.add_argument("--width", metavar="LENGTH", help="scale to this width (e.g. 8cm, 50mm, 3in)")
    geo.add_argument("--height", metavar="LENGTH", help="scale to this height (with --width: fit in both)")
    geo.add_argument("--origin", choices=("canvas", "drawing", "center", "svg"), default="canvas",
                     help="where (0,0) is: the canvas' lower left corner (default), the drawing's lower left "
                          "corner, the canvas' centre, or the SVG's origin")
    geo.add_argument("--bbox", choices=("drawing", "canvas", "clip"), default="drawing",
                     help="size of the picture: what is drawn (default), the whole SVG canvas, or the canvas "
                          "with what lies outside it clipped")
    geo.add_argument("--no-scale-lines", action="store_true",
                     help="keep line widths as in the SVG when scaling (--scale, --width, --height)")
    geo.add_argument("--no-scale-text", action="store_true", help="keep font sizes as in the SVG when scaling")
    geo.add_argument("--id", metavar="ID", help="convert only the element with this id (and what it holds)")

    sh = p.add_argument_group("shapes and styles")
    sh.add_argument("--simplify", choices=tuple(LEVELS), default="none",
                    help="simplify paths: fewer points and curves, within a tolerance that grows with the "
                         "level (default none: exact)")
    sh.add_argument("--no-shapes", action="store_true",
                    help="don't recognise rectangles, circles and ellipses: plain paths")
    sh.add_argument("--tolerance", type=float, default=1e-3,
                    help="relative tolerance of shape recognition (default 0.001)")
    sh.add_argument("--no-styles", action="store_true", help="don't turn repeated options into named styles")
    sh.add_argument("--style-threshold", type=int, default=3, metavar="N",
                    help="uses that make a named style (default 3)")
    sh.add_argument("--no-hoist", action="store_true",
                    help="don't move the most common line width, cap, join and font to the picture")
    sh.add_argument("--colors", choices=("smart", "inline"), default="smart",
                    help="smart: xcolor names and \\definecolor (default); inline: rgb values in the options")
    sh.add_argument("--gradients", choices=("shade", "flat", "ignore"), default="shade",
                    help="gradients as PGF shadings (default), as one colour, or left out")
    sh.add_argument("--markers", choices=("arrows", "ignore"), default="arrows",
                    help="markers as arrows.meta tips (default) or left out")
    sh.add_argument("--no-pics", action="store_true", help="repeat what <use> repeats instead of making pics")

    tx = p.add_argument_group("text")
    tx.add_argument("--text", choices=("node", "path", "ignore"), default="node",
                    help="text as TikZ nodes (default), as outlines (needs fontTools), or left out")
    tx.add_argument("--texmode", choices=("math", "escape", "raw"), default="math",
                    help="math: escape LaTeX's special characters but keep $...$ (default); escape: escape "
                         "everything; raw: the text is LaTeX already")
    tx.add_argument("--texmode-attribute", metavar="NAME",
                    help="an attribute (e.g. data-texmode) that sets the text mode of an element and what it "
                         "holds")
    tx.add_argument("--subsup", choices=("text", "math"), default="text",
                    help="superscripts and subscripts as \\textsuperscript (default) or $^{...}$")
    tx.add_argument("--font-size", choices=("exact", "latex", "none"), default="exact",
                    help="exact: \\fontsize (default); latex: the nearest size command (\\small, \\large...); "
                         "none: the document's size")
    tx.add_argument("--no-font-family", action="store_true",
                    help="don't map font families to \\rmfamily, \\sffamily, \\ttfamily")

    im = p.add_argument_group("images")
    im.add_argument("--images", choices=("include", "ignore"), default="include",
                    help="raster images as \\includegraphics (default) or left out")
    im.add_argument("--image-dir", metavar="DIR",
                    help="where to write embedded images (default: beside the output file)")
    return p


def options_from(args) -> Options:
    o = Options(
        unit=args.unit, precision=max(0, args.precision), scale=args.scale, origin=args.origin, bbox=args.bbox,
        simplify=args.simplify, shapes=not args.no_shapes, styles=not args.no_styles,
        style_threshold=max(2, args.style_threshold), hoist=not args.no_hoist, text=args.text,
        text_mode=args.texmode, text_mode_attribute=args.texmode_attribute, subsup=args.subsup,
        font_size=args.font_size, fonts="none" if args.no_font_family else "map", gradients=args.gradients,
        markers=args.markers, images=args.images, image_dir=args.image_dir, pics=not args.no_pics,
        comments=not args.no_comments, colors=args.colors, scale_lines=not args.no_scale_lines,
        scale_text=not args.no_scale_text, only_id=args.id, tolerance=args.tolerance,
        standalone=args.standalone, header=not args.no_header, wrap=max(0, args.wrap),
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
    """Compiles CODE (made into a standalone document if it isn't one). (ok, the first error)."""
    if not shutil.which(engine):
        return False, f"{engine} is not installed"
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
            done = subprocess.run([engine, "-interaction=nonstopmode", "-halt-on-error", "check.tex"], cwd=tmp,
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


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    try:
        options = options_from(args)
    except ValueError as e:
        print(f"py-svg2tikz: {e}", file=sys.stderr)
        return 2
    if args.output and len(args.inputs) > 1:
        print("py-svg2tikz: -o takes one input; use -d for several", file=sys.stderr)
        return 2
    status = 0
    for name in args.inputs:
        # A dónde va: -o, -d, junto al SVG (si son varios) o la salida estándar
        if args.output and args.output != "-":
            target = Path(args.output)
        elif args.output_dir:
            target = Path(args.output_dir) / f"{Path(name).stem if name != '-' else 'stdin'}.tex"
        elif len(args.inputs) > 1 and name != "-":
            target = Path(name).with_suffix(".tex")
        else:
            target = None
        stem = target.stem if target else (Path(name).stem if name != "-" else "svg2tikz")
        tex_dir = target.parent if target else Path.cwd()
        folder = Path(options.image_dir) if options.image_dir else tex_dir
        writer = ImageWriter(folder, stem, tex_dir) if options.images == "include" else None
        try:
            data = sys.stdin.buffer.read() if name == "-" else read_file(name)
            code, warnings = convert(data, options, None if name == "-" else name, writer)
        except (OSError, SVGError) as e:
            print(f"py-svg2tikz: {name}: {e}", file=sys.stderr)
            status = 1
            continue
        if args.code_only:
            code = code_only(code)
        if not args.quiet:
            for w in warnings:
                print(f"py-svg2tikz: {name}: warning: {w}", file=sys.stderr)
        if target:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(code, encoding="utf-8")
            if len(args.inputs) > 1 and not args.quiet:
                print(f"{name} -> {target}", file=sys.stderr)
        else:
            sys.stdout.write(code)
        if args.clipboard and not copy_to_clipboard(code):
            print("py-svg2tikz: no clipboard tool found (wl-copy, xclip, xsel, pbcopy)", file=sys.stderr)
        if args.check:
            if args.code_only:
                print("py-svg2tikz: --check needs the tikzpicture: left out with --code-only", file=sys.stderr)
            else:
                ok, error = check(code, args.check, options.standalone, tex_dir)
                print(f"py-svg2tikz: {name}: {args.check}: {'OK' if ok else 'FAILED'}", file=sys.stderr)
                if not ok:
                    print(error, file=sys.stderr)
                    status = max(status, 3)
    return status
