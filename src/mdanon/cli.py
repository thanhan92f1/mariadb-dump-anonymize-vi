"""``mdanon``: anonymize a mariadb-dump file.

The HMAC secret is read from an environment variable (default
``MDANON_SECRET``), never from the command line, so it does not end up in
shell history or process listings.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from . import __version__
from .anonymize import Anonymizer
from .rules import load_rules


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="mdanon", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--rules", type=Path, required=True, help="YAML rules file")
    p.add_argument(
        "--secret-env",
        default="MDANON_SECRET",
        help="environment variable holding the HMAC secret (>= 16 bytes)",
    )
    p.add_argument("input", nargs="?", default="-", help="dump file, '-' for stdin")
    p.add_argument("-o", "--output", default="-", help="output file, '-' for stdout")
    p.add_argument("-q", "--quiet", action="store_true")
    return p


def _open_in(name: str) -> TextIO:
    if name == "-":
        return sys.stdin
    return open(name, encoding="utf-8", newline="")


def _open_out(name: str) -> TextIO:
    if name == "-":
        return sys.stdout
    return open(name, "w", encoding="utf-8", newline="")


def run(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    logging.basicConfig(
        level=logging.WARNING if args.quiet else logging.INFO,
        format="mdanon: %(message)s",
        stream=sys.stderr,
    )
    secret = os.environ.get(args.secret_env, "")
    if len(secret.encode()) < 16:
        raise ValueError(f"set {args.secret_env} to a secret of at least 16 bytes")
    anonymizer = Anonymizer(load_rules(args.rules), secret.encode())
    src, dst = _open_in(args.input), _open_out(args.output)
    try:
        anonymizer.process(src, dst)
    finally:
        if src is not sys.stdin:
            src.close()
        if dst is not sys.stdout:
            dst.close()
    return 0


def main() -> None:
    try:
        raise SystemExit(run())
    except ValueError as exc:  # includes DumpSyntaxError; messages carry no values
        sys.stderr.write(f"mdanon: error: {exc}\n")
        raise SystemExit(2) from exc
