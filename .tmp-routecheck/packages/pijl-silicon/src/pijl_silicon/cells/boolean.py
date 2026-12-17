"""Strict Liberty Boolean expressions (no Python evaluation).

Liberty uses ``!``/``'`` for inversion, ``&``/``*`` for AND, ``|``/``+``
for OR, and ``^`` for XOR.  Operators have the usual Verilog precedence.
The evaluator deliberately supports only that small expression language:
unknown names and syntax are errors, not silently treated as false.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from typing import Mapping


class BooleanSyntaxError(ValueError):
    """An expression is not in the supported Liberty Boolean grammar."""


@dataclass(frozen=True)
class Expression:
    """An immutable expression tree. Use :func:`parse_expression` to build one."""
    op: str
    args: tuple["Expression", ...] = ()
    name: str | None = None
    value: bool | None = None

    def names(self) -> frozenset[str]:
        if self.op == "name":
            return frozenset((self.name,))
        return frozenset().union(*(arg.names() for arg in self.args))

    def evaluate(self, values: Mapping[str, bool | int]) -> bool:
        if self.op == "const":
            return bool(self.value)
        if self.op == "name":
            if self.name not in values:
                raise KeyError(self.name)
            value = values[self.name]
            if value not in (0, 1, False, True):
                raise ValueError(f"{self.name}: Boolean value required, got {value!r}")
            return bool(value)
        if self.op == "not":
            return not self.args[0].evaluate(values)
        if self.op == "xor":
            return self.args[0].evaluate(values) ^ self.args[1].evaluate(values)
        results = (arg.evaluate(values) for arg in self.args)
        if self.op == "and":
            return all(results)
        if self.op == "or":
            return any(results)
        raise AssertionError(f"unknown expression operator {self.op}")

    def __str__(self) -> str:
        if self.op == "name":
            return str(self.name)
        if self.op == "const":
            return "1" if self.value else "0"
        if self.op == "not":
            return "!" + _parenthesize(self.args[0], 3)
        symbol = {"and": "&", "or": "|", "xor": "^"}[self.op]
        precedence = {"or": 0, "xor": 1, "and": 2}[self.op]
        return f" {symbol} ".join(_parenthesize(arg, precedence) for arg in self.args)


def _parenthesize(expression: Expression, minimum: int) -> str:
    precedence = {"or": 0, "xor": 1, "and": 2, "not": 3, "name": 4, "const": 4}[expression.op]
    text = str(expression)
    return f"({text})" if precedence < minimum else text


def _name(name: str) -> Expression:
    return Expression("name", name=name)


def _const(value: bool) -> Expression:
    return Expression("const", value=value)


class _Parser:
    def __init__(self, text: str):
        if not isinstance(text, str) or not text.strip():
            raise BooleanSyntaxError("empty Boolean expression")
        self.text = text
        self.pos = 0

    def parse(self) -> Expression:
        result = self._or()
        self._space()
        if self.pos != len(self.text):
            self._error("unexpected token")
        return result

    def _error(self, message: str) -> None:
        raise BooleanSyntaxError(f"{self.text!r} at column {self.pos + 1}: {message}")

    def _space(self) -> None:
        while self.pos < len(self.text) and self.text[self.pos].isspace():
            self.pos += 1

    def _take(self, characters: str) -> str | None:
        self._space()
        if self.pos < len(self.text) and self.text[self.pos] in characters:
            char = self.text[self.pos]
            self.pos += 1
            return char
        return None

    def _or(self) -> Expression:
        result = self._xor()
        while True:
            start = self.pos
            if self._take("|+") is None:
                self.pos = start
                return result
            result = Expression("or", (result, self._xor()))

    def _xor(self) -> Expression:
        result = self._and()
        while True:
            start = self.pos
            if self._take("^") is None:
                self.pos = start
                return result
            result = Expression("xor", (result, self._and()))

    def _and(self) -> Expression:
        result = self._unary()
        while True:
            start = self.pos
            if self._take("&*") is None:
                self.pos = start
                return result
            result = Expression("and", (result, self._unary()))

    def _unary(self) -> Expression:
        if self._take("!"):
            return Expression("not", (self._unary(),))
        result = self._primary()
        # Liberty accepts postfix apostrophe inversion. A sequence such as A''
        # is legal and simply cancels; a straight double quote is never syntax.
        while self._take("'"):
            result = Expression("not", (result,))
        return result

    def _primary(self) -> Expression:
        self._space()
        if self.pos >= len(self.text):
            self._error("expected an operand")
        if self._take("("):
            result = self._or()
            if self._take(")") is None:
                self._error("expected ')'")
            return result
        char = self.text[self.pos]
        if char in "01":
            self.pos += 1
            return _const(char == "1")
        if char.isalpha() or char == "_":
            start = self.pos
            self.pos += 1
            while self.pos < len(self.text) and (self.text[self.pos].isalnum() or self.text[self.pos] == "_"):
                self.pos += 1
            return _name(self.text[start:self.pos])
        self._error("expected a name, constant, or '('")


def parse_expression(text: str) -> Expression:
    """Parse a Liberty Boolean expression into a reusable immutable tree."""
    return _Parser(text).parse()


def truth_table(expression: str | Expression, names: tuple[str, ...] | list[str] | None = None):
    """Return ``((input_assignment, output), ...)`` in lexical input order.

    ``names`` defaults to the sorted names referenced by the expression. An
    explicitly supplied order is retained and extra supplied names are allowed
    (useful when checking a multi-output cell with a shared input ordering).
    """
    tree = parse_expression(expression) if isinstance(expression, str) else expression
    if names is None:
        names = sorted(tree.names())
    elif len(set(names)) != len(names) or not tree.names() <= set(names):
        raise ValueError("truth-table names must be unique and include every expression name")
    return tuple(
        (assignment, tree.evaluate(dict(zip(names, assignment))))
        for assignment in product((False, True), repeat=len(names))
    )
