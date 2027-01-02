"""La conversión al revés: de TikZ a SVG.

TikZ es un lenguaje de programación (macros, bucles, estilos, cálculos de coordenadas), y lo único que lo entiende
entero es TeX. Así que el código se compila con el controlador dvisvgm de PGF (dvilualatex, latex o xelatex, según el
motor elegido), y dvisvgm, de TeX Live, pasa el DVI a SVG: todo lo que TikZ puede dibujar sale bien, sombreados,
transparencias, patrones y matemáticas incluidos.

La entrada puede ser un documento entero, un tikzpicture suelto o solo órdenes de TikZ: lo que no es un documento se
envuelve en uno de la clase standalone, con las bibliotecas y los paquetes que el código nombra (también en
comentarios, como el “% Needs:” que escribe py-svg2tikz), más las de siempre y las pedidas. Cada dibujo de la entrada
da un SVG.

Las opciones se guardan como las de la otra dirección: valores propios en la tabla [tikz2svg] del archivo de
configuración, y conjuntos de ajustes en ~/.config/py-svg2tikz/presets/tikz2svg/ (los del programa, en
presets/tikz2svg del paquete).
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import asdict, dataclass, fields
from pathlib import Path

ENGINES = ("lualatex", "pdflatex", "xelatex")
# Cada motor, en su forma que escribe DVI (o XDV): la que dvisvgm lee
DVI_ENGINE = {"lualatex": ("dvilualatex", []), "pdflatex": ("latex", []), "xelatex": ("xelatex", ["-no-pdf"])}
# Bibliotecas que se cargan siempre (las que usa py-svg2tikz, y las más comunes)
LIBRARIES = ("arrows.meta", "bending", "fadings", "patterns", "patterns.meta", "decorations.text",
             "decorations.markings", "shadows", "shapes", "positioning", "calc")
TABLE = "tikz2svg"  # (la tabla de los valores propios en el archivo de configuración)
BUILTIN = Path(__file__).resolve().parent / "presets" / "tikz2svg"


class TikzError(Exception):
    """The code could not be made into SVG (LaTeX's error, or a program missing)."""


@dataclass
class ReverseOptions:
    engine: str = "lualatex"  # lualatex, pdflatex, xelatex
    text: str = "paths"  # paths (las letras como contornos: iguales en todas partes) o fonts (letras incrustadas)
    border: float = 1.0  # pt alrededor del dibujo
    zoom: float = 1.0
    precision: int = 0  # decimales de las coordenadas (0: los que dvisvgm elija)
    optimize: bool = True  # el SVG más corto que dvisvgm sabe hacer
    libraries: str = ""  # bibliotecas de TikZ además de las de siempre, separadas por comas
    preamble: str = ""  # líneas de preámbulo además (\usepackage...)
    title: str = ""  # el <title> del SVG

    def validate(self) -> ReverseOptions:
        if self.engine not in ENGINES:
            raise ValueError(f"engine must be one of {', '.join(ENGINES)}, not {self.engine!r}")
        if self.text not in ("paths", "fonts"):
            raise ValueError(f"text must be paths or fonts, not {self.text!r}")
        if not self.border >= 0:
            raise ValueError("border must be 0 or more")
        if not self.zoom > 0:
            raise ValueError("zoom must be greater than 0")
        if not (isinstance(self.precision, int) and 0 <= self.precision <= 6):
            raise ValueError("precision must be from 0 (automatic) to 6")
        return self


# --------------------------------------------------------------------- el documento

def _named(code: str, command: str) -> list[str]:
    """The arguments of every \\COMMAND{...} in CODE (in comments too), split at commas."""
    out = []
    for m in re.finditer(rf"\\{command}(?:\[[^\]]*\])?\{{([^}}]*)\}}", code):
        out += [x.strip() for x in m.group(1).split(",") if x.strip()]
    return out


def document(code: str, o: ReverseOptions) -> str:
    """A document that LaTeX compiles to DVI with PGF's dvisvgm driver, for CODE."""
    driver = "\\def\\pgfsysdriver{pgfsys-dvisvgm.def}\n"
    if "\\documentclass" in code:
        # (un documento entero: el controlador antes de todo, para que TikZ lo tome al cargarse)
        return driver + code
    libraries = list(dict.fromkeys(list(LIBRARIES) + _named(code, "usetikzlibrary")
                                   + [x.strip() for x in o.libraries.split(",") if x.strip()]))
    packages = [p for p in dict.fromkeys(_named(code, "usepackage")) if p not in ("tikz", "pgf")]
    # Lo que no es preámbulo: sin las líneas \usepackage y \usetikzlibrary (ya están arriba)
    body = "\n".join(line for line in code.splitlines()
                     if not re.match(r"\s*\\(usepackage|usetikzlibrary)\b", line))
    if "\\begin{tikzpicture}" not in body and not re.search(r"\\tikz\b", body):
        body = "\\begin{tikzpicture}\n" + body + "\n\\end{tikzpicture}"
    lines = [f"\\documentclass[tikz,dvisvgm,border={o.border:g}pt]{{standalone}}"]
    lines += [f"\\usepackage{{{p}}}" for p in packages]
    lines.append(f"\\usetikzlibrary{{{','.join(libraries)}}}")
    if o.preamble.strip():
        lines.append(o.preamble.strip())
    lines += ["\\begin{document}", body, "\\end{document}", ""]
    return driver + "\n".join(lines)


# --------------------------------------------------------------------- los programas

def _engine(o: ReverseOptions) -> tuple[str, list[str]]:
    """The command that makes the DVI for the engine chosen: beside the engine the configuration names (the same
    TeX Live), or in the PATH."""
    from . import programs, searchpath

    searchpath.add(searchpath.known() + searchpath.saved())
    name, extra = DVI_ENGINE[o.engine]
    found = programs.find(o.engine)
    if found:
        sibling = Path(found).parent / name
        if sibling.is_file():
            return str(sibling), extra
    hit = shutil.which(name)
    if not hit:
        raise TikzError(programs.missing(o.engine))
    return hit, extra


def _dvisvgm() -> str:
    from . import programs

    found = programs.find("dvisvgm")
    if not found:
        raise TikzError(programs.missing("dvisvgm"))
    return found


def available(o: ReverseOptions | None = None) -> bool:
    try:
        _engine(o or ReverseOptions())
        _dvisvgm()
        return True
    except TikzError:
        return False


def _latex_error(log: str) -> str:
    lines = log.splitlines()
    errors = [i for i, line in enumerate(lines) if line.startswith("!")]
    if errors:
        i = errors[0]
        return "\n".join(lines[i:i + 4]).strip()
    return "\n".join(lines[-6:]).strip()


def convert(code: str, options: ReverseOptions | None = None, folder: Path | None = None) -> list[str]:
    """The SVG of each picture of CODE (TikZ, or a document with TikZ). FOLDER: where \\input and images are
    looked for (the input's folder). Raises TikzError."""
    o = (options or ReverseOptions()).validate()
    latex, extra = _engine(o)
    dvisvgm = _dvisvgm()
    with tempfile.TemporaryDirectory(prefix="py-tikz2svg-") as tmp:
        work = Path(tmp)
        (work / "doc.tex").write_text(document(code, o), encoding="utf-8")
        env = dict(os.environ)
        if folder is not None:
            env["TEXINPUTS"] = f"{Path(folder).resolve()}{os.pathsep}{env.get('TEXINPUTS', '')}"
        try:
            done = subprocess.run([latex, *extra, "-interaction=nonstopmode", "-halt-on-error", "doc.tex"],
                                  cwd=work, capture_output=True, text=True, errors="replace", timeout=300, env=env)
        except subprocess.TimeoutExpired:
            raise TikzError(f"{Path(latex).name} took too long") from None
        dvi = next((work / f"doc.{x}" for x in ("dvi", "xdv") if (work / f"doc.{x}").is_file()), None)
        if done.returncode != 0 or dvi is None:
            raise TikzError(_latex_error(done.stdout))
        args = [dvisvgm, "--page=1-", "--exact-bbox", f"--bbox={o.border:g}pt", f"--zoom={o.zoom:g}",
                "--output=pic-%p.svg"]
        args.append("--no-fonts" if o.text == "paths" else "--font-format=woff2")
        if o.precision:
            args.append(f"--precision={o.precision}")
        if o.optimize:
            args.append("--optimize")
        try:
            made = subprocess.run(args + [dvi.name], cwd=work, capture_output=True, text=True, errors="replace",
                                  timeout=300)
        except subprocess.TimeoutExpired:
            raise TikzError("dvisvgm took too long") from None
        pages = sorted(work.glob("pic-*.svg"), key=lambda p: int(re.sub(r"\D", "", p.stem) or 0))
        if made.returncode != 0 or not pages:
            raise TikzError("dvisvgm: " + (made.stderr.strip().splitlines() or ["it made no SVG"])[-1])
        return [tidy(p.read_text(encoding="utf-8"), o) for p in pages]


def tidy(svg: str, o: ReverseOptions) -> str:
    """dvisvgm's SVG with a title, if one is given, and without the comment that names the generator."""
    svg = re.sub(r"<!--\s*This file was generated by dvisvgm[^>]*-->\s*", "", svg)
    if o.title:
        from xml.sax.saxutils import escape

        svg = re.sub(r"(<svg\b[^>]*>)", lambda m: m.group(1) + f"\n<title>{escape(o.title)}</title>", svg, count=1)
    return svg


def convert_file(path: Path, options: ReverseOptions | None = None) -> list[str]:
    path = Path(path)
    return convert(path.read_text(encoding="utf-8"), options, path.parent)


# --------------------------------------------------------------------- valores propios y conjuntos

def _value_ok(f, value) -> bool:
    kind = type(getattr(ReverseOptions(), f))
    if kind is bool:
        return isinstance(value, bool)
    if kind is float:
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind is int:
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, str)


