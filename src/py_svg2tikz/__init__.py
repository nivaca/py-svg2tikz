"""py-svg2tikz: convierte dibujos SVG en código de TikZ para LaTeX.

La función convert() hace la conversión entera: lee el SVG (document.py), lo pasa al modelo intermedio y lo escribe
como TikZ (tikz.py). La línea de comandos está en cli.py.
"""

__version__ = "0.5.2"

__all__ = ["Options", "convert", "convert_file", "__version__"]


def __getattr__(name):
    # Options, sin cargar todo el paquete al importarlo
    if name == "Options":
        from .options import Options

        return Options
    raise AttributeError(name)


def convert(data: bytes, options=None, source: str | None = None, image_writer=None, notes: list | None = None):
    """(TikZ code, warnings) for the SVG document in DATA. NOTES, if given, receives what was done that is not a
    warning (the summary of --simplify)."""
    from .document import Reader, parse_svg
    from .options import Options
    from .tikz import write

    options = (options or Options()).validate()
    root = parse_svg(data)
    drawing = Reader(root, options, source, image_writer).read()
    from pathlib import Path

    code = write(drawing, options, Path(source).name if source else None)
    if notes is not None:
        notes.extend(drawing.notes)
    return code, drawing.warnings


def convert_file(path, options=None, output=None, **settings):
    """Converts the SVG (or SVGZ) at PATH: (TikZ code, warnings). Writes it to OUTPUT too, if given.

    SETTINGS are fields of Options (convert_file("a.svg", unit="mm", simplify="medium")); embedded images are
    written beside OUTPUT, or beside the SVG when there is no OUTPUT.
    """
    import dataclasses
    from pathlib import Path

    from .cli import ImageWriter
    from .document import read_file
    from .options import Options

    options = dataclasses.replace(options or Options(), **settings)
    path = Path(path)
    target = Path(output) if output else None
    folder = target.parent if target else path.parent
    stem = target.stem if target else path.stem
    writer = ImageWriter(Path(options.image_dir) if options.image_dir else folder, stem, folder)
    code, warnings = convert(read_file(path), options, str(path), writer)
    if target:
        target.write_text(code, encoding="utf-8")
    return code, warnings
