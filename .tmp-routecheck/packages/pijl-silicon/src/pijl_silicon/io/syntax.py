"""Small, lossless tokeniser shared by the LEF, DEF and Liberty readers.

The token objects retain the original spelling of every number and identifier;
formatting is therefore deterministic and does not silently round user data.
Comments are retained as trivia so a writer can be added without losing the
PDK's copyright notices and documentation.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from typing import Iterator


@dataclass(frozen=True, slots=True)
class Token:
    text: str
    line: int = 1
    column: int = 1
    quoted: bool = False

    def __str__(self) -> str:
        return self.text


@dataclass(slots=True)
class Trivia:
    text: str


@dataclass(slots=True)
class Statement:
    """A semicolon-terminated statement, retaining all tokens and trivia."""

    items: list[Token | Trivia] = field(default_factory=list)

    @property
    def tokens(self) -> list[Token]:
        return [item for item in self.items if isinstance(item, Token)]

    @property
    def keyword(self) -> str:
        toks = self.tokens
        return toks[0].text if toks else ""


class SyntaxError_(ValueError):
    pass


def tokenize(text: str, *, keep_trivia: bool = True) -> list[Token | Trivia]:
    """Tokenise EDA text. Handles ``#`` and ``//`` comments, quoted strings,
    backslash-escaped identifiers and semicolons as separate tokens.
    """
    out: list[Token | Trivia] = []
    i, n, line, col = 0, len(text), 1, 1

    def advance(fragment: str) -> tuple[int, int]:
        nonlocal line, col
        newlines = fragment.count("\n")
        if newlines:
            line += newlines
            col = len(fragment) - fragment.rfind("\n")
        else:
            col += len(fragment)
        return line, col

    while i < n:
        ch = text[i]
        if ch.isspace():
            j = i + 1
            while j < n and text[j].isspace():
                j += 1
            advance(text[i:j])
            i = j
            continue
        if ch == "#" or text.startswith("//", i):
            j = text.find("\n", i)
            if j < 0:
                j = n
            fragment = text[i:j]
            if keep_trivia:
                out.append(Trivia(fragment))
            advance(fragment)
            i = j
            continue
        start_line, start_col = line, col
        if ch in "\"'":
            quote = ch
            j = i + 1
            while j < n:
                if text[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if text[j] == quote:
                    j += 1
                    break
                j += 1
            else:
                raise SyntaxError_(f"unterminated string at {line}:{col}")
            raw = text[i:j]
            value = raw[1:-1] if raw.endswith(quote) and len(raw) >= 2 else raw[1:]
            out.append(Token(value, start_line, start_col, True))
            advance(raw)
            i = j
            continue
        if ch == ";":
            out.append(Token(";", start_line, start_col))
            advance(ch)
            i += 1
            continue
        # A backslash-escaped Verilog/DEF identifier extends to whitespace.
        if ch == "\\":
            j = i + 1
            while j < n and not text[j].isspace():
                j += 1
            raw = text[i:j]
            out.append(Token(raw, start_line, start_col))
            advance(raw)
            i = j
            continue
        j = i
        while j < n and not text[j].isspace() and text[j] not in ";\"'":
            if text[j] == "#" or text.startswith("//", j):
                break
            j += 1
        raw = text[i:j]
        if not raw:  # a quote encountered inside a word
            j += 1
            raw = text[i:j]
        out.append(Token(raw, start_line, start_col))
        advance(raw)
        i = j
    return out


def token_text(token: Token) -> str:
    """Original, safe spelling for a token in generated output."""
    if token.quoted:
        escaped = token.text.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return token.text


def read_tokens(path: os.PathLike[str] | str) -> list[Token | Trivia]:
    with open(os.fspath(path), "r", encoding="utf-8-sig", newline="") as stream:
        return tokenize(stream.read())


def statements(items: list[Token | Trivia]) -> list[Statement]:
    result: list[Statement] = []
    current = Statement()
    for item in items:
        if isinstance(item, Token) and item.text == ";":
            result.append(current)
            current = Statement()
        else:
            current.items.append(item)
    if current.items:
        result.append(current)
    return result


def statement_text(statement: Statement) -> str:
    return " ".join(token_text(t) for t in statement.tokens if t.text != ";") + " ;"


__all__ = [
    "Token", "Trivia", "Statement", "SyntaxError_", "tokenize", "token_text",
    "read_tokens", "statements", "statement_text",
]
