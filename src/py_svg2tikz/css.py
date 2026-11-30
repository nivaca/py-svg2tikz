"""Hojas de estilo CSS dentro del SVG (<style>) y el atributo style.

Se leen las reglas con selectores sencillos: de tipo (rect), de clase (.a), de id (#b), el universal (*), sus
combinaciones (path.a.b) y los combinadores de descendiente (g path) y de hijo (g > path). Las reglas @ (@media,
@font-face, @import) se pasan por alto. El orden de aplicación es el de CSS: por especificidad y, a igualdad, por
el orden en la hoja; !important pasa por encima de lo demás.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_COMPOUND = re.compile(r"^(\*|[A-Za-z_][\w-]*)?((?:[.#][\w-]+)*)$")


def parse_declarations(text: str | None) -> dict[str, tuple[str, bool]]:
    """{property: (value, important)} of a list like "fill: red; stroke: none"."""
    out: dict[str, tuple[str, bool]] = {}
    if not text:
        return out
    for part in _COMMENT.sub("", text).split(";"):
        if ":" not in part:
            continue
        prop, value = part.split(":", 1)
        prop = prop.strip().lower()
        value = value.strip()
        important = False
        if value.lower().endswith("!important"):
            value = value[: -len("!important")].strip()
            important = True
        if prop and value:
            out[prop] = (value, important)
    return out


@dataclass
class Simple:
    """One compound selector: tag, id and classes (any may be missing)."""

    tag: str | None
    ident: str | None
    classes: tuple[str, ...]

    def matches(self, tag: str, ident: str | None, classes: set[str]) -> bool:
        if self.tag and self.tag != "*" and self.tag != tag:
            return False
        if self.ident and self.ident != ident:
            return False
        return all(c in classes for c in self.classes)


@dataclass
class Rule:
    parts: list  # [Simple, combinador, Simple, ...], de izquierda a derecha
    specificity: tuple[int, int, int]
    order: int
    declarations: dict[str, tuple[str, bool]]


def _compound(text: str) -> Simple | None:
    m = _COMPOUND.match(text)
    if not m:
        return None
    tag = m.group(1)
    ident = None
    classes = []
    for kind, name in re.findall(r"([.#])([\w-]+)", m.group(2)):
        if kind == "#":
            ident = name
        else:
            classes.append(name)
    return Simple(tag, ident, tuple(classes))


def _selector(text: str) -> tuple[list, tuple[int, int, int]] | None:
    """The parts of a selector, or None if it uses something not supported (it is then ignored)."""
    tokens = re.sub(r"\s*>\s*", " > ", text.strip()).split()
    parts: list = []
    spec = [0, 0, 0]
    for tok in tokens:
        if tok == ">":
            parts.append(">")
            continue
        simple = _compound(tok)
        if simple is None:
            return None
        if parts and parts[-1] != ">":
            parts.append(" ")
        parts.append(simple)
        spec[0] += simple.ident is not None
        spec[1] += len(simple.classes)
        spec[2] += bool(simple.tag and simple.tag != "*")
    if not parts or isinstance(parts[0], str) or isinstance(parts[-1], str):
        return None
    return parts, (spec[0], spec[1], spec[2])


def _strip_at_rules(text: str) -> str:
    """Removes @-rules, with their blocks if they have one."""
    out = []
    i = 0
    while i < len(text):
        if text[i] == "@":
            # Hasta el ; o hasta el fin del bloque {...} (con bloques anidados)
            j = i
            while j < len(text) and text[j] not in ";{":
                j += 1
            if j < len(text) and text[j] == "{":
                depth = 0
                while j < len(text):
                    if text[j] == "{":
                        depth += 1
                    elif text[j] == "}":
                        depth -= 1
                        if depth == 0:
                            break
                    j += 1
            i = j + 1
            continue
        out.append(text[i])
        i += 1
    return "".join(out)


class StyleSheet:
    def __init__(self):
        self.rules: list[Rule] = []
        self.ignored: list[str] = []  # selectores que no se entienden
        # Índice por el selector de la derecha: así cada elemento solo prueba las reglas que pueden valerle
        self.by_id: dict[str, list[Rule]] = {}
        self.by_class: dict[str, list[Rule]] = {}
        self.by_tag: dict[str, list[Rule]] = {}
        self.universal: list[Rule] = []

    def add(self, text: str):
        text = _strip_at_rules(_COMMENT.sub("", text))
        for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", text):
            declarations = parse_declarations(m.group(2))
            for sel in m.group(1).split(","):
                parsed = _selector(sel)
                if parsed is None:
                    if sel.strip():
                        self.ignored.append(sel.strip())
                    continue
                parts, spec = parsed
                rule = Rule(parts, spec, len(self.rules), declarations)
                self.rules.append(rule)
                self.index(rule)

    def index(self, rule: Rule):
        """Files RULE under the most selective part of its rightmost compound."""
        last: Simple = rule.parts[-1]
        if last.ident:
            self.by_id.setdefault(last.ident, []).append(rule)
        elif last.classes:
            self.by_class.setdefault(last.classes[0], []).append(rule)
        elif last.tag and last.tag != "*":
            self.by_tag.setdefault(last.tag, []).append(rule)
        else:
            self.universal.append(rule)

    def matching(self, chain: list[tuple[str, str | None, set[str]]]) -> list[Rule]:
        """Rules that match the last element of CHAIN (its ancestors before it), in the order to apply them."""
        if not self.rules or not chain:
            return []
        tag, ident, classes = chain[-1]
        candidates = list(self.universal)
        if ident and ident in self.by_id:
            candidates += self.by_id[ident]
        for c in classes:
            candidates += self.by_class.get(c, ())
        candidates += self.by_tag.get(tag, ())
        if not candidates:
            return []
        # (una regla puede llegar dos veces, por dos clases: una sola vez cuenta)
        found = {id(r): r for r in candidates if _match(r.parts, chain)}
        return sorted(found.values(), key=lambda r: (r.specificity, r.order))


def _match(parts: list, chain: list) -> bool:
    """Whether the selector PARTS matches chain[-1], with chain[:-1] its ancestors."""
    if not chain or not parts[-1].matches(*chain[-1]):
        return False
    if len(parts) == 1:
        return True
    combinator, rest = parts[-2], parts[:-2]
    if combinator == ">":
        return _match(rest, chain[:-1])
    # Descendiente: cualquier antepasado
    return any(_match(rest, chain[:i]) for i in range(len(chain) - 1, 0, -1))
