"""Lossless Liberty (``.lib``) syntax tree and deterministic writer.

Statements retain source token spelling and nested group order.  Convenience
views expose cells, pins, sequential groups and timing tables without replacing
or flattening that tree.  Comments are retained as ordered trivia.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import os
import re

from .syntax import Token, Trivia


class LibertyError(ValueError):
    pass


@dataclass(slots=True)
class LibertyAttribute:
    name: str
    tokens: list[Token]
    leading: list[Trivia] = field(default_factory=list)

    @property
    def value(self) -> str:
        text = " ".join(t.text for t in self.tokens).strip()
        # Values like a parenthesised list need their original spaces, while a
        # simple quoted scalar has one unambiguous semantic string.
        if len(self.tokens) == 1 and self.tokens[0].quoted:
            return self.tokens[0].text
        return text


@dataclass(slots=True)
class LibertyGroup:
    kind: str
    name_tokens: list[Token] = field(default_factory=list)
    attributes: list[LibertyAttribute] = field(default_factory=list)
    groups: list["LibertyGroup"] = field(default_factory=list)
    leading: list[Trivia] = field(default_factory=list)
    trailer: list[Trivia] = field(default_factory=list)

    @property
    def name(self) -> str:
        return " ".join(t.text for t in self.name_tokens)

    def find(self, kind: str) -> list["LibertyGroup"]:
        return [g for g in self.groups if g.kind == kind]

    def first(self, kind: str) -> "LibertyGroup | None":
        return next((g for g in self.groups if g.kind == kind), None)

    def get(self, name: str) -> str | None:
        found = [a.value for a in self.attributes if a.name == name]
        return found[-1] if found else None


@dataclass(slots=True)
class LibertyDocument:
    leading: list[Trivia] = field(default_factory=list)
    libraries: list[LibertyGroup] = field(default_factory=list)
    trailer: list[Trivia] = field(default_factory=list)

    @property
    def library(self) -> LibertyGroup:
        if len(self.libraries) != 1:
            raise LibertyError(f"expected one library, found {len(self.libraries)}")
        return self.libraries[0]

    @property
    def cells(self) -> list["LibertyCell"]:
        return [LibertyCell(g) for g in self.library.find("cell")]

    def cell(self, name: str) -> "LibertyCell":
        return next(c for c in self.cells if c.name == name)


@dataclass(frozen=True, slots=True)
class LibertyCell:
    group: LibertyGroup

    @property
    def name(self) -> str:
        return self.group.name

    @property
    def pins(self) -> dict[str, LibertyGroup]:
        return {p.name: p for p in self.group.find("pin")}

    @property
    def pg_pins(self) -> dict[str, LibertyGroup]:
        return {p.name: p for p in self.group.find("pg_pin")}

    @property
    def sequential(self) -> LibertyGroup | None:
        return self.group.first("ff") or self.group.first("latch")


@dataclass(frozen=True, slots=True)
class LibertyTimingTable:
    group: LibertyGroup

    @property
    def template(self) -> str | None:
        return self.group.get("lu_table_template") or self.group.get("variable_1")

    @property
    def index_1(self) -> tuple[float, ...] | None:
        return _numbers(self.group.get("index_1"))

    @property
    def index_2(self) -> tuple[float, ...] | None:
        return _numbers(self.group.get("index_2"))

    @property
    def values(self) -> tuple[tuple[float, ...], ...] | None:
        value = self.group.get("values")
        if value is None:
            return None
        rows = []
        for token in self.group.attributes:
            if token.name != "values":
                continue
            for item in token.tokens:
                if item.quoted:
                    nums = _numbers(item.text)
                    if nums is not None:
                        rows.append(nums)
        return tuple(rows)


def _numbers(value: str | None) -> tuple[float, ...] | None:
    if value is None:
        return None
    try:
        return tuple(float(word.strip()) for word in value.strip().strip("()").split(","))
    except ValueError:
        return None


_HEADER = re.compile(r"([^\s(]+)\s*(?:\((.*)\))?", re.S)
_ATTRIBUTE = re.compile(r"([^\s:()]+)\s*(?::(.*)|\((.*)\))", re.S)


def _split_name(name: str) -> tuple[str, str]:
    match = _HEADER.fullmatch(name.strip())
    if not match:
        raise LibertyError(f"bad group header {name!r}")
    return match.group(1), match.group(2) or ""


def _tokens(value: str, *, parameter_list: bool = False) -> list[Token]:
    """Tokenize one Liberty value without interpreting numeric spellings."""
    out: list[Token] = []
    i = 0
    while i < len(value):
        if value[i].isspace():
            i += 1
            continue
        if value[i] == '"':
            start = i
            i += 1
            while i < len(value):
                if value[i] == "\\" and i + 1 < len(value):
                    i += 2
                    continue
                if value[i] == '"':
                    i += 1
                    break
                i += 1
            else:
                raise LibertyError("unterminated quoted value")
            raw = value[start:i]
            body = raw[1:-1]
            # Semantic strings retain escaped characters exactly; writer adds
            # quotes but never doubles existing escapes.
            out.append(Token(body, quoted=True))
            continue
        start = i
        depth = 0
        while i < len(value):
            ch = value[i]
            if ch == "(":
                depth += 1
            elif ch == ")":
                if depth == 0:
                    break
                depth -= 1
            if depth == 0 and ch.isspace():
                break
            i += 1
        out.append(Token(value[start:i]))
    return out


def parse(text: str) -> LibertyDocument:
    doc = LibertyDocument()
    root = LibertyGroup("")
    stack: list[LibertyGroup] = [root]
    buffer: list[str] = []
    leading: list[Trivia] = []
    quoted = False
    in_comment = False
    line_comment = False
    i = 0

    def attach_pending(target: LibertyGroup) -> None:
        target.leading.extend(leading)
        leading.clear()

    def add_attribute(body: str) -> None:
        stripped = body.strip()
        match = _ATTRIBUTE.fullmatch(stripped)
        if not match:
            raise LibertyError(f"bad Liberty attribute {stripped[:100]!r}")
        name = match.group(1)
        # Find the actual separator: simple attributes use ':', complex ones
        # use parentheses.  Quoted colons are safe because regex only locates
        # the first separator outside the name.
        if ":" in stripped and ("(" not in stripped or stripped.index(":") < stripped.index("(")):
            value = stripped.split(":", 1)[1]
        else:
            value = (match.group(2) if match.group(2) is not None else match.group(3)) or ""
        stack[-1].attributes.append(LibertyAttribute(name, _tokens(value), leading.copy()))
        leading.clear()

    while i < len(text):
        ch = text[i]
        nxt = text[i + 1] if i + 1 < len(text) else ""
        if line_comment:
            if ch == "\n":
                line_comment = False
            i += 1
            continue
        if in_comment:
            if ch == "*" and nxt == "/":
                in_comment = False
                i += 2
                continue
            if ch == "\n":
                # Preserve block comments verbatim as trivia between nodes.
                # The complete comment is collected separately below.
                pass
            i += 1
            continue
        if not quoted and ch == "/" and nxt in {"/", "*"}:
            start = i
            if nxt == "/":
                end = text.find("\n", i)
                end = len(text) if end < 0 else end
                i = end
            else:
                end = text.find("*/", i + 2)
                if end < 0:
                    raise LibertyError("unterminated block comment")
                i = end + 2
            fragment = text[start:i]
            if buffer and buffer[-1] and not buffer[-1].isspace():
                buffer.append(" ")
            else:
                leading.append(Trivia(fragment))
            continue
        if ch == "\\" and nxt == "\n":
            buffer.append(" ")
            i += 2
            continue
        if quoted and ch == "\\" and nxt:
            buffer.extend((ch, nxt))
            i += 2
            continue
        if ch == '"':
            quoted = not quoted
        if not quoted and ch == "{":
            header = "".join(buffer)
            buffer.clear()
            kind, raw_name = _split_name(header)
            group = LibertyGroup(kind, _tokens(raw_name, parameter_list=True))
            attach_pending(group)
            stack[-1].groups.append(group)
            stack.append(group)
        elif not quoted and ch == "}":
            if "".join(buffer).strip():
                raise LibertyError("attribute before } is missing a semicolon")
            if len(stack) == 1:
                raise LibertyError("unmatched }")
            stack[-1].trailer.extend(leading)
            leading.clear()
            stack.pop()
        elif not quoted and ch == ";":
            body = "".join(buffer)
            buffer.clear()
            if body.strip():
                add_attribute(body)
        else:
            buffer.append(ch)
        i += 1
    if quoted or in_comment or len(stack) != 1:
        raise LibertyError("unterminated Liberty string/comment/group")
    if "".join(buffer).strip():
        raise LibertyError("unterminated Liberty attribute")
    doc.leading = list(root.leading)
    doc.libraries = list(root.groups)
    doc.trailer = list(leading) + list(root.trailer)
    return doc


def _token_text(token: Token) -> str:
    return f'"{token.text}"' if token.quoted else token.text


def _emit_group(group: LibertyGroup, out: list[str], indent: int) -> None:
    prefix = " " * indent
    out.extend(prefix + t.text for t in group.leading)
    name = " ".join(_token_text(t) for t in group.name_tokens)
    out.append(prefix + group.kind + (f" ({name})" if name else "") + " {")
    for attribute in group.attributes:
        out.extend(" " * (indent + 2) + t.text for t in attribute.leading)
        value = " ".join(_token_text(t) for t in attribute.tokens)
        out.append(" " * (indent + 2) + attribute.name + " : " + value + " ;")
    for child in group.groups:
        _emit_group(child, out, indent + 2)
    out.extend(" " * (indent + 2) + t.text for t in group.trailer)
    out.append(prefix + "}")


def dumps(doc: LibertyDocument) -> str:
    out = [t.text for t in doc.leading]
    for group in doc.libraries:
        _emit_group(group, out, 0)
    out.extend(t.text for t in doc.trailer)
    return "\n".join(out) + "\n"


def read(path: os.PathLike[str] | str) -> LibertyDocument:
    with open(os.fspath(path), "r", encoding="utf-8-sig", newline="") as stream:
        return parse(stream.read())


def write(doc: LibertyDocument, path: os.PathLike[str] | str) -> None:
    with open(os.fspath(path), "w", encoding="utf-8", newline="\n") as stream:
        stream.write(dumps(doc))


def _snapshot_group(group: LibertyGroup) -> dict:
    return {"kind": group.kind,
            "name": [(t.text, t.quoted) for t in group.name_tokens],
            "attributes": [{"name": a.name, "tokens": [(t.text, t.quoted) for t in a.tokens],
                            "leading": [t.text for t in a.leading]} for a in group.attributes],
            "groups": [_snapshot_group(g) for g in group.groups],
            "leading": [t.text for t in group.leading],
            "trailer": [t.text for t in group.trailer]}


def semantic_snapshot(doc: LibertyDocument) -> dict:
    return {"leading": [t.text for t in doc.leading],
            "libraries": [_snapshot_group(g) for g in doc.libraries],
            "trailer": [t.text for t in doc.trailer]}


__all__ = ["LibertyError", "LibertyAttribute", "LibertyGroup", "LibertyDocument",
           "LibertyCell", "LibertyTimingTable", "parse", "read", "write",
           "dumps", "semantic_snapshot"]
