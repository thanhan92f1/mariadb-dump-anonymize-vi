"""Column order of each table, read from CREATE TABLE statements in the dump."""

from __future__ import annotations

import re

_CREATE_RE = re.compile(r"^CREATE TABLE\s+(?:IF NOT EXISTS\s+)?`((?:``|[^`])+)`\s*\(", re.I)
_COLUMN_LINE_RE = re.compile(r"^\s+`((?:``|[^`])+)`\s")


class SchemaTracker:
    """Feed every line; ``columns[table]`` holds the column order."""

    def __init__(self) -> None:
        self.columns: dict[str, tuple[str, ...]] = {}
        self._current: str | None = None
        self._pending: list[str] = []

    def feed(self, line: str) -> None:
        if self._current is None:
            match = _CREATE_RE.match(line)
            if match:
                self._current = match.group(1).replace("``", "`")
                self._pending = []
            return
        column = _COLUMN_LINE_RE.match(line)
        if column:
            self._pending.append(column.group(1).replace("``", "`"))
        elif line.startswith(")"):
            self.columns[self._current] = tuple(self._pending)
            self._current = None
