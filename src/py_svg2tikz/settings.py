"""El archivo de configuración (config.toml), que comparten la línea de órdenes y la ventana.

Sus claves de primer nivel son los nombres largos de las opciones de la línea de órdenes (unit = "mm",
no-comments = true); la tabla [gui] guarda lo que es solo de la ventana (la lengua, el motor de LaTeX, la
carpeta y los archivos recientes). La línea de órdenes no lee [gui]; la ventana lee y escribe las dos partes.
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path


def path() -> Path:
    """~/.config/py-svg2tikz/config.toml, or under $XDG_CONFIG_HOME."""
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "py-svg2tikz" / "config.toml"


def read(where: Path | None = None) -> dict:
    """The whole file as a dict ({} if it isn't there or can't be read)."""
    try:
        return tomllib.loads((where or path()).read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def gui(where: Path | None = None) -> dict:
    """The [gui] table."""
    table = read(where).get("gui", {})
    return table if isinstance(table, dict) else {}


def _value(v) -> str:
    """A TOML value: text, number, boolean or list of texts."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_value(x) for x in v) + "]"
    s = str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{s}"'


def write(options: dict, gui_table: dict, where: Path | None = None) -> Path:
    """Writes OPTIONS (long option names: values) and the [gui] table, replacing the file."""
    target = where or path()
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# The settings of py-svg2tikz: the long names of the command line's options as keys,",
             "# and [gui] for the window. Delete this file to use the usual values.", ""]
    lines += [f"{k} = {_value(v)}" for k, v in options.items() if v is not None]
    if gui_table:
        lines += ["", "[gui]"] + [f"{k} = {_value(v)}" for k, v in gui_table.items() if v is not None]
    tmp = target.with_suffix(".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    tmp.replace(target)
    return target
