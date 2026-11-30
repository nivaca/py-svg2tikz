"""py-svg2tikz: convierte dibujos SVG en código de TikZ para LaTeX.

La función convert() hace la conversión entera: lee el SVG (document.py), lo pasa al modelo intermedio y lo escribe
como TikZ (tikz.py). La línea de órdenes está en cli.py.
"""

__version__ = "0.1.0"


def convert(data: bytes, options=None, source: str | None = None, image_writer=None):
    """(TikZ code, warnings) for the SVG document in DATA."""
    from .document import Reader, parse_svg
    from .options import Options
    from .tikz import write

    options = options or Options()
    root = parse_svg(data)
    drawing = Reader(root, options, source, image_writer).read()
    from pathlib import Path

    code = write(drawing, options, Path(source).name if source else None)
    return code, drawing.warnings
