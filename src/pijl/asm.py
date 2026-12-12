"""pijl's assembler: the instruction set is yours, defined by rules in the source.

A source file says what its instructions mean and then uses them:

    #ruledef {
        nop                 => 0x00
        lda #{value: u8}    => 0x10 @ value
        lda {addr: u16}     => 0x11 @ addr
        add {r: reg}        => 0b0010 @ 0b00 @ r
        jmp {addr: u16}     => 0x40 @ addr
        bne {to}            => 0x50 @ (to - $ - 2)`8   ; relative to the next one
    }
    #subruledef reg {
        a => 0b00
        b => 0b01
    }

    start:
        lda #'A'
        add b
        jmp start
    msg:
        #d "hi\n", 0

The ideas (borrowed from customasm, which does this far more thoroughly):

  - A rule is `pattern => output`. The pattern is the instruction as written, with
    {name} slots for operands; the output is an expression for its bits. Matching
    ignores letter case and how much space sits between punctuation. Rules are tried
    in order and the first that fits wins, so put short forms before long ones.
  - A slot may have a type: {v: u8} takes 0..255, {v: s8} -128..127, {v: i8} either,
    as 8 bits (any width 1..64). A slot typed with a #subruledef's name matches one
    of its patterns, and its value is that rule's output: handy for registers. An
    untyped slot is any expression, unsized: give it a size where it's used.
  - Values have sizes. 0x1F is 8 bits (4 per hex digit), 0b101 3 bits; decimals,
    labels and arithmetic are unsized. a @ b joins sized values, a's bits on top.
    x`8 sizes a value (an error if it doesn't fit in 8 bits, signed or unsigned);
    x[7:4] takes bits 7 down to 4 (sized, never an error). Arithmetic is
    + - * / % << >> & | ^ ~, with C's precedence; @ binds loosest.
  - An instruction's output must be a whole number of words (#bits, default: the
    memory's data width). Addresses count words. $ is the address the current line
    starts at.
  - Labels are `name:`; `.name:` is local to the label before it. `name = expr` is a
    constant. Comments start with ; or //.
  - Directives: #bits n, #addr a (go to address a), #align n, #res n (n zero
    words), #d a, b, ... (sized values and "strings", 8 bits a character, joined),
    #d8 / #d16 / #d32 / #d64 a, b, ... (each item that many bits).
  - #include "file" reads another file in its place (relative to the including
    file; see assemble's `include`).
  - #macro pattern ... #endmacro defines a macro: a line matching the pattern (the
    same {slot} patterns as rules, untyped) is replaced by the body, with each
    {slot} in it replaced by what it matched and {@} by a number unique to this
    use (for labels: .loop{@}:). Macros are tried before rules, may use other
    macros, and are defined before they're used.

Labels used before they're defined are found by assembling again until every
address stays put. Nothing here raises on a bad source: assemble() returns the
errors, each with its line, alongside whatever it could build.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

MAX_PASSES = 16
MAX_SIZE = 1 << 24  # words: anything bigger is surely a mistake (#addr 0xFFFFFFFF)

# ---- values and errors ------------------------------------------------------------------


class AsmError(Exception):
    """A problem with one line (the assembler attaches the line)."""


class Unknown(AsmError):
    """A name with no value yet (a label further down, on an early pass)."""


@dataclass(frozen=True)
class Val:
    """A number and how many bits it is, if it's sized. `value` keeps its sign: the
    bits are its two's complement, `width` of them."""

    value: int
    width: int | None = None

    def bits(self) -> int:
        assert self.width is not None
        return self.value & ((1 << self.width) - 1)


def fits(value: int, width: int, kind: str = "i") -> bool:
    """Does `value` fit in `width` bits, as unsigned (u), signed (s) or either (i)?"""
    lo_s, hi_s, hi_u = -(1 << (width - 1)), (1 << (width - 1)) - 1, (1 << width) - 1
    if kind == "u":
        return 0 <= value <= hi_u
    if kind == "s":
        return lo_s <= value <= hi_s
    return lo_s <= value <= hi_u


# ---- expressions ------------------------------------------------------------------------

_TOKEN = re.compile(
    r"""\s*(?:
        (?P<num>0[xX][0-9a-fA-F_]+|0[bB][01_]+|0[oO][0-7_]+|\d[\d_]*)
      | (?P<chr>'(?:\\.|[^'\\])')
      | (?P<str>"(?:\\.|[^"\\])*")
      | (?P<name>\.?[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)
      | (?P<op><<|>>|[-+*/%&|^~@()\[\]:`$,])
    )""",
    re.VERBOSE,
)