def from_table(data: dict, base: ReverseOptions | None = None, where: str = "") -> ReverseOptions:
    """BASE with the values of DATA (keys as the options' names, - or _); raises ValueError for a wrong one."""
    o = ReverseOptions(**asdict(base or ReverseOptions()))
    names = {f.name for f in fields(ReverseOptions)}
    for key, value in data.items():
        name = key.replace("-", "_")
        if name not in names:
            raise ValueError(f"{where}unknown option {key!r}")
        if not _value_ok(name, value):
            raise ValueError(f"{where}a wrong value for {key!r}: {value!r}")
        setattr(o, name, float(value) if isinstance(getattr(o, name), float) else value)
    return o.validate()


def to_table(o: ReverseOptions) -> dict:
    """What differs from the usual values, for a file."""
    base = ReverseOptions()
    return {f.name.replace("_", "-"): getattr(o, f.name) for f in fields(o)
            if getattr(o, f.name) != getattr(base, f.name)}


def defaults(where: Path | None = None) -> ReverseOptions:
    """The saved defaults (the [tikz2svg] table), or the usual values."""
    from .settings import table

    try:
        return from_table(table(TABLE, where))
    except ValueError:
        return ReverseOptions()


def save_defaults(o: ReverseOptions, where: Path | None = None) -> Path:
    from .settings import write_table

    return write_table(TABLE, to_table(o), where)


