"""Stream a dump through the rules, rewriting INSERT values."""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import TextIO

from .fake import Faker
from .rules import Rules
from .schema import SchemaTracker
from .sqltext import DumpSyntaxError, Insert, Value, parse_insert, quote, statement_complete

log = logging.getLogger("mdanon")


@dataclass
class Stats:
    """Counts only: values are never stored or logged."""

    statements: int = 0
    rows: int = 0
    replaced: Counter[str] = field(default_factory=Counter)

    def summary(self) -> str:
        parts = [f"{key}={n}" for key, n in sorted(self.replaced.items())]
        return f"{self.statements} INSERT statements, {self.rows} rows; " + ", ".join(parts)


class Anonymizer:
    def __init__(self, rules: Rules, secret: bytes) -> None:
        self.rules = rules
        self.faker = Faker(secret)
        self.schema = SchemaTracker()
        self.stats = Stats()
        self._generators: dict[str, Callable[[str], str]] = {
            "hash": self.faker.hash,
            "name": self.faker.name,
            "phone": self.faker.phone,
            "email": self.faker.email,
            "cccd": self.faker.cccd,
            "address": self.faker.address,
        }

    def _replace(self, strategy: str, value: Value) -> Value:
        if strategy == "keep" or value.is_null:
            return value
        if strategy == "null":
            return Value("NULL")
        fake = self._generators[strategy](value.text())
        if not value.is_string and strategy == "phone":
            return Value(fake)  # numeric column: keep it numeric
        return Value(quote(fake))

    def rewrite(self, insert: Insert) -> Insert:
        table_rules = self.rules.for_table(insert.table)
        if not table_rules:
            return insert
        columns = insert.columns or self.schema.columns.get(insert.table)
        if columns is None:
            raise DumpSyntaxError(f"no column list for table {insert.table!r}")
        unknown = set(table_rules) - set(columns)
        if unknown:
            raise ValueError(f"rules name unknown columns of {insert.table}: {sorted(unknown)}")
        plan = [(i, table_rules[c]) for i, c in enumerate(columns) if c in table_rules]
        rows = []
        for row in insert.rows:
            if len(row) != len(columns):
                raise DumpSyntaxError(f"row width mismatch in table {insert.table!r}")
            new_row = list(row)
            for index, strategy in plan:
                new_row[index] = self._replace(strategy, row[index])
                if strategy != "keep":
                    self.stats.replaced[f"{insert.table}.{columns[index]}"] += 1
            rows.append(new_row)
        self.stats.rows += len(rows)
        return Insert(insert.head, insert.table, insert.columns, rows)

    def process(self, lines: Iterable[str], out: TextIO) -> Stats:
        pending: list[str] = []
        for line in lines:
            if pending:
                pending.append(line)
                statement = "".join(pending)
                if statement_complete(statement):
                    pending = []
                    self._emit_insert(statement, out)
                continue
            self.schema.feed(line)
            upper = line[:8].upper()
            if upper.startswith(("INSERT", "REPLACE")):
                if statement_complete(line):
                    self._emit_insert(line, out)
                else:
                    pending.append(line)
                continue
            out.write(line)
        if pending:
            raise DumpSyntaxError("dump ended inside an INSERT statement")
        log.info("anonymized: %s", self.stats.summary())
        return self.stats

    def _emit_insert(self, statement: str, out: TextIO) -> None:
        insert = parse_insert(statement.rstrip())
        if insert is None:
            raise DumpSyntaxError("statement starting with INSERT could not be parsed")
        self.stats.statements += 1
        out.write(self.rewrite(insert).render() + "\n")