BINARY = {  # operator -> precedence (higher binds tighter)
    "@": 1, "|": 2, "^": 3, "&": 4, "<<": 5, ">>": 5, "+": 6, "-": 6, "*": 7, "/": 7, "%": 7,
}  # fmt: skip
UNARY_PREC = 8

_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "\\": "\\", '"': '"', "'": "'"}


def unescape(body: str) -> str:
    out, i = [], 0
    while i < len(body):
        c = body[i]
        if c == "\\" and i + 1 < len(body):
            n = body[i + 1]
            if n == "x" and i + 3 < len(body) + 1:
                try:
                    out.append(chr(int(body[i + 2 : i + 4], 16)))
                    i += 4
                    continue
                except ValueError:
                    raise AsmError(f"bad escape \\x{body[i + 2 : i + 4]}") from None
            if n not in _ESCAPES:
                raise AsmError(f"unknown escape \\{n}")
            out.append(_ESCAPES[n])
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def tokenize(text: str) -> list[tuple[str, str]]:
    toks, pos = [], 0
    text = text.rstrip()
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m or m.end() == pos:
            raise AsmError(f"can't read {text[pos:].strip()[:20]!r}")
        kind = m.lastgroup
        toks.append((kind, m.group(kind)))
        pos = m.end()
    return toks


def _number(tok: str) -> Val:
    t = tok.replace("_", "")
    if t[:2] in ("0x", "0X"):
        return Val(int(t, 16), 4 * len(t[2:]))
    if t[:2] in ("0b", "0B"):
        return Val(int(t, 2), len(t[2:]))
    if t[:2] in ("0o", "0O"):
        return Val(int(t, 8), 3 * len(t[2:]))
    return Val(int(t))


class _Parser:
    """Pratt parser: tokens -> a tree of tuples, evaluated later (labels change)."""

    def __init__(self, toks: list[tuple[str, str]]) -> None:
        self.toks, self.i = toks, 0

    def peek(self) -> tuple[str, str] | None:
        return self.toks[self.i] if self.i < len(self.toks) else None

    def take(self, value: str | None = None) -> tuple[str, str]:
        t = self.peek()
        if t is None:
            raise AsmError("the expression ends too soon" if value is None else f"expected {value!r}")
        if value is not None and t[1] != value:
            raise AsmError(f"expected {value!r}, not {t[1]!r}")
        self.i += 1
        return t

    def expr(self, prec: int = 0):
        node = self.unary()
        while True:
            t = self.peek()
            if t is None or t[0] != "op":
                return node
            op = t[1]
            if op in BINARY and BINARY[op] > prec:
                self.i += 1
                node = ("bin", op, node, self.expr(BINARY[op]))
            elif prec >= UNARY_PREC:
                return node  # (-x`8 is (-x)`8: postfix applies after the sign)
            elif op == "[":
                self.i += 1
                hi = self.expr()
                self.take(":")
                lo = self.expr()
                self.take("]")
                node = ("slice", node, hi, lo)
            elif op == "`":
                self.i += 1
                kind, size = self.take()
                if kind != "num":
                    raise AsmError("` is followed by a size: x`8")
                node = ("size", node, _number(size).value)
            else:
                return node

    def unary(self):
        kind, tok = self.take()
        if kind == "op" and tok in ("-", "~", "+"):
            tag = "neg" if tok == "-" else "not" if tok == "~" else "pos"
            return (tag, self.expr(UNARY_PREC))
        if kind == "op" and tok == "(":
            node = self.expr()
            self.take(")")
            return node
        if kind == "op" and tok == "$":
            return ("here",)
        if kind == "num":
            return ("num", _number(tok))
        if kind == "chr":
            ch = unescape(tok[1:-1])
            if len(ch) != 1:
                raise AsmError(f"{tok} is not one character")
            return ("num", Val(ord(ch), 8))
        if kind == "name":
            return ("name", tok)
        if kind == "str":
            raise AsmError("a string only goes in #d")
        raise AsmError(f"unexpected {tok!r}")


def parse_expr(text: str):
    """Text -> a tree (AsmError if it isn't one complete expression)."""
    p = _Parser(tokenize(text))
    if not p.toks:
        raise AsmError("an empty expression")
    node = p.expr()
    if p.peek() is not None:
        raise AsmError(f"unexpected {p.peek()[1]!r}")
    return node


