"""Anonymization rules: ``table -> column -> strategy`` from YAML."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

STRATEGIES = frozenset({"keep", "null", "hash", "name", "phone", "email", "cccd", "address"})


@dataclass(frozen=True)
class Rules:
    tables: dict[str, dict[str, str]]

    def for_table(self, table: str) -> dict[str, str]:
        return self.tables.get(table, {})


def parse_rules(data: Any) -> Rules:
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("rules file must be a mapping with 'version: 1'")
    tables = data.get("tables")
    if not isinstance(tables, dict) or not tables:
        raise ValueError("rules file needs a non-empty 'tables' mapping")
    parsed: dict[str, dict[str, str]] = {}
    for table, columns in tables.items():
        if not isinstance(columns, dict) or not columns:
            raise ValueError(f"table {table!r}: expected a mapping of column: strategy")
        for column, strategy in columns.items():
            if strategy not in STRATEGIES:
                raise ValueError(
                    f"{table}.{column}: unknown strategy {strategy!r} "
                    f"(choose from {', '.join(sorted(STRATEGIES))})"
                )
        parsed[str(table)] = {str(c): str(s) for c, s in columns.items()}
    return Rules(parsed)


def load_rules(path: Path) -> Rules:
    with path.open(encoding="utf-8") as fh:
        return parse_rules(yaml.safe_load(fh))
