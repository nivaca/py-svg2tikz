"""El archivo de configuración (config.toml), que comparten la línea de comandos y la ventana.

Sus claves de primer nivel son los nombres largos de las opciones de la línea de comandos (unit = "mm",
no-comments = true); la tabla [gui] guarda lo que es solo de la ventana (la lengua, el motor de LaTeX, la
carpeta y los archivos recientes). La línea de comandos no lee [gui]; la ventana lee y escribe las dos partes.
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
    """The whole file as a dict ({} if it is not there or cannot be read)."""
    try:
        return tomllib.loads((where or path()).read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return {}


TABLES = ("gui", "programs")  # tablas que no son opciones: la de la ventana y la de los programas de fuera


def table(name: str, where: Path | None = None) -> dict:
    """The table NAME ({} if there is none)."""
    value = read(where).get(name, {})
    return value if isinstance(value, dict) else {}


def write_table(name: str, values: dict, where: Path | None = None) -> Path:
    """Sets the table NAME (empty: removed), leaving the rest of the file as it is."""
    data = read(where)
    g = data.pop("gui", {}) if isinstance(data.get("gui"), dict) else {}
    if name == "gui":
        g = values
    else:
        data.pop(name, None)
        if values:
            data[name] = values
    return write(data, g, where)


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
    lines += [f"{k} = {_value(v)}" for k, v in options.items() if v is not None and not isinstance(v, dict)]
    if gui_table:
        lines += ["", "[gui]"] + [f"{k} = {_value(v)}" for k, v in gui_table.items() if v is not None]
    # (las demás tablas, como [programs], tal como están)
    for name, values in options.items():
        if isinstance(values, dict) and values:
            lines += ["", f"[{name}]"] + [f'"{k}" = {_value(v)}' for k, v in values.items() if v is not None]
    tmp = target.with_suffix(".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    tmp.replace(target)
    return target


# --------------------------------------------------------------------- valores propios y conjuntos de ajustes

def reset_defaults(where: Path | None = None) -> bool:
    """Forgets the saved defaults (the options at the top of the file), keeping the [gui] table. Whether there
    were any."""
    data = read(where)
    g = data.pop("gui", {}) if isinstance(data.get("gui"), dict) else {}
    # (las otras tablas, como [programs], tampoco son valores propios: se conservan)
    tables = {k: v for k, v in data.items() if isinstance(v, dict)}
    if not any(k not in tables for k in data):
        return False
    if g or tables:
        write(tables, g, where)
    else:
        (where or path()).unlink(missing_ok=True)
    return True


# Los conjuntos de ajustes (presets): archivos TOML como el de configuración, sin [gui]. Los del usuario están en
# ~/.config/py-svg2tikz/presets/; los que trae el programa, en la carpeta presets del paquete (no se cambian).
BUILTIN = Path(__file__).resolve().parent / "presets"
_NAME = __import__("re").compile(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}")


def presets_dir() -> Path:
    return path().parent / "presets"


def presets() -> dict[str, tuple[Path, bool]]:
    """{name: (file, built in)}, sorted by name; the user's preset goes before a built-in one of the same name."""
    found: dict[str, tuple[Path, bool]] = {}
    for folder, builtin in ((BUILTIN, True), (presets_dir(), False)):
        if folder.is_dir():
            for p in folder.glob("*.toml"):
                found[p.stem] = (p, builtin)
    return dict(sorted(found.items(), key=lambda kv: kv[0].lower()))


def preset_path(name: str) -> Path:
    """The file of a preset, by its name or as a path to a .toml file (raises ValueError if there is none)."""
    candidate = Path(name).expanduser()
    if name.endswith(".toml") or "/" in name:
        if candidate.is_file():
            return candidate
        raise ValueError(f"there is no preset file {name}")
    known = presets()
    if name not in known:
        raise ValueError(f"there is no preset called {name!r} (--list-presets shows them)")
    return known[name][0]


def check_name(name: str) -> str:
    name = name.strip()
    if not _NAME.fullmatch(name):
        raise ValueError("a preset's name has letters, digits, spaces, '.', '_' or '-' (at most 64)")
    return name


def save_preset(name: str, options: dict, comment: str = "") -> Path:
    """Writes the preset NAME (the user's) with OPTIONS, long option names as keys."""
    target = presets_dir() / f"{check_name(name)}.toml"
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# {comment}" if comment else "# A preset of py-svg2tikz: the options it sets, by their long names."]
    lines += [f"{k} = {_value(v)}" for k, v in options.items() if v is not None]
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def delete_preset(name: str) -> Path:
    """Deletes the user's preset NAME (built-in ones cannot be deleted; raises ValueError)."""
    known = presets()
    if name not in known:
        raise ValueError(f"there is no preset called {name!r}")
    p, builtin = known[name]
    if builtin:
        raise ValueError(f"{name!r} comes with the program and cannot be deleted")
    p.unlink()
    return p


def preset_description(p: Path) -> str:
    """The first comment line of a preset file, without its '#'."""
    try:
        first = p.read_text(encoding="utf-8").splitlines()[0]
    except (OSError, IndexError):
        return ""
    return first.lstrip("#").strip() if first.startswith("#") else ""