@dataclass
class Env:
    """What names mean while evaluating."""

    here: int = 0
    params: dict[str, Val] = field(default_factory=dict)
    names: dict[str, int] = field(default_factory=dict)  # labels and constants
    scope: str = ""  # the last global label (for .local names)
    guess: bool = False  # unknown names read as 0 (an early pass)
    guessed: bool = False  # ... and one did


def full_name(name: str, scope: str) -> str:
    return scope + name if name.startswith(".") else name


def evaluate(node, env: Env) -> Val:
    tag = node[0]
    if tag == "num":
        return node[1]
    if tag == "here":
        return Val(env.here)
    if tag == "name":
        name = node[1]
        if name in env.params:
            return env.params[name]
        key = full_name(name, env.scope)
        if key in env.names:
            return Val(env.names[key])
        if env.guess:
            env.guessed = True
            return Val(0)
        raise Unknown(f"{name!r} isn't defined")
    if tag == "neg":
        return Val(-evaluate(node[1], env).value)
    if tag == "pos":
        return Val(evaluate(node[1], env).value)
    if tag == "not":
        v = evaluate(node[1], env)
        return Val(~v.value & ((1 << v.width) - 1), v.width) if v.width else Val(~v.value)
    if tag == "slice":
        v = evaluate(node[1], env)
        hi, lo = evaluate(node[2], env).value, evaluate(node[3], env).value
        if not 0 <= lo <= hi < 1 << 12:
            raise AsmError(f"[{hi}:{lo}] isn't a bit range (high:low)")
        w = hi - lo + 1
        return Val((v.value >> lo) & ((1 << w) - 1), w)
    if tag == "size":
        v, w = evaluate(node[1], env), node[2]
        if not 1 <= w <= 4096:
            raise AsmError(f"`{w} isn't a size")
        if not fits(v.value, w) and not env.guessed:
            raise AsmError(f"{v.value} doesn't fit in {w} bits")
        return Val(v.value, w)
    if tag == "bin":
        op = node[1]
        a, b = evaluate(node[2], env), evaluate(node[3], env)
        if op == "@":
            if a.width is None or b.width is None:
                which = node[2] if a.width is None else node[3]
                raise AsmError(f"@ joins sized values: give {_show(which)} a size, like x`8")
            return Val((a.bits() << b.width) | b.bits(), a.width + b.width)
        x, y = a.value, b.value
        if op in ("/", "%") and y == 0:
            if env.guessed:
                return Val(0)
            raise AsmError("division by zero")
        if op in ("<<", ">>") and not 0 <= y < 4096:
            raise AsmError(f"can't shift by {y}")
        result = {
            "+": lambda: x + y, "-": lambda: x - y, "*": lambda: x * y,
            "/": lambda: int(x / y), "%": lambda: x - int(x / y) * y,
            "<<": lambda: x << y, ">>": lambda: x >> y,
            "&": lambda: x & y, "|": lambda: x | y, "^": lambda: x ^ y,
        }[op]()  # fmt: skip
        return Val(result)
    raise AsmError(f"can't evaluate {tag}")


def _show(node) -> str:
    if node[0] == "name":
        return node[1]
    if node[0] == "num":
        return str(node[1].value)
    return "that"


# ---- rules ------------------------------------------------------------------------------

_SLOT = re.compile(r"\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*(?::\s*([A-Za-z_][A-Za-z0-9_]*))?\s*\}")
_TYPED = re.compile(r"([usi])(\d+)$")


@dataclass
class Rule:
    pattern: str
    regex: re.Pattern
    slots: list[tuple[str, str | None]]  # (name, type: "u8", a subruledef's name, or None)
    output: object  # expression tree
    line: int


def _is_word(c: str) -> bool:
    return c.isalnum() or c == "_"


