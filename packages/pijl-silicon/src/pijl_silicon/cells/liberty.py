"""Small, read-only Liberty parser used by the cells-as-parts generator.

Only the syntax needed to inspect cells is retained.  Timing tables and other
attributes remain in their source order in ``Group.attributes`` so this parser
can also serve as a foundation for the stage-0 Liberty reader.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re


@dataclass(frozen=True)
class Attribute:
    name: str
    value: str


@dataclass
class Group:
    kind: str
    name: str
    attributes: list[Attribute] = field(default_factory=list)
    groups: list["Group"] = field(default_factory=list)

    def get(self, name: str) -> str | None:
        """Return the last simple attribute, as Liberty lookup semantics do."""
        found = None
        for attribute in self.attributes:
            if attribute.name == name:
                found = attribute.value
        return found

    def find(self, kind: str) -> list["Group"]:
        return [group for group in self.groups if group.kind == kind]

    def first(self, kind: str) -> "Group | None":
        groups = self.find(kind)
        return groups[0] if groups else None


@dataclass(frozen=True)
class LibertyCell:
    name: str
    group: Group

    @property
    def pins(self) -> dict[str, Group]:
        return {pin.name: pin for pin in self.group.find("pin")}

    @property
    def pg_pins(self) -> dict[str, Group]:
        return {pin.name: pin for pin in self.group.find("pg_pin")}

    @property
    def sequential(self) -> Group | None:
        ff = self.group.first("ff")
        return ff if ff is not None else self.group.first("latch")


class LibertySyntaxError(ValueError):
    def __init__(self, line: int, message: str):
        super().__init__(f"Liberty line {line}: {message}")
        self.line = line


def _quoted_or_word(text: str, line: int) -> str:
    text = text.strip()
    if not text:
        raise LibertySyntaxError(line, "empty attribute value")
    if text[0] == '"' and text.endswith('"'):
        if len(text) < 2 or text[-1] != '"':
            raise LibertySyntaxError(line, "unterminated quoted value")
        return text[1:-1]
    return text


def parse(text: str) -> Group:
    """Parse Liberty groups and simple attributes into a source-ordered tree.

    Multiple statements on one line, comments, escaped quotes, quoted
    semicolons/braces and backslash-newline continuations are handled.
    """
    root = Group("", "")
    stack = [root]
    buffer: list[str] = []
    statement_line = 1
    line = 1
    quoted = False
    in_comment = False
    i = 0

    def add_group(header: str) -> None:
        match = re.fullmatch(r"([^\s(]+)\s*(?:\((.*)\))?", header.strip())
        if not match:
            raise LibertySyntaxError(statement_line, f"bad group: {header.strip()}")
        name = (match.group(2) or "").strip()
        if name.startswith('"') and name.endswith('"'):
            name = name[1:-1]
        group = Group(match.group(1), name)
        stack[-1].groups.append(group)
        stack.append(group)

    def add_attribute(body: str) -> None:
        body = body.strip()
        if ":" in body:
            name, value = body.split(":", 1)
        elif "(" in body and body.endswith(")"):
            name, value = body.split("(", 1)
            value = value[:-1]
        else:
            raise LibertySyntaxError(statement_line, f"bad attribute: {body}")
        stack[-1].attributes.append(
            Attribute(name.strip(), _quoted_or_word(value, statement_line))
        )

    while i < len(text):
        char = text[i]
        following = text[i + 1] if i + 1 < len(text) else ""
        if in_comment:
            if char == "*" and following == "/":
                in_comment = False
                i += 2
                continue
            if char == "\n":
                line += 1
            i += 1
            continue
        if not quoted and char == "/" and following == "*":
            in_comment = True
            i += 2
            continue
        if char == "\\" and following == "\n":
            buffer.append(" ")
            line += 1
            i += 2
            continue
        if quoted and char == "\\" and following:
            buffer.extend((char, following))
            if following == "\n":
                line += 1
            i += 2
            continue
        if char == '"':
            quoted = not quoted
            # The quote is part of the source value; _quoted_or_word strips it.
        if not buffer and not char.isspace():
            statement_line = line
        if not quoted and char == "{":
            add_group("".join(buffer))
            buffer.clear()
        elif not quoted and char == "}":
            if "".join(buffer).strip():
                raise LibertySyntaxError(statement_line, "attribute before } is missing a semicolon")
            if len(stack) == 1:
                raise LibertySyntaxError(statement_line, "unmatched }")
            stack.pop()
        elif not quoted and char == ";":
            if "".join(buffer).strip():
                add_attribute("".join(buffer))
            buffer.clear()
        else:
            buffer.append(char)
        if char == "\n":
            line += 1
        i += 1
    if quoted:
        raise LibertySyntaxError(statement_line, "unterminated quoted value")
    if in_comment:
        raise LibertySyntaxError(line, "unterminated comment")
    if "".join(buffer).strip():
        raise LibertySyntaxError(statement_line, "unterminated statement")
    if len(stack) != 1:
        raise LibertySyntaxError(line, f"unclosed {stack[-1].kind} group")
    return root


def load(path: str | Path) -> tuple[Group, list[LibertyCell]]:
    root = parse(Path(path).read_text(encoding="utf-8"))
    libraries = root.find("library")
    if len(libraries) != 1:
        raise ValueError(f"{path}: expected exactly one library, found {len(libraries)}")
    cells = [LibertyCell(group.name, group) for group in libraries[0].find("cell")]
    return libraries[0], cells
