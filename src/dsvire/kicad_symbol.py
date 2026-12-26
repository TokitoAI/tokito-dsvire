"""Read pin numbers and names from KiCad symbol libraries and schematics.

Only the pins of one chosen symbol are read. Nets and wiring are not.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

MAX_KICAD_BYTES = 32 * 1024 * 1024
_MAX_DEPTH = 64
_MAX_NODES = 4_000_000
_MAX_PARENTS = 8
_TOKEN = re.compile(r'\s*(?:([()])|"((?:[^"\\]|\\.)*)"|([^\s()"]+))', re.S)
_MARKUP = re.compile(r"([~^_])\{([^{}]*)\}")
_ESCAPES = {"n": "\n", "r": "\r", "t": "\t"}


class KicadError(ValueError):
    """The file is not a KiCad symbol source, or the choice of symbol is unclear."""


@dataclass(frozen=True)
class KicadPin:
    number: str
    name: str


@dataclass(frozen=True)
class KicadSymbol:
    name: str
    pins: tuple[KicadPin, ...]


class Node(list["Node | str"]):
    """One parenthesised expression. The first item is its keyword."""

    @property
    def key(self) -> str:
        return self[0] if self and isinstance(self[0], str) else ""

    def nodes(self, key: str) -> Iterator[Node]:
        return (item for item in self if isinstance(item, Node) and item.key == key)

    def value(self, key: str) -> str | None:
        """The text after ``key`` in the first child of that name."""
        for node in self.nodes(key):
            if len(node) > 1 and isinstance(node[1], str):
                return node[1]
        return None

    @property
    def title(self) -> str:
        return self[1] if len(self) > 1 and isinstance(self[1], str) else ""


def _parse(text: str) -> Node:
    root = Node()
    stack = [root]
    position = count = 0
    end = len(text.rstrip())
    while position < end:
        match = _TOKEN.match(text, position)
        count += 1
        if match is None or count > _MAX_NODES:
            raise KicadError("not a readable KiCad file")
        position = match.end()
        if match[1] == "(":
            if len(stack) > _MAX_DEPTH:
                raise KicadError("KiCad file is nested too deeply")
            child = Node()
            stack[-1].append(child)
            stack.append(child)
        elif match[1] == ")":
            stack.pop()
            if not stack:
                raise KicadError("not a readable KiCad file")
        elif match[2] is not None:
            stack[-1].append(
                re.sub(r"\\(.)", lambda m: _ESCAPES.get(m[1], m[1]), match[2], flags=re.S)
            )
        else:
            stack[-1].append(match[3])
    if len(stack) != 1 or len(root) != 1 or not isinstance(root[0], Node):
        raise KicadError("not a readable KiCad file")
    return root[0]


def plain_name(name: str) -> str:
    """Turn KiCad markup into datasheet text. An overbar becomes a trailing ``#``."""
    text = name.replace("{slash}", "/").replace("{space}", " ")
    while match := _MARKUP.search(text):
        inner = match[2] + ("#" if match[1] == "~" and match[2] else "")
        text = text[: match.start()] + inner + text[match.end() :]
    return "" if text.strip() == "~" else text.strip()


def _pins(symbol: Node) -> tuple[KicadPin, ...]:
    found: dict[str, KicadPin] = {}
    for part in (symbol, *symbol.nodes("symbol")):
        for node in part.nodes("pin"):
            number, name = node.value("number"), node.value("name")
            if number is None or name is None:
                raise KicadError("a pin has no number or name")
            pin = KicadPin(number.strip(), plain_name(name))
            # Alternate body styles repeat every pin.
            if found.setdefault(pin.number, pin) != pin:
                raise KicadError(f"the symbol gives pin {pin.number} two names")
    return tuple(found.values())


def _resolve(library: dict[str, Node], name: str) -> KicadSymbol:
    """Follow ``extends`` to the symbol that draws the pins."""
    current = name
    for _ in range(_MAX_PARENTS):
        node = library.get(current)
        if node is None:
            raise KicadError(f"symbol {current!r} is not in the file")
        parent = node.value("extends")
        if parent is None:
            pins = _pins(node)
            if not pins:
                raise KicadError(f"symbol {name!r} has no pins")
            return KicadSymbol(name, pins)
        current = parent
    raise KicadError(f"symbol {name!r} extends too many others")


def _library(parent: Node) -> dict[str, Node]:
    library: dict[str, Node] = {}
    for node in parent.nodes("symbol"):
        if not node.title or node.title in library:
            raise KicadError("symbol names are missing or repeated")
        library[node.title] = node
    return library


def _references(placed: Node) -> set[str]:
    """Every reference the schematic gives one placed symbol, across reused sheets."""
    found = {
        node[2]
        for node in placed.nodes("property")
        if len(node) > 2 and node[1] == "Reference" and isinstance(node[2], str)
    }
    for instances in placed.nodes("instances"):
        for project in instances.nodes("project"):
            for path in project.nodes("path"):
                if reference := path.value("reference"):
                    found.add(reference)
    return found


def read_symbol(payload: bytes, choice: str) -> KicadSymbol:
    """Read one symbol: by name in a library, or by reference in a schematic."""
    if len(payload) > MAX_KICAD_BYTES:
        raise KicadError("KiCad file is too large")
    try:
        root = _parse(payload.decode("utf-8-sig"))
    except UnicodeDecodeError as exc:
        raise KicadError("not a readable KiCad file") from exc
    if root.key == "kicad_symbol_lib":
        return _resolve(_library(root), choice)
    if root.key != "kicad_sch":
        raise KicadError("expected a .kicad_sym library or a .kicad_sch schematic")
    library: dict[str, Node] = {}
    for symbols in root.nodes("lib_symbols"):
        library.update(_library(symbols))
    used = {
        placed.value("lib_name") or placed.value("lib_id") or ""
        for placed in root.nodes("symbol")
        if choice in _references(placed)
    }
    if not used:
        raise KicadError(f"{choice} is not on this schematic sheet")
    if len(used) != 1:
        raise KicadError(f"{choice} is used for more than one symbol")
    return _resolve(library, used.pop())