def compile_pattern(pattern: str) -> tuple[re.Pattern, list[tuple[str, str | None]]]:
    """A rule's pattern as a regex: literal text matched case-insensitively, with
    flexible space (required only between two word characters); slots match lazily."""
    parts: list = []  # str (literal text) or (name, type)
    pos = 0
    for m in _SLOT.finditer(pattern):
        parts.append(pattern[pos : m.start()])
        parts.append((m.group(1), m.group(2)))
        pos = m.end()
    parts.append(pattern[pos:])
    if "{" in "".join(p for p in parts if isinstance(p, str)):
        raise AsmError(f"a slot is written {{name}} or {{name: type}} ({pattern!r})")
    out, slots = [r"\s*"], []
    for k, p in enumerate(parts):
        if isinstance(p, tuple):
            out.append(r"(.+?)")
            slots.append(p)
            continue
        i = 0
        while i < len(p):
            c = p[i]
            if c.isspace():
                j = i
                while j < len(p) and p[j].isspace():
                    j += 1
                before = p[i - 1] if i > 0 else ""
                after = p[j] if j < len(p) else ("{" if k + 1 < len(parts) else "")
                # a word, then space, then a word or a slot: at least one space there
                need = _is_word(before) and (_is_word(after) or after == "{")
                out.append(r"\s+" if need else r"\s*")
                i = j
                continue
            out.append(re.escape(c))
            i += 1
    out.append(r"\s*")
    names = [n for n, _ in slots]
    if len(set(names)) != len(names):
        raise AsmError(f"two slots are called the same in {pattern!r}")
    return re.compile("".join(out), re.IGNORECASE | re.DOTALL), slots


def parse_rule(text: str, line: int) -> Rule:
    if "=>" not in text:
        raise AsmError("a rule is `pattern => output`")
    pattern, _, output = text.partition("=>")
    pattern = pattern.strip()
    if not pattern:
        raise AsmError("a rule needs a pattern before =>")
    regex, slots = compile_pattern(pattern)
    return Rule(pattern, regex, slots, parse_expr(output.strip()), line)


# ---- the assembler ----------------------------------------------------------------------


@dataclass
class Line:
    """A source line after the first read: what kind it is and its parts."""

    no: int  # 1-based
    label: str | None = None
    kind: str = ""  # "", "inst", "dir", "const"
    text: str = ""  # the instruction / directive arguments
    name: str = ""  # directive or constant name
    where: str = ""  # before its messages, if it came from an include or a macro


@dataclass
class Result:
    words: dict[int, int] = field(default_factory=dict)  # address -> word
    bits: int = 8
    size: int = 0  # one past the highest address written
    listing: list[tuple[int, int, int]] = field(default_factory=list)  # (address, words, line)
    errors: list[tuple[int, str]] = field(default_factory=list)  # (line, message)
    labels: dict[str, int] = field(default_factory=dict)
    rules: int = 0  # how many instruction rules the source defined

    @property
    def ok(self) -> bool:
        return not self.errors

    def array(self, size: int | None = None) -> list[int]:
        """The words as a list from address 0 (gaps are 0)."""
        n = self.size if size is None else size
        out = [0] * n
        for a, w in self.words.items():
            if a < n:
                out[a] = w
        return out

    def line_at(self, address: int) -> int | None:
        """The source line that put a word at `address`."""
        for a, n, line in self.listing:
            if a <= address < a + n:
                return line
        return None


def _strip_comment(s: str) -> str:
    out, quote, i = [], None, 0
    while i < len(s):
        c = s[i]
        if quote:
            out.append(c)
            if c == "\\" and i + 1 < len(s):
                out.append(s[i + 1])
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in "\"'":
            quote = c
            out.append(c)
        elif c == ";" or s.startswith("//", i):
            break
        else:
            out.append(c)
        i += 1
    return "".join(out).rstrip()


_LABEL = re.compile(r"\s*(\.?[A-Za-z_][A-Za-z0-9_]*)\s*:(?!:)")
_CONST = re.compile(r"\s*(\.?[A-Za-z_][A-Za-z0-9_]*)\s*=(?!>)(.*)$")
_DIRECTIVE = re.compile(r"\s*#([A-Za-z_][A-Za-z0-9_]*)\s*(.*)$")


MAX_DEPTH = 16  # includes and macro expansions inside each other


@dataclass
class Macro:
    name: str  # (its first word, for messages)
    regex: re.Pattern
    slots: list[tuple[str, str | None]]
    body: list[str]


