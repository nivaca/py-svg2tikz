"""La lengua de la ventana: menús, botones, rótulos y mensajes.

La ventana está escrita en inglés. Otra lengua tiene un archivo en la carpeta ``locale`` del paquete,
``locale/CÓDIGO.xml``:

    <interface code="es" name="Spanish" native="Español">
      <text>
        <en>Wrote {path}</en>
        <tr>Escrito {path}</tr>
      </text>
      ...
    </interface>

Un texto se busca por su inglés, con los espacios hechos simples (así puede ocupar varias líneas); la traducción se
muestra como está. Un texto puede tener partes con nombre, como ``{path}``, que tr() llena; la traducción tiene las
mismas partes. Lo que el archivo no traduce se muestra en inglés.

La lengua es el ajuste ``interface`` de la tabla ``[gui]`` del archivo de configuración (settings.py); si no está,
la del sistema, si hay archivo para ella. (Viene del de py-redact.)
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

REFERENCE = "en"
FOLDER = Path(__file__).resolve().parent / "locale"
PART = re.compile(r"\{(\w+)\}")

_code = REFERENCE
_texts: dict[str, str] = {}
_error = ""  # why the last language asked for was not used


class InterfaceError(Exception):
    """A file of the interface that cannot be read."""


def files() -> dict[str, Path]:
    """{code: path} of the languages of the interface besides English."""
    if not FOLDER.is_dir():
        return {}
    return {p.stem: p for p in sorted(FOLDER.glob("*.xml"))}


def names() -> dict[str, str]:
    """{code: name} of the languages of the interface, each in itself (English, Español...)."""
    out = {REFERENCE: "English"}
    for code, path in files().items():
        try:
            root = ET.parse(path).getroot()
        except (OSError, ET.ParseError):
            continue
        out[code] = root.get("native") or root.get("name") or code
    return out


def key_of(english: str) -> str:
    return " ".join(english.split())


def read(path: Path) -> dict[str, str]:
    """The texts of an interface file: {English: translation} (raises InterfaceError)."""
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as e:
        raise InterfaceError(f"{path}: {e}") from None
    if root.tag != "interface":
        raise InterfaceError(f"{path}: the root element must be <interface>")
    texts = {}
    for item in root:
        english, translation = item.find("en"), item.find("tr")
        if item.tag != "text" or english is None or translation is None:
            raise InterfaceError(f"{path}: each <text> needs an <en> and a <tr>")
        key = key_of(english.text or "")
        value = translation.text or ""
        if sorted(PART.findall(key)) != sorted(PART.findall(value)):
            raise InterfaceError(f'{path}: the parts of "{key}" are not those of its translation')
        if key in texts:
            raise InterfaceError(f'{path}: "{key}" is there twice')
        texts[key] = value
    return texts


def use(code: str | None) -> bool:
    """Show the interface in language CODE (English if None, or if there is no
    such language or its file is wrong). Returns whether CODE is the one in use."""
    global _code, _texts, _error
    path = files().get(code or "")
    texts: dict[str, str] = {}
    _error = "" if path is not None or not code or code == REFERENCE \
        else f'there is no interface file for "{code}"'
    if path is not None:
        try:
            texts = read(path)
        except InterfaceError as e:
            path = None
            _error = str(e)
    _code = code if path is not None else REFERENCE
    _texts = texts
    return _code == (code or REFERENCE)


def error() -> str:
    """Why the language last given to use() is not the one in use ('' if it is)."""
    return _error


def use_configured(override: str | None = None) -> str:
    """Use OVERRIDE, or else the language of the configuration file ([gui] interface), or else the
    system's, if there is a file for it. Returns its code."""
    import locale

    from . import settings

    code = override
    if code is None:
        code = settings.gui().get("interface")
    if not isinstance(code, str) or not code:
        lang = (locale.getlocale()[0] or "").split("_")[0].lower()
        code = lang if lang in files() else None
    use(code)
    return _code


def code() -> str:
    """The language of the interface in use."""
    return _code


#  Every new text given to tr() or N_() needs its entry in locale/es.xml, or
#  tests/test_interface.py fails. And so does an entry no longer used.
def tr(english: str, /, **parts) -> str:
    """ENGLISH, a text of the interface, in the language in use, with its
    PARTS ({path} ...) filled in."""
    text = _texts.get(key_of(english)) if _texts else None
    if text is None:
        text = english
    else:  # (keeping the spaces around the English)
        stripped = english.strip()
        if stripped:
            start = english.index(stripped[0])
            text = english[:start] + text.strip() + english[start + len(stripped):]
    return text.format(**parts) if parts else text


def ntr(one: str, many: str, count: int, /, **parts) -> str:
    """ONE or MANY (by COUNT), translated, with {count} and PARTS filled in."""
    return tr(one if count == 1 else many, count=count, **parts)


def N_(english: str) -> str:
    """Mark a text to be translated where it is shown (with tr): texts of
    tables made when the program starts."""
    return english
