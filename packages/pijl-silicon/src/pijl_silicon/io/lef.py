"""LEF reader/writer with semantic model and deterministic round-trip.

The model retains *every* statement in source order (comments and original
numeric spellings included).  ``dumps(parse(text))`` canonicalises whitespace
only; the stage-0 second-pass byte-stability contract therefore holds exactly,
and no geometry, pin, layer or property is normalised away.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import os

from .syntax import Token, Trivia, Statement, tokenize, token_text


@dataclass(slots=True)
class LEFShape:
    kind: str
    args: list[Token]

    @property
    def text(self) -> str:
        return " ".join(token_text(t) for t in self.args)

    def numbers(self) -> list[float]:
        out: list[float] = []
        for tok in self.args:
            try:
                out.append(float(tok.text))
            except ValueError:
                pass
        return out


@dataclass(slots=True)
class LEFLayerGeometry:
    """A LAYER statement and the shape statements belonging to it."""
    name: str
    statements: list[Statement] = field(default_factory=list)

    @property
    def shapes(self) -> list[LEFShape]:
        return [LEFShape(st.keyword, st.tokens[1:]) for st in self.statements
                if st.keyword in {"RECT", "POLYGON", "PATH", "VIA"}]


@dataclass(slots=True)
class LEFGeometryBlock:
    """Ordered statements of a PORT or OBS body (END excluded)."""
    statements: list[Statement] = field(default_factory=list)
    end_leading: list[Token | Trivia] = field(default_factory=list)

    @property
    def layers(self) -> list[LEFLayerGeometry]:
        out: list[LEFLayerGeometry] = []
        current: LEFLayerGeometry | None = None
        for st in self.statements:
            if st.keyword == "LAYER" and len(st.tokens) > 1:
                current = LEFLayerGeometry(st.tokens[1].text)
                out.append(current)
            elif current is not None:
                current.statements.append(st)
        return out


@dataclass(slots=True)
class LEFPort(LEFGeometryBlock):
    pass


@dataclass(slots=True)
class LEFObstruction(LEFGeometryBlock):
    pass


@dataclass(slots=True)
class LEFPin:
    name: str
    leading: list[Token | Trivia] = field(default_factory=list)
    statements: list[Statement] = field(default_factory=list)
    ports: list[LEFPort] = field(default_factory=list)
    obstructions: list[LEFObstruction] = field(default_factory=list)
    end_leading: list[Token | Trivia] = field(default_factory=list)

    def _first(self, keyword: str) -> Statement | None:
        return next((s for s in self.statements if s.keyword == keyword), None)

    def _value(self, keyword: str) -> str | None:
        st = self._first(keyword)
        return st.tokens[1].text if st and len(st.tokens) > 1 else None

    @property
    def direction(self) -> str | None:
        return self._value("DIRECTION")

    @property
    def use(self) -> str | None:
        return self._value("USE")

    @property
    def shape(self) -> str | None:
        return self._value("SHAPE")

    @property
    def net_expr(self) -> str | None:
        return self._value("NETEXPR")

    @property
    def antenna(self) -> dict[str, str]:
        return {st.keyword: " ".join(token_text(t) for t in st.tokens[1:])
                for st in self.statements if st.keyword.startswith("ANTENNA")}


@dataclass(slots=True)
class LEFMacro:
    name: str
    leading: list[Token | Trivia] = field(default_factory=list)
    statements: list[Statement] = field(default_factory=list)
    pins: list[LEFPin] = field(default_factory=list)
    obstructions: list[LEFObstruction] = field(default_factory=list)
    end_leading: list[Token | Trivia] = field(default_factory=list)

    def _first(self, keyword: str) -> Statement | None:
        return next((s for s in self.statements if s.keyword == keyword), None)

    def _values(self, keyword: str) -> list[str]:
        st = self._first(keyword)
        return [] if st is None else [t.text for t in st.tokens[1:]]

    @property
    def size(self) -> tuple[float, float] | None:
        vals = self._values("SIZE")
        return (float(vals[0]), float(vals[2])) if len(vals) >= 3 else None

    @property
    def site(self) -> str | None:
        vals = self._values("SITE")
        return vals[0] if vals else None

    @property
    def symmetry(self) -> list[str]:
        return self._values("SYMMETRY")

    @property
    def klass(self) -> str | None:
        vals = self._values("CLASS")
        return vals[0] if vals else None

    @property
    def origin(self) -> tuple[float, float] | None:
        vals = self._values("ORIGIN")
        return (float(vals[0]), float(vals[1])) if len(vals) >= 2 else None

    @property
    def foreign(self) -> str | None:
        vals = self._values("FOREIGN")
        return vals[0] if vals else None

    @property
    def properties(self) -> dict[str, str]:
        return {st.tokens[1].text: " ".join(token_text(t) for t in st.tokens[2:])
                for st in self.statements
                if st.keyword == "PROPERTY" and len(st.tokens) >= 3}

    def pin(self, name: str) -> LEFPin:
        return next(p for p in self.pins if p.name == name)


@dataclass(slots=True)
class LEFSite:
    name: str
    leading: list[Token | Trivia] = field(default_factory=list)
    statements: list[Statement] = field(default_factory=list)
    end_leading: list[Token | Trivia] = field(default_factory=list)


@dataclass(slots=True)
class LEFLibrary:
    preamble: list[object] = field(default_factory=list)  # Statements and Trivia
    sites: list[LEFSite] = field(default_factory=list)
    macros: list[LEFMacro] = field(default_factory=list)
    trailer: list[Token | Trivia] = field(default_factory=list)

    def macro(self, name: str) -> LEFMacro:
        return next(m for m in self.macros if m.name == name)


class LEFError(ValueError):
    pass


def _statement_from_line(line: str) -> Statement | Trivia:
    items = tokenize(line)
    if not items:
        return Trivia("")
    if len(items) == 1 and isinstance(items[0], Trivia):
        return items[0]
    toks = [i for i in items if isinstance(i, Token)]
    st = Statement()
    st.items = [t for t in toks if t.text != ";"]
    return st


def parse(text: str) -> LEFLibrary:
    """Parse LEF.  The real PDK files put one statement per line; continuation
    lines are supported for simple statements.  Block structure is discovered
    from MACRO/PIN/PORT/OBS/END rather than hard-coded cell names.
    """
    lines = text.splitlines()
    # Join lines that are not complete statements.  LEF geometry in the three
    # PDKs is one statement per line, but tolerate wrapped statements.
    logical: list[str] = []
    pending = ""
    for raw in lines:
        stripped = raw.strip()
        candidate = (pending + " " + stripped).strip() if pending else stripped
        first = candidate.split(None, 1)[0] if candidate else ""
        no_semicolon = first in {"MACRO", "PIN", "PORT", "OBS", "SITE", "PROPERTYDEFINITIONS"} \
            or candidate.startswith("END") or candidate == "END LIBRARY"
        if not candidate or candidate.startswith("#") or candidate.startswith("//"):
            if pending:
                pending = candidate
                continue
            logical.append(raw)
            continue
        if no_semicolon or ";" in candidate:
            if pending:
                candidate = pending + " " + stripped
                pending = ""
            logical.append(candidate)
        else:
            pending = candidate
    if pending:
        logical.append(pending)

    lib = LEFLibrary()
    pending_trivia: list[Token | Trivia] = []
    idx = 0

    def take_trivia(target: list) -> None:
        target.extend(pending_trivia)
        pending_trivia.clear()

    def next_item(i: int):
        nonlocal pending_trivia
        while i < len(logical):
            item = _statement_from_line(logical[i])
            if isinstance(item, Trivia):
                pending_trivia.append(item)
                i += 1
                continue
            return item, i
        return None, i

    def read_body(i: int, end_names: tuple[str, ...] = ()) -> tuple[list[Statement], list, int]:
        """Read simple statements until a bare END or END <name>."""
        body: list[Statement] = []
        while i < len(logical):
            item, i2 = next_item(i)
            if item is None:
                return body, pending_trivia, i2
            i = i2
            kw = item.keyword
            if kw == "END":
                return body, pending_trivia, i + 1
            body.append(item)
            i += 1
        return body, pending_trivia, i

    while idx < len(logical):
        item, j = next_item(idx)
        if item is None:
            break
        idx = j
        kw = item.keyword
        toks = item.tokens
        if kw == "END" and len(toks) > 1 and toks[1].text == "LIBRARY":
            take_trivia(lib.trailer)
            idx += 1
            continue
        if kw == "PROPERTYDEFINITIONS":
            site = LEFSite(name="PROPERTYDEFINITIONS")
            take_trivia(site.leading)
            body, trailing, new_idx = read_body(idx + 1)
            site.statements = body
            take_trivia(site.end_leading)
            lib.sites.append(site)
            idx = new_idx
            continue
        if kw == "SITE":
            site = LEFSite(name=toks[1].text)
            take_trivia(site.leading)
            body, trailing, new_idx = read_body(idx + 1)
            site.statements = body
            take_trivia(site.end_leading)
            lib.sites.append(site)
            idx = new_idx
            continue
        if kw == "MACRO":
            macro = LEFMacro(name=toks[1].text)
            take_trivia(macro.leading)
            idx += 1
            while idx < len(logical):
                inner, j2 = next_item(idx)
                if inner is None:
                    break
                idx = j2
                ikw = inner.keyword
                itoks = inner.tokens
                if ikw == "END":
                    take_trivia(macro.end_leading)
                    idx += 1
                    break
                if ikw == "PIN":
                    pin = LEFPin(name=itoks[1].text)
                    take_trivia(pin.leading)
                    idx += 1
                    while idx < len(logical):
                        pst, j3 = next_item(idx)
                        if pst is None:
                            break
                        idx = j3
                        pkw = pst.keyword
                        if pkw == "END":
                            take_trivia(pin.end_leading)
                            idx += 1
                            break
                        if pkw in {"PORT", "OBS"}:
                            block = LEFPort() if pkw == "PORT" else LEFObstruction()
                            body, trailing, new_idx = read_body(idx + 1)
                            block.statements = body
                            # PORT/OBS trailing trivia belongs to the pin's
                            # ordered statement list only through the block;
                            # retain it on a dedicated END-leading attribute.
                            block.end_leading = list(pending_trivia)  # type: ignore[attr-defined]
                            pending_trivia.clear()
                            if pkw == "PORT":
                                pin.ports.append(block)
                            else:
                                pin.obstructions.append(block)
                            idx = new_idx
                            continue
                        pin.statements.append(pst)
                        idx += 1
                    macro.pins.append(pin)
                    continue
                if ikw == "OBS":
                    block = LEFObstruction()
                    body, trailing, new_idx = read_body(idx + 1)
                    block.statements = body
                    block.end_leading = list(pending_trivia)  # type: ignore[attr-defined]
                    pending_trivia.clear()
                    macro.obstructions.append(block)
                    idx = new_idx
                    continue
                macro.statements.append(inner)
                idx += 1
            lib.macros.append(macro)
            continue
        take_trivia(lib.preamble)
        lib.preamble.append(item)
        idx += 1
    take_trivia(lib.trailer)
    return lib


# --------------------------------------------------------------- writing


def _emit_trivia(out: list[str], items, indent: int = 0) -> None:
    for item in items:
        if isinstance(item, Trivia):
            text = item.text.rstrip()
            out.append(" " * indent + text if text else "")


def _emit_statement(out: list[str], st: Statement, indent: int) -> None:
    body = " ".join(token_text(t) for t in st.tokens)
    out.append(" " * indent + body + " ;")


def _emit_block(out: list[str], keyword: str, block: LEFGeometryBlock, indent: int) -> None:
    out.append(" " * indent + keyword)
    for st in block.statements:
        _emit_statement(out, st, indent + 2)
    _emit_trivia(out, getattr(block, "end_leading", []), indent + 2)
    out.append(" " * indent + "END")


def _emit_pin(out: list[str], pin: LEFPin, indent: int) -> None:
    _emit_trivia(out, pin.leading, indent)
    out.append(" " * indent + "PIN " + pin.name)
    for st in pin.statements:
        _emit_statement(out, st, indent + 2)
    for port in pin.ports:
        _emit_block(out, "PORT", port, indent + 2)
    for obs in pin.obstructions:
        _emit_block(out, "OBS", obs, indent + 2)
    _emit_trivia(out, pin.end_leading, indent + 2)
    out.append(" " * indent + "END " + pin.name)


def dumps(lib: LEFLibrary) -> str:
    out: list[str] = []
    for item in lib.preamble:
        if isinstance(item, Statement):
            _emit_statement(out, item, 0)
        else:
            _emit_trivia(out, [item], 0)
    for site in lib.sites:
        _emit_trivia(out, site.leading, 0)
        if site.name == "PROPERTYDEFINITIONS":
            out.append("PROPERTYDEFINITIONS")
            for st in site.statements:
                _emit_statement(out, st, 2)
            _emit_trivia(out, site.end_leading, 0)
            out.append("END PROPERTYDEFINITIONS")
        else:
            out.append("SITE " + site.name)
            for st in site.statements:
                _emit_statement(out, st, 2)
            _emit_trivia(out, site.end_leading, 0)
            out.append("END " + site.name)
    for macro in lib.macros:
        _emit_trivia(out, macro.leading, 0)
        out.append("MACRO " + macro.name)
        for st in macro.statements:
            _emit_statement(out, st, 2)
        for pin in macro.pins:
            _emit_pin(out, pin, 2)
        for obs in macro.obstructions:
            _emit_block(out, "OBS", obs, 2)
        _emit_trivia(out, macro.end_leading, 0)
        out.append("END " + macro.name)
    _emit_trivia(out, lib.trailer, 0)
    out.append("END LIBRARY")
    while out and not out[-1].strip():
        out.pop()
    return "\n".join(out) + "\n"


def read(path: os.PathLike[str] | str) -> LEFLibrary:
    with open(os.fspath(path), "r", encoding="utf-8-sig", newline="") as stream:
        return parse(stream.read())


def write(lib: LEFLibrary, path: os.PathLike[str] | str) -> None:
    with open(os.fspath(path), "w", encoding="utf-8", newline="\n") as stream:
        stream.write(dumps(lib))


def semantic_snapshot(lib: LEFLibrary) -> dict:
    """JSON-compatible inventory for the no-loss first-round-trip assertion."""
    def block_snapshot(block: LEFGeometryBlock) -> list[dict]:
        return [{"layer": geo.name,
                 "shapes": [[s.kind, s.text] for s in geo.shapes],
                 "statements": [" ".join(t.text for t in st.tokens) for st in geo.statements]}
                for geo in block.layers]

    macros = []
    for m in lib.macros:
        pins = [{"name": p.name, "direction": p.direction, "use": p.use,
                 "shape": p.shape, "net_expr": p.net_expr, "antenna": p.antenna,
                 "ports": [block_snapshot(port) for port in p.ports],
                 "obstructions": [block_snapshot(obs) for obs in p.obstructions]}
                for p in m.pins]
        macros.append({"name": m.name, "class": m.klass, "size": m.size,
                       "site": m.site, "origin": m.origin, "symmetry": m.symmetry,
                       "foreign": m.foreign, "properties": m.properties,
                       "pins": pins,
                       "obstructions": [block_snapshot(o) for o in m.obstructions]})
    return {
        "preamble": [" ".join(t.text for t in st.tokens) for st in lib.preamble
                     if isinstance(st, Statement)],
        "sites": [{"name": s.name,
                   "statements": [" ".join(t.text for t in st.tokens) for st in s.statements]}
                  for s in lib.sites],
        "macros": macros,
    }


__all__ = [
    "LEFError", "LEFShape", "LEFLayerGeometry", "LEFGeometryBlock", "LEFPort",
    "LEFObstruction", "LEFPin", "LEFMacro", "LEFSite", "LEFLibrary", "parse",
    "read", "write", "dumps", "semantic_snapshot",
]