def presets_dir() -> Path:
    from .settings import presets_dir as base

    return base() / "tikz2svg"


def presets() -> dict[str, tuple[Path, bool]]:
    """{name: (file, built in)}, sorted; the user's goes before a built-in one of the same name."""
    found: dict[str, tuple[Path, bool]] = {}
    for folder, builtin in ((BUILTIN, True), (presets_dir(), False)):
        if folder.is_dir():
            for p in folder.glob("*.toml"):
                found[p.stem] = (p, builtin)
    return dict(sorted(found.items(), key=lambda kv: kv[0].lower()))


def load_preset(name: str, base: ReverseOptions | None = None) -> ReverseOptions:
    known = presets()
    p = Path(name).expanduser()
    if not (name.endswith(".toml") and p.is_file()):
        if name not in known:
            raise ValueError(f"there is no TikZ-to-SVG preset called {name!r} (--list-presets shows them)")
        p = known[name][0]
    try:
        data = tomllib.loads(p.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise ValueError(f"{p}: {e}") from None
    return from_table(data, base, f"{p}: ")


def save_preset(name: str, o: ReverseOptions, comment: str = "") -> Path:
    from .settings import _value, check_name

    target = presets_dir() / f"{check_name(name)}.toml"
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# {comment}" if comment else "# A TikZ-to-SVG preset of py-svg2tikz: the options it sets."]
    lines += [f"{k} = {_value(v)}" for k, v in to_table(o).items()]
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def delete_preset(name: str) -> Path:
    known = presets()
    if name not in known:
        raise ValueError(f"there is no TikZ-to-SVG preset called {name!r}")
    p, builtin = known[name]
    if builtin:
        raise ValueError(f"{name!r} comes with the program and cannot be deleted")
    p.unlink()
    return p


# --------------------------------------------------------------------- la línea de comandos

def parser() -> argparse.ArgumentParser:
    from . import __version__

    p = argparse.ArgumentParser(
        prog="py-tikz2svg",
        description="TikZ code (a whole document, a tikzpicture, or just TikZ commands) made into SVG: compiled by "
                    "LaTeX with PGF's dvisvgm driver, and written as SVG by dvisvgm. Each picture gives an SVG.",
        epilog="Also: py-svg2tikz tikz2svg ..., or py-svg2tikz with .tex or .tikz files.")
    p.add_argument("inputs", nargs="*", metavar="FILE", help="TikZ or LaTeX files (.tex, .tikz); - reads stdin")
    p.add_argument("-o", "--output", metavar="FILE", help="the SVG (with several pictures, NAME-1.svg, NAME-2.svg...)")
    p.add_argument("-d", "--output-dir", metavar="DIR", help="write each SVG there, named after its input")
    p.add_argument("--engine", choices=ENGINES, help="the LaTeX engine (default lualatex)")
    p.add_argument("--text", choices=("paths", "fonts"),
                   help="letters as outlines, the same everywhere (default), or as embedded fonts (selectable text)")
    p.add_argument("--border", type=float, metavar="PT", help="room around the drawing, in points (default 1)")
    p.add_argument("--zoom", type=float, help="scale of the SVG (default 1)")
    p.add_argument("--precision", type=int, metavar="N", help="decimals of the coordinates (0: automatic)")
    p.add_argument("--no-optimize", dest="optimize", action="store_false", default=None,
                   help="do not make the SVG shorter")
    p.add_argument("--libraries", metavar="LIST", help="TikZ libraries to load besides the usual ones")
    p.add_argument("--preamble", metavar="FILE", help="a file of preamble lines (\\usepackage...) to add")
    p.add_argument("--title", help="the SVG's title")
    p.add_argument("--preset", action="append", default=[], metavar="NAME", help="use a TikZ-to-SVG preset")
    p.add_argument("--save-preset", metavar="NAME", help="save these options as a preset")
    p.add_argument("--list-presets", action="store_true", help="list the TikZ-to-SVG presets")
    p.add_argument("--delete-preset", metavar="NAME", help="delete one of your presets")
    p.add_argument("--save-defaults", action="store_true", help="keep these options as the defaults")
    p.add_argument("--no-config", action="store_true", help="ignore the saved defaults")
    p.add_argument("-q", "--quiet", action="store_true", help="say nothing but errors")
    p.add_argument("-V", "--version", action="version", version=f"py-tikz2svg (py-svg2tikz {__version__})")
    return p


def options_from(args) -> ReverseOptions:
    o = ReverseOptions() if args.no_config else defaults()
    for name in args.preset:
        o = load_preset(name, o)
    for f in fields(ReverseOptions):
        value = getattr(args, f.name, None)
        if f.name == "preamble":
            continue
        if value is not None:
            setattr(o, f.name, value)
    if args.preamble:
        o.preamble = Path(args.preamble).expanduser().read_text(encoding="utf-8")
    return o.validate()


def main(argv=None) -> int:
    args = parser().parse_args(sys.argv[1:] if argv is None else argv)

    def say(text: str):
        if not args.quiet:
            print(text, file=sys.stderr)

    try:
        if args.list_presets:
            for name, (p, builtin) in presets().items():
                from .settings import preset_description

                print(f"{name}{' (built in)' if builtin else ''}: {preset_description(p)}")
            return 0
        if args.delete_preset:
            say(f"Deleted {delete_preset(args.delete_preset)}")
            return 0
        o = options_from(args)
        if args.save_preset:
            say(f"Wrote {save_preset(args.save_preset, o)}")
        if args.save_defaults:
            say(f"Wrote {save_defaults(o)}")
    except (ValueError, OSError) as e:
        print(f"py-tikz2svg: {e}", file=sys.stderr)
        return 2
    if not args.inputs:
        if args.save_preset or args.save_defaults:
            return 0
        parser().print_usage(sys.stderr)
        return 2
    if args.output and len(args.inputs) > 1:
        print("py-tikz2svg: -o takes one input; use -d for several", file=sys.stderr)
        return 2
    status = 0
    for name in args.inputs:
        try:
            if name == "-":
                svgs = convert(sys.stdin.read(), o, Path.cwd())
            else:
                svgs = convert_file(Path(name), o)
        except (TikzError, OSError, ValueError) as e:
            print(f"py-tikz2svg: {name}: {e}", file=sys.stderr)
            status = 1
            continue
        if args.output or args.output_dir:
            if args.output:
                target = Path(args.output)
            else:
                stem = "stdin" if name == "-" else Path(name).stem
                target = Path(args.output_dir) / f"{stem}.svg"
            target.parent.mkdir(parents=True, exist_ok=True)
            targets = [target] if len(svgs) == 1 else [target.with_name(f"{target.stem}-{i}.svg")
                                                         for i in range(1, len(svgs) + 1)]
            for t, svg in zip(targets, svgs):
                t.write_text(svg, encoding="utf-8")
                say(f"Wrote {t}")
        else:
            sys.stdout.write("\n".join(svgs))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
