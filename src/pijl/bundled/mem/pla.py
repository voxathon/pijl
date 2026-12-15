"""A PLA's table: Berkeley espresso's .pla text, read into the two planes. No pyglet,
no numpy, so headless pijl and the SV export use it too.

A table is one product term a line: the inputs, then the outputs.

    .i 9               # (optional) input bits: must match the part's
    .o 4               # (optional) output bits: must match the part's
    01100 --- -  1001  # R-type
    00000 --- -  1110  # LOAD
    .e                 # (optional) the end: the rest is ignored

Inputs: 1 or 0 is a bit the term needs; - (or x) is a bit it doesn't care about.
Outputs: 1 means the term drives that output; 0, - and ~ mean it doesn't. Both sides
are written like binary numbers, most significant bit first: the leftmost input
character is in[ibits-1], the rightmost in[0]; the same for out. Spaces and _ are for
reading only, anywhere in a row. # and // start comments. .p (the term count), .ilb
and .ob (names), and .type f are accepted and otherwise ignored; any other .type is
refused (a PLA here is an ON-set: an output is 1 when any of its terms is).

Evaluation follows SystemVerilog, so the SV export (one `==` a term, one `|` an
output) simulates the same: a term is 0 if a known input bit it needs differs, else X
if one of them is X or Z, else 1. An output is 1 if any of its terms is 1, else X if
any is X, else 0.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_SPACE = re.compile(r"[\s_]+")
_COMMENT = re.compile(r"#.*$|//.*$")
_IGNORED = (".p", ".ilb", ".ob", ".phase", ".pair", ".symbolic", ".mv", ".label")


@dataclass
class Planes:
    """A parsed table. Each term is (care, want, drive), bit masks over in / in / out:
    the term is 1 when in & care == want, and drives the outputs set in drive."""

    ibits: int
    obits: int
    care: list[int] = field(default_factory=list)
    want: list[int] = field(default_factory=list)
    drive: list[int] = field(default_factory=list)
    lines: list[int] = field(default_factory=list)  # each term's source line (1-based)
    errors: list[tuple[int, str]] = field(default_factory=list)  # (line, message)
    declared: tuple[int | None, int | None] = (None, None)  # .i / .o, if the text says

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def terms(self) -> int:
        return len(self.care)

    def fired(self, value: int) -> list[int]:
        """The terms that are 1 for a known input value."""
        return [
            t for t, (c, w) in enumerate(zip(self.care, self.want)) if value & c == w
        ]

    def out(self, value: int) -> int:
        """The outputs for a known input value."""
        o = 0
        for t in self.fired(value):
            o |= self.drive[t]
        return o


def declared(text: str) -> tuple[int | None, int | None]:
    """The .i and .o a table's text says (None for each it doesn't)."""
    i = o = None
    for raw in text.split("\n"):
        line = _COMMENT.sub("", raw).strip()
        if line in (".e", ".end"):
            break
        words = line.split()
        if len(words) == 2 and words[0] in (".i", ".o") and words[1].isdigit():
            if words[0] == ".i":
                i = int(words[1])
            else:
                o = int(words[1])
    return i, o


def parse(text: str, ibits: int, obits: int) -> Planes:
    """Read a table for a part with `ibits` inputs and `obits` outputs. Problems go in
    .errors (a line's own, or line 0 for the whole table); good rows are still read."""
    p = Planes(ibits, obits, declared=declared(text))
    for want_n, have_n, what in (
        (p.declared[0], ibits, "input"),
        (p.declared[1], obits, "output"),
    ):
        if want_n is not None and want_n != have_n:
            p.errors.append(
                (0, f"the table says {want_n} {what} bits; this PLA has {have_n}")
            )
    for n, raw in enumerate(text.split("\n"), 1):
        line = _COMMENT.sub("", raw).strip()
        if not line:
            continue
        if line.startswith("."):
            words = line.split()
            head = words[0]
            if head in (".e", ".end"):
                break
            if head in (".i", ".o"):
                if len(words) != 2 or not words[1].isdigit():
                    p.errors.append((n, f"{head} takes one number"))
                continue
            if head == ".type":
                if words[1:] != ["f"]:
                    p.errors.append((n, "only .type f (the ON-set) is supported"))
                continue
            if head not in _IGNORED:
                p.errors.append((n, f"unknown directive {head}"))
            continue
        row = _SPACE.sub("", line)
        if len(row) != ibits + obits:
            p.errors.append(
                (n, f"{len(row)} characters; a row here is {ibits} in + {obits} out")
            )
            continue
        ins, outs = row[:ibits], row[ibits:]
        bad = next((ch for ch in ins if ch not in "01-xX"), None)
        if bad is not None:
            p.errors.append((n, f"input {bad!r}: inputs are 0, 1 or -"))
            continue
        bad = next((ch for ch in outs if ch not in "01-~"), None)
        if bad is not None:
            p.errors.append(
                (n, f"output {bad!r}: outputs are 1, or 0 / - / ~ for not driven")
            )
            continue
        care = want = drive = 0
        for ch in ins:  # (most significant first)
            care, want = care << 1 | (ch in "01"), want << 1 | (ch == "1")
        for ch in outs:
            drive = drive << 1 | (ch == "1")
        p.care.append(care)
        p.want.append(want)
        p.drive.append(drive)
        p.lines.append(n)
    return p


def row_text(care: int, want: int, drive: int, ibits: int, obits: int) -> str:
    ins = "".join("-" if not care >> b & 1 else "1" if want >> b & 1 else "0"
                  for b in range(ibits - 1, -1, -1))  # fmt: skip
    outs = "".join("1" if drive >> b & 1 else "0" for b in range(obits - 1, -1, -1))
    return f"{ins} {outs}"


def espresso(p: Planes) -> str:
    """The table as a plain espresso .pla file (comments and spacing not kept)."""
    rows = [
        row_text(c, w, d, p.ibits, p.obits) for c, w, d in zip(p.care, p.want, p.drive)
    ]
    return (
        "\n".join([f".i {p.ibits}", f".o {p.obits}", f".p {len(rows)}", *rows, ".e"])
        + "\n"
    )


def sv(p: Planes, din: str, dout: str, name: str) -> list[str]:
    """SystemVerilog for the planes: a wire a term, an OR of terms an output."""
    if not p.terms:
        return ["// a PLA with no terms: every output 0", f"assign {dout} = '0;"]
    t, ib, ob = p.terms, p.ibits, p.obits
    lines = [f"wire [{t - 1}:0] {name}_t;  // the AND plane: one wire a product term"]
    for k, (c, w) in enumerate(zip(p.care, p.want)):
        lines.append(f"assign {name}_t[{k}] = ({din} & {ib}'h{c:x}) == {ib}'h{w:x};")
    bits = []
    for b in range(ob - 1, -1, -1):  # (the OR plane, msb first in the concatenation)
        mask = sum(1 << k for k in range(t) if p.drive[k] >> b & 1)
        bits.append(f"|({name}_t & {t}'h{mask:x})" if mask else "1'b0")
    lines.append(
        f"assign {dout} = {{{', '.join(bits)}}};"
        if ob > 1
        else f"assign {dout} = {bits[0]};"
    )
    return lines
