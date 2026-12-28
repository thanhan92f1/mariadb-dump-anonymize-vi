"""Lexing of the SQL produced by mariadb-dump: strings, INSERT statements.

Only what mariadb-dump emits is supported: ``INSERT [IGNORE] INTO `t`
[(`c1`,`c2`)] VALUES (...),(...);`` and ``REPLACE INTO`` with literal values
(quoted strings, numbers, NULL, ``_binary '...'``, ``0x...``, ``b'...'``,
``X'...'``). Anything else raises :class:`DumpSyntaxError` rather than being
passed through half-anonymized.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_UNESCAPE = {
    "0": "\0",
    "'": "'",
    '"': '"',
    "b": "\b",
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "Z": "\x1a",
    "\\": "\\",
    "%": "\\%",
    "_": "\\_",
}
_ESCAPE = {"\\": "\\\\", "'": "\\'", "\0": "\\0", "\n": "\\n", "\r": "\\r", "\x1a": "\\Z"}
_ESCAPE_RE = re.compile(r"[\\'\0\n\r\x1a]")

_HEAD_RE = re.compile(
    r"(?P<verb>INSERT(?:\s+IGNORE)?|REPLACE)\s+INTO\s+`(?P<table>(?:``|[^`])+)`\s*"
    r"(?:\((?P<columns>[^)]*)\)\s*)?VALUES\s*",
    re.IGNORECASE,
)
_COLUMN_RE = re.compile(r"`((?:``|[^`])+)`")
_BARE_RE = re.compile(
    r"NULL|0x[0-9A-Fa-f]*|[bBxX]'[0-9A-Fa-f]*'|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?",
)


class DumpSyntaxError(ValueError):
    """Raised for SQL this tool does not understand (message never has values)."""


def unescape(body: str) -> str:
    """Decode the inside of a single-quoted MariaDB string literal."""
    out: list[str] = []
    i = 0
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            nxt = body[i + 1]
            out.append(_UNESCAPE.get(nxt, nxt))
            i += 2
        elif ch == "'" and i + 1 < len(body) and body[i + 1] == "'":
            out.append("'")
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def quote(value: str) -> str:
    """Encode ``value`` as a single-quoted literal, mariadb-dump style."""
    return "'" + _ESCAPE_RE.sub(lambda m: _ESCAPE[m.group(0)], value) + "'"


@dataclass(frozen=True)
class Value:
    """One literal in a VALUES tuple, kept verbatim unless replaced."""

    raw: str

    @property
    def is_null(self) -> bool:
        return self.raw.upper() == "NULL"

    @property
    def is_string(self) -> bool:
        return self.raw.startswith("'")

    def text(self) -> str:
        """Decoded string for quoted values, raw text otherwise."""
        return unescape(self.raw[1:-1]) if self.is_string else self.raw


@dataclass(frozen=True)
class Insert:
    head: str
    table: str
    columns: tuple[str, ...] | None
    rows: list[list[Value]]

    def render(self) -> str:
        body = ",".join("(" + ",".join(v.raw for v in row) + ")" for row in self.rows)
        return f"{self.head}{body};"


def _scan_string(text: str, start: int) -> int:
    """Index just after the closing quote of the literal starting at ``start``."""
    i = start + 1
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "'":
            if i + 1 < n and text[i + 1] == "'":
                i += 2
                continue
            return i + 1
        i += 1
    raise DumpSyntaxError("unterminated string literal")


def _scan_value(text: str, i: int) -> tuple[Value, int]:
    if text.startswith("_binary", i):
        j = i + len("_binary")
        while text[j] == " ":
            j += 1
        if text[j] != "'":
            raise DumpSyntaxError("bad _binary literal")
        end = _scan_string(text, j)
        return Value(text[i:end]), end
    if text[i] == "'":
        end = _scan_string(text, i)
        return Value(text[i:end]), end
    match = _BARE_RE.match(text, i)
    if not match:
        raise DumpSyntaxError(f"unsupported literal at offset {i}")
    return Value(match.group(0)), match.end()


def _skip_ws(text: str, i: int) -> int:
    while i < len(text) and text[i] in " \t\r\n":
        i += 1
    return i


def parse_rows(text: str, start: int) -> tuple[list[list[Value]], int]:
    """Parse ``(..),(..);`` from ``start``; return rows and index after ``;``."""
    rows: list[list[Value]] = []
    i = start
    while True:
        i = _skip_ws(text, i)
        if i >= len(text) or text[i] != "(":
            raise DumpSyntaxError("expected '(' in VALUES")
        i += 1
        row: list[Value] = []
        while True:
            i = _skip_ws(text, i)
            value, i = _scan_value(text, i)
            row.append(value)
            i = _skip_ws(text, i)
            if i >= len(text):
                raise DumpSyntaxError("unterminated VALUES tuple")
            if text[i] == ",":
                i += 1
                continue
            if text[i] == ")":
                i += 1
                break
            raise DumpSyntaxError(f"unexpected character at offset {i}")
        rows.append(row)
        i = _skip_ws(text, i)
        if i < len(text) and text[i] == ",":
            i += 1
            continue
        if i < len(text) and text[i] == ";":
            return rows, i + 1
        raise DumpSyntaxError("expected ',' or ';' after VALUES tuple")


def parse_insert(statement: str) -> Insert | None:
    """Parse an INSERT/REPLACE statement; ``None`` if it is not one."""
    match = _HEAD_RE.match(statement)
    if not match:
        return None
    columns = None
    if match.group("columns") is not None:
        columns = tuple(c.replace("``", "`") for c in _COLUMN_RE.findall(match.group("columns")))
    rows, end = parse_rows(statement, match.end())
    if statement[end:].strip():
        raise DumpSyntaxError("trailing text after INSERT statement")
    return Insert(
        head=statement[: match.end()],
        table=match.group("table").replace("``", "`"),
        columns=columns,
        rows=rows,
    )


def statement_complete(text: str) -> bool:
    """True if ``text`` ends with ``;`` outside any string literal."""
    in_string = False
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if in_string:
            if ch == "\\":
                i += 2
                continue
            if ch == "'":
                if i + 1 < n and text[i + 1] == "'":
                    i += 2
                    continue
                in_string = False
        elif ch == "'":
            in_string = True
        i += 1
    return not in_string and text.rstrip().endswith(";")
