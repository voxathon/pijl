"""DEF reader/writer retaining sections, statements and source spellings.

The ordered lossless tree is the primary model. Component, pin and net views
are deliberately views over statements, not a second lossy representation.
Canonical output puts one statement per line; parsing that output again is
byte-stable and preserves all semantic content, including unknown extensions.

A PINS entry is a single logical statement even when its ``+`` attributes are
written as separate semicolon-terminated physical statements. This spelling
is accepted (and normalized on write) so no pin geometry is detached from its
name. Other section statements retain their existing one-statement model.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import os

from .syntax import Statement, Token, Trivia, tokenize, token_text


SECTION_NAMES = frozenset({
    "PROPERTYDEFINITIONS", "VIAS", "REGIONS", "COMPONENTS", "PINS",
    "PINPROPERTIES", "BLOCKAGES", "SLOTS", "FILLS", "SPECIALNETS", "NETS",
    "SCANCHAINS", "GROUPS", "BEGINEXT", "NONDEFAULTRULES",
})


class DEFError(ValueError):
    pass


@dataclass(slots=True)
class DEFSection:
    name: str
    count: int | None
    leading: list[Token | Trivia] = field(default_factory=list)
    statements: list[Statement] = field(default_factory=list)
    trailer: list[Token | Trivia] = field(default_factory=list)


@dataclass(slots=True)
class DEFDocument:
    design: str | None = None
    preamble: list[Statement | Trivia] = field(default_factory=list)
    sections: list[DEFSection] = field(default_factory=list)
    trailer: list[Token | Trivia] = field(default_factory=list)

    def section(self, name: str) -> DEFSection | None:
        return next((s for s in self.sections if s.name == name), None)

    @staticmethod
    def _words(statement: Statement) -> list[str]:
        return [t.text for t in statement.tokens if t.text != ";"]

    def value(self, keyword: str) -> list[str] | None:
        for item in self.preamble:
            if isinstance(item, Statement) and item.keyword == keyword:
                return [t.text for t in item.tokens[1:] if t.text != ";"]
        return None

    @property
    def units_per_micron(self) -> int | None:
        value = self.value("UNITS")
        return int(value[-1]) if value else None

    @property
    def die_area(self) -> tuple[int, int, int, int] | None:
        value = self.value("DIEAREA")
        if not value:
            return None
        numbers = [int(t) for t in value if t.lstrip("+-").isdigit()]
        return tuple(numbers) if len(numbers) == 4 else None

    @property
    def components(self) -> list["DEFComponent"]:
        section = self.section("COMPONENTS")
        return [] if section is None else [DEFComponent(s) for s in section.statements
                                          if s.tokens and s.tokens[0].text == "-"]

    @property
    def pins(self) -> list["DEFPin"]:
        section = self.section("PINS")
        return [] if section is None else [DEFPin(s) for s in section.statements
                                          if s.tokens and s.tokens[0].text == "-"]

    @property
    def nets(self) -> list["DEFNet"]:
        section = self.section("NETS")
        return [] if section is None else [DEFNet(s) for s in section.statements
                                          if s.tokens and s.tokens[0].text == "-"]


@dataclass(frozen=True, slots=True)
class DEFPlacement:
    status: str
    x: int | None
    y: int | None
    orientation: str | None


@dataclass(frozen=True, slots=True)
class DEFComponent:
    statement: Statement

    @property
    def name(self) -> str:
        return self.statement.tokens[1].text

    @property
    def macro(self) -> str:
        return self.statement.tokens[2].text

    @property
    def placement(self) -> DEFPlacement | None:
        words = DEFDocument._words(self.statement)
        for i, word in enumerate(words):
            if word in {"FIXED", "COVER", "PLACED", "UNPLACED"}:
                if word == "UNPLACED":
                    return DEFPlacement(word, None, None, None)
                try:
                    open_at = words.index("(", i)
                    close_at = words.index(")", open_at)
                    return DEFPlacement(word, int(words[open_at + 1]),
                                        int(words[open_at + 2]), words[close_at + 1])
                except (ValueError, IndexError) as exc:
                    raise DEFError(f"bad placement for component {self.name}") from exc
        return None


@dataclass(frozen=True, slots=True)
class DEFPin:
    statement: Statement

    @property
    def name(self) -> str:
        return self.statement.tokens[1].text

    def value(self, keyword: str) -> str | None:
        words = DEFDocument._words(self.statement)
        try:
            return words[words.index(keyword) + 1]
        except (ValueError, IndexError):
            return None

    @property
    def net(self) -> str | None:
        return self.value("NET")

    @property
    def direction(self) -> str | None:
        return self.value("DIRECTION")


@dataclass(frozen=True, slots=True)
class DEFNet:
    statement: Statement

    @property
    def name(self) -> str:
        return self.statement.tokens[1].text

    @property
    def connections(self) -> list[tuple[str, str]]:
        words = DEFDocument._words(self.statement)
        out: list[tuple[str, str]] = []
        i = 0
        while i < len(words):
            if words[i] in {"ROUTED", "FIXED", "COVER", "SHIELD", "NEW"}:
                break
            if words[i] == "(":
                try:
                    close = words.index(")", i)
                except ValueError as exc:
                    raise DEFError(f"unclosed connection on net {self.name}") from exc
                if close == i + 3:
                    out.append((words[i + 1], words[i + 2]))
                i = close + 1
            else:
                i += 1
        return out

    @property
    def routed_layers(self) -> list[str]:
        words = DEFDocument._words(self.statement)
        layers: list[str] = []
        for i, word in enumerate(words[:-1]):
            if word in {"ROUTED", "FIXED", "COVER", "SHIELD"}:
                layers.append(words[i + 1])
        return layers


def _logical_lines(text: str) -> list[list[Token | Trivia]]:
    """Tokenize physical lines, retaining semicolons as their own tokens."""
    return [tokenize(line) for line in text.splitlines()]


def parse(text: str) -> DEFDocument:
    doc = DEFDocument()
    section: DEFSection | None = None
    current: Statement | None = None
    pending_trivia: list[Token | Trivia] = []

    def emit(statement: Statement) -> None:
        nonlocal current
        if not statement.tokens:
            pending_trivia.extend(statement.items)
        elif section is None:
            doc.preamble.append(statement)
            if statement.keyword == "DESIGN" and len(statement.tokens) > 1:
                doc.design = statement.tokens[1].text
        else:
            section.statements.append(statement)
        current = None

    for line_items in _logical_lines(text):
        meaningful = [i for i in line_items if isinstance(i, Token)]
        if not meaningful:
            pending_trivia.extend(line_items)
            continue
        tokens = [i.text for i in meaningful]
        first = tokens[0]
        if current is None and first in SECTION_NAMES:
            if first == "BEGINEXT":
                # Extension blocks are retained like every other section.
                section = DEFSection(first, None)
            else:
                try:
                    count = int(tokens[1]) if len(tokens) > 1 else None
                except ValueError as exc:
                    raise DEFError(f"bad {first} count") from exc
                section = DEFSection(first, count)
            section.leading.extend(pending_trivia)
            pending_trivia.clear()
            doc.sections.append(section)
            # Section declarations do not have semicolons in valid DEF.
            continue
        if current is None and first == "END":
            target = section
            if len(tokens) > 1 and tokens[1] == "DESIGN":
                doc.trailer.extend(pending_trivia)
                pending_trivia.clear()
                section = None
                continue
            if target is not None and (len(tokens) == 1 or tokens[1] == target.name):
                target.trailer.extend(pending_trivia)
                pending_trivia.clear()
                section = None
                continue
        if current is None:
            current = Statement()
            current.items.extend(pending_trivia)
            pending_trivia.clear()
        current.items.extend(line_items)
        if ";" in tokens:
            # DEF permits PINS attributes as separate semicolon-terminated
            # statements. Join only a leading '+' continuation to the prior
            # pin; do not detach LAYER/PORT/PLACED from the pin's logical
            # statement. The next '-', section or END starts a new boundary.
            # All source tokens and comments are retained; dumps canonicalizes
            # this to one line, which reparses to the identical logical model.
            is_pin_continuation = (
                section is not None and section.name == "PINS"
                and first == "+" and current.tokens
                and current.tokens[0].text == "+" and section.statements
                and section.statements[-1].tokens
                and section.statements[-1].tokens[0].text == "-"
            )
            if is_pin_continuation:
                previous = section.statements[-1]
                previous.items.extend(current.items)
                current = None
            else:
                emit(current)
    if current is not None:
        if current.tokens:
            raise DEFError(f"unterminated statement starting {current.keyword!r}")
        pending_trivia.extend(current.items)
    (section.trailer if section is not None else doc.trailer).extend(pending_trivia)
    if section is not None:
        raise DEFError(f"unterminated DEF section {section.name}")
    return doc


def _emit_statement(statement: Statement) -> list[str]:
    lines = [" ".join(token_text(t) for t in statement.tokens if t.text != ";") + " ;"]
    comments = [item.text for item in statement.items if isinstance(item, Trivia)]
    return comments + lines


def dumps(doc: DEFDocument) -> str:
    out: list[str] = []
    for item in doc.preamble:
        if isinstance(item, Statement):
            out.extend(_emit_statement(item))
        else:
            out.append(item.text)
    for section in doc.sections:
        out.extend(item.text for item in section.leading if isinstance(item, Trivia))
        out.append(section.name + (" " + str(section.count) if section.count is not None else ""))
        for statement in section.statements:
            out.extend(_emit_statement(statement))
        out.extend(item.text for item in section.trailer if isinstance(item, Trivia))
        out.append("END " + section.name)
    out.extend(item.text for item in doc.trailer if isinstance(item, Trivia))
    out.append("END DESIGN")
    return "\n".join(out) + "\n"


def read(path: os.PathLike[str] | str) -> DEFDocument:
    with open(os.fspath(path), "r", encoding="utf-8-sig", newline="") as stream:
        return parse(stream.read())


def write(doc: DEFDocument, path: os.PathLike[str] | str) -> None:
    with open(os.fspath(path), "w", encoding="utf-8", newline="\n") as stream:
        stream.write(dumps(doc))


def semantic_snapshot(doc: DEFDocument) -> dict:
    def statement(st: Statement) -> dict:
        return {"tokens": [(t.text, t.quoted) for t in st.tokens if t.text != ";"],
                "comments": [i.text for i in st.items if isinstance(item := st.items[0], Trivia)] if False
                             else [i.text for i in st.items if isinstance(i, Trivia)]}
    return {
        "design": doc.design,
        "preamble": [statement(i) if isinstance(i, Statement) else {"comment": i.text}
                     for i in doc.preamble],
        "sections": [{"name": s.name, "count": s.count,
                      "statements": [statement(st) for st in s.statements],
                      "leading": [i.text for i in s.leading if isinstance(i, Trivia)],
                      "trailer": [i.text for i in s.trailer if isinstance(i, Trivia)]}
                     for s in doc.sections],
        "trailer": [i.text for i in doc.trailer if isinstance(i, Trivia)],
    }


__all__ = ["DEFError", "DEFSection", "DEFDocument", "DEFPlacement",
           "DEFComponent", "DEFPin", "DEFNet", "parse", "read", "write",
           "dumps", "semantic_snapshot"]