class Assembler:
    def __init__(self, bits: int = 8, include=None, file: str | None = None) -> None:
        self.default_bits = bits
        self.include = include  # see assemble()
        self.file = file
        self.top: list[Rule] = []
        self.sub: dict[str, list[Rule]] = {}
        self.macros: list[Macro] = []
        self.errors: list[tuple[int, str]] = []
        self.lines: list[Line] = []
        self.expansions = 0

    # ---- reading ---------------------------------------------------------------------

    def read(self, text: str, preludes: tuple[str, ...] = ()) -> None:
        """Split the source into rule blocks, macros and program lines, following
        #include and expanding macros as it goes. `preludes`: files to include first
        (their lines count as line 0 of the source)."""
        for name in preludes:
            self._include(name, 0, "", (), 0)
        self._feed(text.split("\n"), lambda k: k, lambda k: "", (self.file,) if self.file else (), 0)

    def _feed(self, raws, top_of, where_of, stack: tuple, depth: int) -> None:
        """Read lines. top_of(k) is the line (of the source assemble() was given) that
        local line k counts as; where_of(k) what goes before its messages (for lines
        from an include or a macro: "isa.asm:3: ", "in macro push, line 2: ")."""
        block = None  # (name or None, rules, top, where)
        macro = None  # (pattern, body, top, where)
        for k, raw in enumerate(raws, 1):
            top, where = top_of(k), where_of(k)
            s = _strip_comment(raw).strip()
            if macro is not None:
                if re.fullmatch(r"#endmacro", s, re.IGNORECASE):
                    self._define_macro(*macro)
                    macro = None
                else:
                    macro[1].append(raw)
                continue
            if block is not None:
                closing = s.endswith("}")
                body = s[:-1].strip() if closing else s
                if body:
                    self._rule(block[1], body, top, where)
                if closing:
                    self._close_block(block)
                    block = None
                continue
            if not s:
                continue
            m = _DIRECTIVE.match(s)
            name = m.group(1).lower() if m else ""
            if name in ("ruledef", "subruledef"):
                rest = m.group(2).strip()
                sub = name == "subruledef"
                bname, _, after = rest.partition("{")
                bname = bname.strip() or None
                if "{" not in rest:
                    self.errors.append((top, where + f"#{name} is followed by {{"))
                    continue
                if sub and bname is None:
                    self.errors.append((top, where + "#subruledef needs a name: #subruledef reg {"))
                    bname = "?"
                if bname is not None and _TYPED.match(bname.lower()):
                    self.errors.append((top, where + f"{bname!r} looks like a type (u8...): pick another name"))
                block = (bname if sub else None, [], top, where)
                after = after.strip()
                closing = after.endswith("}")  # (all on one line: #subruledef r { a => 0`1 })
                body = after[:-1].strip() if closing else after
                if body:
                    self._rule(block[1], body, top, where)
                if closing:
                    self._close_block(block)
                    block = None
                continue
            if name == "include":
                target = m.group(2).strip()
                if len(target) < 2 or target[0] != '"' or target[-1] != '"':
                    self.errors.append((top, where + '#include takes a file name in quotes: #include "isa.asm"'))
                    continue
                self._include(target[1:-1], top, where, stack, depth)
                continue
            if name == "macro":
                pattern = m.group(2).strip()
                if not pattern:
                    self.errors.append((top, where + "#macro needs a pattern: #macro push {r}"))
                    pattern = "?"
                macro = (pattern, [], top, where)
                continue
            if name == "endmacro":
                self.errors.append((top, where + "#endmacro without a #macro"))
                continue
            line = self._read_line(top, s)
            line.where = where
            if line.kind == "inst" and self._expand(line, stack, depth):
                continue
            self.lines.append(line)
        if block is not None:
            self.errors.append((block[2], block[3] + "this rule block has no closing }"))
        if macro is not None:
            self.errors.append((macro[2], macro[3] + "this #macro has no #endmacro"))

    def _rule(self, rules: list, text: str, top: int, where: str) -> None:
        try:
            rules.append(parse_rule(text, top))
        except AsmError as e:
            self.errors.append((top, where + str(e)))

    def _close_block(self, block) -> None:
        name, rules = block[0], block[1]
        if name is None:
            self.top.extend(rules)
        else:
            self.sub.setdefault(name.lower(), []).extend(rules)

    def _include(self, name: str, top: int, where: str, stack: tuple, depth: int) -> None:
        if self.include is None:
            self.errors.append((top, where + "#include isn't available here"))
            return
        if depth >= MAX_DEPTH:
            self.errors.append((top, where + f"#include {name!r}: includes nest too deep"))
            return
        try:
            text, ident = self.include(name, stack[-1] if stack else None)
        except (OSError, ValueError) as e:
            self.errors.append((top, where + f"#include {name!r}: {e}"))
            return
        if ident in stack:
            self.errors.append((top, where + f"#include {name!r} includes itself"))
            return
        self._feed(text.split("\n"), lambda k: top, lambda k: f"{where}{name}:{k}: ",
                   (*stack, ident), depth + 1)  # fmt: skip

    def _define_macro(self, pattern: str, body: list[str], top: int, where: str) -> None:
        try:
            regex, slots = compile_pattern(pattern)
        except AsmError as e:
            self.errors.append((top, where + str(e)))
            return
        for name, typ in slots:
            if typ is not None:
                self.errors.append((top, where + f"a macro's slots have no types ({{{name}: {typ}}})"))
        self.macros.append(Macro(pattern.split()[0].split("{")[0] or pattern, regex, slots, body))

    def _expand(self, line: Line, stack: tuple, depth: int) -> bool:
        """If a macro matches the line, read its body in the line's place."""
        for mac in self.macros:
            m = mac.regex.fullmatch(line.text)
            if not m:
                continue
            if depth >= MAX_DEPTH:
                self.errors.append((line.no, line.where + f"macro {mac.name!r}: expands too deep"))
                return True
            if line.label is not None:
                self.lines.append(Line(line.no, label=line.label, where=line.where))
            self.expansions += 1
            args = {name: got.strip() for (name, _), got in zip(mac.slots, m.groups())}
            args["@"] = str(self.expansions)
            body = [re.sub(r"\{\s*(@|[A-Za-z_]\w*)\s*\}", lambda t: args.get(t.group(1), t.group(0)), r)
                    for r in mac.body]  # fmt: skip
            top, where = line.no, line.where
            self._feed(body, lambda k: top, lambda k: f"{where}in macro {mac.name}, line {k}: ",
                       stack, depth + 1)  # fmt: skip
            return True
        return False

    def _read_line(self, no: int, s: str) -> Line:
        line = Line(no)
        m = _LABEL.match(s)
        if m and not s.lstrip().startswith("#"):
            line.label = m.group(1)
            s = s[m.end() :].strip()
        if not s:
            return line
        m = _DIRECTIVE.match(s)
        if m:
            line.kind, line.name, line.text = "dir", m.group(1).lower(), m.group(2).strip()
            if line.name == "const":
                c = _CONST.match(line.text)
                if c:
                    line.kind, line.name, line.text = "const", c.group(1), c.group(2).strip()
            return line
        m = _CONST.match(s)
        if m and line.label is None:
            line.kind, line.name, line.text = "const", m.group(1), m.group(2).strip()
            return line
        line.kind, line.text = "inst", s
        return line

    # ---- matching --------------------------------------------------------------------

    def match(self, rules: list[Rule], text: str, env: Env, depth: int = 0) -> tuple[Val, Rule]:
        """The output of the first rule that fits `text`. AsmError says why none did."""
        if depth > 8:
            raise AsmError("subrules nest too deep")
        reason = None
        for rule in rules:
            m = rule.regex.fullmatch(text)
            if not m:
                continue
            try:
                params = {}
                for (name, typ), got in zip(rule.slots, m.groups()):
                    params[name] = self._slot(typ, got.strip(), env, depth)
                inner = Env(env.here, params, env.names, env.scope, env.guess, env.guessed)
                out = evaluate(rule.output, inner)
                env.guessed = env.guessed or inner.guessed
            except Unknown:
                raise
            except AsmError as e:
                reason = reason or e
                continue
            if out.width is None:
                raise AsmError(f"the rule on line {rule.line} gives an unsized value: size it, like x`8")
            return out, rule
        if reason is not None:
            raise reason
        raise AsmError(f"no rule matches {text!r}")

    def _slot(self, typ: str | None, text: str, env: Env, depth: int) -> Val:
        if typ is not None and not _TYPED.match(typ.lower()):
            rules = self.sub.get(typ.lower())
            if rules is None:
                raise AsmError(f"there's no #subruledef {typ}")
            return self.match(rules, text, env, depth + 1)[0]
        node = parse_expr(text)
        before = env.guessed
        env.guessed = False
        v = evaluate(node, env)
        guessed, env.guessed = env.guessed, before or env.guessed
        if typ is None:
            return v
        kind, width = typ[0].lower(), int(typ[1:])
        if not 1 <= width <= 64:
            raise AsmError(f"{typ}: widths are 1 to 64")
        if not guessed and not fits(v.value, width, kind):
            what = {"u": "unsigned", "s": "signed", "i": "signed or unsigned"}[kind]
            raise AsmError(f"{v.value} doesn't fit in {width} bits ({what}: {typ})")
        return Val(v.value, width)

    # ---- passes ----------------------------------------------------------------------

    def run(self) -> Result:
        names: dict[str, int] = {}
        settled = False
        for _ in range(MAX_PASSES):  # (early passes: names not defined yet read as 0)
            _res, new = self._pass(dict(names), final=False)
            if new == names:
                settled = True
                break
            names = new
        result, names = self._pass(dict(names), final=True)
        if not settled:
            result.errors.append((0, "the labels never settle (a rule's size keeps changing)"))
        result.errors = sorted(self.errors + result.errors)
        result.labels = names
        result.rules = len(self.top)
        return result

    def _pass(self, names: dict[str, int], final: bool) -> tuple[Result, dict[str, int]]:
        res = Result(bits=self.default_bits)
        bits = self.default_bits
        addr, scope = 0, ""
        new: dict[str, int] = {}
        known = dict(names)
        errors = res.errors

        def put(bitval: Val, no: int) -> int:
            nonlocal addr
            w = bitval.width or 0
            if w % bits:
                raise AsmError(f"{w} bits isn't a whole number of {bits}-bit words")
            count = w // bits
            if addr + count > MAX_SIZE:
                raise AsmError("past the largest memory pijl can build")
            v = bitval.bits()
            for k in range(count):
                word = (v >> ((count - 1 - k) * bits)) & ((1 << bits) - 1)
                a = addr + k
                if final and a in res.words:
                    raise AsmError(f"address {a:#x} is written twice")
                res.words[a] = word
            res.listing.append((addr, count, no))
            addr += count
            return count

        for line in self.lines:
            try:
                if line.label is not None:
                    name = full_name(line.label, scope)
                    if not line.label.startswith("."):
                        scope = line.label
                    if name in new:
                        raise AsmError(f"{line.label!r} is defined twice")
                    new[name] = addr
                    known[name] = addr
                env = Env(addr, {}, known, scope, guess=not final)
                if line.kind == "const":
                    name = full_name(line.name, scope)
                    if name in new:
                        raise AsmError(f"{line.name!r} is defined twice")
                    v = evaluate(parse_expr(line.text), env).value
                    new[name] = known[name] = v
                elif line.kind == "inst":
                    if not self.top:
                        raise AsmError("no instructions are defined: add a #ruledef { ... } block")
                    out, _rule = self.match(self.top, line.text, env)
                    put(out, line.no)
                elif line.kind == "dir":
                    bits, addr = self._directive(line, env, bits, addr, put)
                    res.bits = bits
            except AsmError as e:
                if final or not isinstance(e, Unknown):
                    errors.append((line.no, line.where + str(e)))
        res.size = max(res.words) + 1 if res.words else 0
        return res, new

    def _directive(self, line: Line, env: Env, bits: int, addr: int, put):
        name, text = line.name, line.text
        if name == "bits":
            n = evaluate(parse_expr(text), env).value
            if not 1 <= n <= 64:
                raise AsmError("#bits is 1 to 64")
            return n, addr
        if name == "addr":
            a = evaluate(parse_expr(text), env).value
            if not 0 <= a < MAX_SIZE:
                raise AsmError(f"#addr {a} is outside memory")
            return bits, a
        if name == "align":
            n = evaluate(parse_expr(text), env).value
            if n < 1:
                raise AsmError("#align needs 1 or more")
            return bits, -(-addr // n) * n
        if name == "res":
            n = evaluate(parse_expr(text), env).value
            if not 0 <= n < MAX_SIZE:
                raise AsmError(f"#res {n}?")
            if n:
                put(Val(0, n * bits), line.no)
            return bits, env.here + n
        if name == "d" or re.fullmatch(r"d\d+", name):
            size = int(name[1:]) if len(name) > 1 else None
            if size is not None and not 1 <= size <= 64:
                raise AsmError(f"#{name}: sizes are 1 to 64")
            total = Val(0, 0)
            for item in _split_args(text):
                for v in self._data_item(item, env, size):
                    total = Val((total.bits() << v.width) | v.bits(), total.width + v.width)
            if total.width:
                put(total, line.no)
            return bits, env.here + (total.width // bits if total.width else 0)
        raise AsmError(f"unknown directive #{name}")

    def _data_item(self, item: str, env: Env, size: int | None) -> list[Val]:
        item = item.strip()
        if not item:
            raise AsmError("an empty item")
        if item.startswith('"'):
            if len(item) < 2 or not item.endswith('"'):
                raise AsmError("a string ends with \"")
            chars = unescape(item[1:-1])
            if size is not None and size < 8 and any(ord(c) >= 1 << size for c in chars):
                raise AsmError(f"those characters don't fit in {size} bits")
            for c in chars:
                if ord(c) > 255:
                    raise AsmError(f"{c!r} isn't one byte")
            return [Val(ord(c), size or 8) for c in chars]
        v = evaluate(parse_expr(item), env)
        if size is not None:
            if not fits(v.value, size) and not env.guessed:
                raise AsmError(f"{v.value} doesn't fit in {size} bits")
            return [Val(v.value, size)]
        if v.width is None:
            raise AsmError(f"#d takes sized values: {item}`8, or use #d8")
        return [v]


def _split_args(text: str) -> list[str]:
    """Split on commas outside strings, characters and brackets."""
    out, cur, depth, quote, i = [], [], 0, None, 0
    while i < len(text):
        c = text[i]
        if quote:
            cur.append(c)
            if c == "\\" and i + 1 < len(text):
                cur.append(text[i + 1])
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in "\"'":
            quote = c
            cur.append(c)
        elif c in "([":
            depth += 1
            cur.append(c)
        elif c in ")]":
            depth -= 1
            cur.append(c)
        elif c == "," and depth == 0:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(c)
        i += 1
    out.append("".join(cur))
    return out if any(s.strip() for s in out) else []


def assemble(text: str, bits: int = 8, include=None, file: str | None = None,
             preludes: tuple[str, ...] = ()) -> Result:
    """Assemble `text` into words of `bits` (unless it says #bits). Never raises for a
    bad source: Result.errors lists (line, message), and Result.ok says if it's clean.

    `include(name, from)` reads an #include: `from` is the id of the file it's in
    (`file` for the source itself, else what include returned for it); it returns
    (text, id) or raises OSError / ValueError with the reason. Without it, #include
    is an error. `preludes` are included before the source (as if on line 0).

    Lines from an include or a macro count as the line that included or used them
    (for errors, the listing and line_at); their messages say where they really are."""
    a = Assembler(bits, include, file)
    a.read(text, preludes)
    return a.run()


def file_includes(root: str | None = None):
    """An include() for files on disk: names are relative to the including file's
    folder (the current folder for the source itself). With `root`, only relative
    names inside that folder are allowed (the editor: a shared board can't read files
    elsewhere)."""
    from pathlib import Path

    base = Path(root).resolve() if root is not None else None

    def include(name: str, origin: str | None) -> tuple[str, str]:
        p = Path(name)
        if base is not None:
            if p.is_absolute() or ".." in p.parts:
                raise ValueError("only files in the project's folder")
            folder = Path(origin).parent if origin else base
            path = (folder / p).resolve()
            if base not in path.parents and path != base:
                raise ValueError("only files in the project's folder")
        else:
            folder = Path(origin).parent if origin else Path.cwd()
            path = (folder / p).resolve()
        if not path.is_file():
            raise ValueError("no such file")
        return path.read_text(), str(path)

    return include


# ---- output formats ---------------------------------------------------------------------


def hex_text(words: list[int], bits: int, per_line: int = 16) -> str:
    """$readmemh-style text: hex words separated by spaces, `per_line` to a line."""
    digits = max(1, -(-bits // 4))
    lines = []
    for i in range(0, len(words), per_line):
        lines.append(" ".join(f"{w:0{digits}x}" for w in words[i : i + per_line]))
    return "\n".join(lines) + ("\n" if lines else "")


def listing_text(source: str, res: Result) -> str:
    """Address, words and source, line by line (what `pijl asm --listing` prints)."""
    digits = max(1, -(-res.bits // 4))
    by_line: dict[int, list[tuple[int, int]]] = {}
    for a, n, line in res.listing:
        by_line.setdefault(line, []).append((a, n))
    width = max((len(f"{a:x}") for a in res.words), default=4)
    out = []
    for no, raw in enumerate(source.split("\n"), 1):
        spans = by_line.get(no)
        if spans:  # (a macro or an include: several spans, shown as one)
            a = spans[0][0]
            ws = [res.words.get(b + k, 0) for b, n in spans for k in range(n)]
            n = len(ws)
            data = " ".join(f"{w:0{digits}x}" for w in ws[:4]) + (" ..." if n > 4 else "")
            out.append(f"{a:0{width}x}: {data:<{4 * (digits + 1) + 3}} {raw}")
        else:
            out.append(f"{'':{width + 1}} {'':<{4 * (digits + 1) + 3}} {raw}")
    return "\n".join(out) + "\n"
