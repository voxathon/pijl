"""Conservative translation of Magic DRC source rules.

This module reads text supplied by a caller; it never opens or modifies a PDK.
Only syntax whose geometry semantics are implemented by :mod:`drc.engine` is
exported.  Other rules are returned as structured unsupported entries rather
than silently becoming a weaker check.  Generated PDK decks are checked in, so
normal checking does not require Magic or an installed PDK.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
import shlex

from .engine import Deck, Rule, dump_deck


@dataclass(frozen=True)
class UnsupportedMagicRule:
    line: int
    syntax: str
    reason: str

    def as_dict(self) -> dict[str, object]:
        return {"line": self.line, "syntax": self.syntax, "reason": self.reason}


@dataclass(frozen=True)
class Translation:
    deck: Deck
    unsupported: tuple[UnsupportedMagicRule, ...]
    source_rules: int
    active_rules: int = 0

    def as_dict(self) -> dict[str, object]:
        return {
            "deck": self.deck.as_dict(),
            "source_rules": self.source_rules,
            "active_rules": self.active_rules,
            "total_rules": self.source_rules + self.active_rules,
            "unsupported": [u.as_dict() for u in self.unsupported],
        }


# Magic keywords with no geometric check in the current engine.  In particular
# cif* rules require derived layers and are not approximated as drawn rules.
_UNSUPPORTED_KINDS = {
    "angles", "cifminwidth", "cifspacing", "cifwidth",
    "edge4way", "exact_overlap", "maxwidth",
    "area_overlap", "contact", "no_overlap",
}
_QUALIFIERS = {
    "touching_ok", "touching_illegal", "surround_ok", "absence_ok",
    "absence_okay", "absence_illegal", "directional", "corner_ok",
    "bend_illegal", "bend_ok", "manhattan_dist", "angles",
}


def _logical_lines(text: str) -> list[tuple[int, str]]:
    """Return uncommented logical lines and their first source line number."""
    out: list[tuple[int, str]] = []
    buf = ""
    first = 0
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if not buf:
            first = lineno
        if line.endswith("\\"):
            buf += line[:-1] + " "
            continue
        out.append((first, buf + line))
        buf = ""
    if buf:
        out.append((first, buf))
    return out


def _selector(token: str) -> str:
    # Plane suffixes (/a, /m1, ...) select a contact image and are retained:
    # the active-plane contact tile has its raw-cut footprint, while the CIF
    # layer of the same name may include grow/shrink operations.
    token = token.strip()
    if token.startswith("(") and ")" in token:
        close = token.index(")")
        token = token[1:close] + token[close + 1:]
    return token


def _rule_name(message: str, line: int, used: set[str]) -> str:
    ids = re.findall(r"\(([A-Za-z][A-Za-z0-9_./+-]*)\)", message)
    base = ids[-1] if ids else f"magic.{line}"
    name = base
    serial = 2
    while name in used:
        name = f"{base}#{serial}"
        serial += 1
    used.add(name)
    return name



def magic_aliases(text: str) -> dict[str, tuple[str, ...]]:
    """Extract Magic aliases, retaining plane suffixes and unions."""
    result: dict[str, tuple[str, ...]] = {}
    active = False
    for raw in text.splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped == "aliases":
            active = True
            continue
        if active and not raw[:1].isspace():
            break
        if active:
            fields = stripped.split()
            result[fields[0]] = tuple(fields[1].split(","))
    return result


def translate_magic_drc(text: str, *, scalefactor: int,
                        name: str = "magic.translated") -> Translation:
    """Translate supported DRC statements to integer nanometres.

    ``scalefactor`` is Magic's DRC scalefactor in internal units per micron
    (10 for sky130A and IHP, 50 for gf180mcuD).  One source unit is one
    nanometre in all three decks; values must be exactly
    representable in nm; rounding a design rule would change its meaning.
    Areas are converted to nm^2.  Unsupported syntax is reported with its
    original source line and is never included in the returned deck.
    """
    if scalefactor <= 0:
        raise ValueError("scalefactor must be positive")
    unit = 1
    rules: list[Rule] = []
    unsupported: list[UnsupportedMagicRule] = []
    used: set[str] = set()
    source_rules = 0
    scope: tuple[str, str] = ("", "")
    for lineno, line in _logical_lines(text):
        try:
            tokens = shlex.split(line + ("\"" if line.count(chr(34)) % 2 else ""))
        except ValueError as exc:
            raise ValueError(f"Magic DRC line {lineno}: {exc}") from exc
        if not tokens:
            continue
        kind = tokens[0].lower()
        if kind == "cifmaxwidth" and (not name.startswith("sky130") or not any(
                plane in line for plane in ("dptap_missing", "ptap_missing", "ntap_missing", "nwell_missing_tap"))):
            unsupported.append(UnsupportedMagicRule(
                lineno, line, "Magic cifmaxwidth is not implemented by the geometry engine"))
            source_rules += 1
            continue
        if kind == "cifmaxwidth":
            # CIFMAXWIDTH 0 bend_illegal checks an already derived error
            # plane for presence.  Nonzero width and other qualifiers retain
            # their distinct, currently unsupported geometry semantics.
            if len(tokens) < 4 or tokens[2] != "0" or tokens[3] != "bend_illegal":
                unsupported.append(UnsupportedMagicRule(
                    lineno, syntax if 'syntax' in locals() else line,
                    "only Magic cifmaxwidth 0 bend_illegal presence is implemented"))
                continue
            kind = "presence"
        if kind in {"exception", "exemption"}:
            if len(tokens) != 2:
                raise ValueError(f"Magic DRC line {lineno}: malformed {kind} scope")
            scope = ("", "") if tokens[1] == "none" else (kind, "MASKHINTS_" + tokens[1])
            continue
        if kind not in {"width", "spacing", "surround", "area", "overhang", "extend", "widespacing", "rect_only", "presence"} | _UNSUPPORTED_KINDS:
            continue
        source_rules += 1
        syntax = line if len(line) <= 240 else line[:237] + "..."
        message = ""
        # shlex removes quotes; recover the message from the original line.
        quoted = re.findall(r'"([^"\\]*(?:\\.[^"\\]*)*)"', line)
        if quoted:
            message = quoted[-1]
        if kind in _UNSUPPORTED_KINDS:
            unsupported.append(UnsupportedMagicRule(
                lineno, syntax, f"Magic {kind} is not implemented by the geometry engine"))
            continue
        reason = ""
        if kind == "extend" and "exclusive" in tokens:
            unsupported.append(UnsupportedMagicRule(lineno, syntax, "Magic exclusive extension is not implemented by the geometry engine"))
            continue
        if kind == "area":
            if len(tokens) < 3:
                reason = "missing area layer/value"
            else:
                selectors = [_selector(tokens[1])]
                nums = [tokens[2], tokens[3]] if len(tokens) > 3 and tokens[3].isdigit() else [tokens[2]]
                extras = tokens[1 + len(nums) + 1:]
        else:
            nlayers = 1 if kind in {"width", "maxwidth", "rect_only", "presence"} else 2
            if len(tokens) < nlayers + 2:
                reason = "missing layer/value operands"
                selectors, nums, extras = [], [], []
            else:
                selectors = [_selector(t) for t in tokens[1:1 + nlayers]]
                end = 1 + nlayers
                nums = [tokens[end]]
                end += 1
                if kind == "surround" and end < len(tokens) and tokens[end].isdigit():
                    nums.append(tokens[end])
                    end += 1
                extras = tokens[end:]
        if reason:
            unsupported.append(UnsupportedMagicRule(lineno, syntax, reason))
            continue
        try:
            values = [int(v) for v in nums]
        except ValueError:
            unsupported.append(UnsupportedMagicRule(lineno, syntax, "non-integer rule value"))
            continue
        if kind == "rect_only":
            nums = ["0"]
        if kind == "widespacing":
            if len(tokens) < 5:
                reason = "missing widespacing operands"
                unsupported.append(UnsupportedMagicRule(lineno, syntax, reason))
                continue
            selectors = [_selector(tokens[1]), _selector(tokens[3])]
            nums = [tokens[2], tokens[4]]
            extras = tokens[5:]
        if kind == "extend" and "exclusive" in extras:
            unsupported.append(UnsupportedMagicRule(lineno, syntax, "Magic exclusive extension is not implemented by the geometry engine"))
            continue
        qualifiers = [t for t in extras if t in _QUALIFIERS]
        positional = [t for t in extras if t not in _QUALIFIERS and not t.startswith('"')]
        # Message text remains in extras after shlex.  It is the last token and
        # normally contains spaces; discard it from conditional-selector tests.
        if positional and quoted and positional[-1] == quoted[-1]:
            positional.pop()
        if positional:
            unsupported.append(UnsupportedMagicRule(
                lineno, syntax, "conditional Magic selectors are not implemented: " + ",".join(positional)))
            continue
        if any(q in qualifiers for q in ("corner_ok", "surround_ok", "absence_ok", "absence_okay", "angles", "manhattan_dist")):
            unsupported.append(UnsupportedMagicRule(
                lineno, syntax, "qualifier semantics are not implemented: " + ",".join(qualifiers)))
            continue
        if any(s.startswith("~") or "~" in s for s in selectors):
            unsupported.append(UnsupportedMagicRule(lineno, syntax, "negated selectors are not implemented"))
            continue
        converted = [values[0] * unit * unit] if kind == "area" else [values[0] * unit]
        if len(values) > 1:
            converted.append(values[1] * unit)
        rule_name = _rule_name(message, lineno, used)
        if (kind == "overhang" and selectors[0].startswith("*poly")
                and selectors[1] == "allfetsnonnat" and name.startswith("gf180mcu")):
            # DRCtech.c:drcOverhang installs a multi-plane triggered check:
            # non-fet active paint is required on the active plane.  Without
            # this context a two-layer enclosure approximation would invent
            # channel-side checks.  The resolver keeps the plane explicit.
            selectors.append("allactivenonfet/a")
        rules.append(Rule(
            name=rule_name, kind=kind, layers=tuple(selectors),
            value=converted[0], value2=converted[1] if len(converted) > 1 else 0,
            qualifier=qualifiers[0] if qualifiers else "", message=message,
            scope=scope, mask_hint_regions=(scope[1],) if scope[0] else (),
        ))
    return Translation(Deck(name, rules), tuple(unsupported), source_rules, len(rules) + len(unsupported))


def translated_text(translation: Translation) -> str:
    """Readable deck plus explicit coverage comments (comments do not skip checks)."""
    text = dump_deck(translation.deck)
    text += (f"# source_rules={translation.source_rules}; "
             f"translated={len(translation.deck.rules)}; "
             f"unsupported={len(translation.unsupported)}\n")
    for item in translation.unsupported:
        text += f"# unsupported line {item.line}: {item.reason}; {item.syntax}\n"
    return text


__all__ = ["Translation", "MagicTranslation", "UnsupportedMagicRule", "translate_magic_drc", "translated_text", "format_deck_module"]




def format_deck_module(result: Translation, *, source: str,
                       source_sha256: str, function_name: str = "deck") -> str:
    """Render a deterministic checked-in Python snapshot of *result*.

    This is a development helper, not a runtime PDK dependency. The generated
    module includes executable rules and the excluded-source report.
    """
    lines = [
        '"""Magic-derived DRC subset; do not edit values by hand.',
        '', f'Source: {source}', f'SHA256: {source_sha256}',
        f'Source statements: {result.source_rules}; translated: {len(result.deck.rules)}; excluded: {len(result.unsupported)}.',
        '"""', 'from .engine import parse_deck, dump_deck', 'from .magic import UnsupportedMagicRule', '',
        f'_SOURCE = {source!r}', f'_SOURCE_SHA256 = {source_sha256!r}',
        f'_DECK = parse_deck({dump_deck(result.deck)!r})',
        f'_UNSUPPORTED = {result.unsupported!r}', '',
        f'def {function_name}():',
        '    """Return an independent immutable-rule deck."""',
        '    return parse_deck(dump_deck(_DECK))', '',
        'def unsupported_rules():',
        '    """Return (line, reason) for source statements not executed."""',
        '    return [(u.line, u.reason) for u in _UNSUPPORTED]', '',
        'def source_report():',
        '    """Return source provenance and explicit translation coverage."""',
        '    return {"source": _SOURCE, "source_sha256": _SOURCE_SHA256,',
        f'            "source_statements": {result.source_rules},',
        '            "translated": len(_DECK.rules), "excluded": len(_UNSUPPORTED),',
        '            "unsupported": unsupported_rules()}', '',
    ]
    return "\n".join(lines)


MagicTranslation = Translation
