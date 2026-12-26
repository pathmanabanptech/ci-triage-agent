"""``ci-triage`` command. Results go to stdout, notes and errors to stderr.

Exit codes: 0 success, 2 bad input.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from ci_triage.processing.prepare import prepare_log


def _read_log(source: str) -> str:
    """Read a file, or stdin for ``-``. Bytes are decoded here because text mode would
    turn lone carriage returns into new lines and shift the line numbers."""
    data = sys.stdin.buffer.read() if source == "-" else Path(source).read_bytes()
    return data.decode("utf-8", errors="replace")


def _prepare(raw: str) -> int:
    prepared = prepare_log(raw)
    first = prepared.excerpt.first_error
    found = f"{first.kind.value} at line {first.line.number}" if first else "none found"
    redacted = ", ".join(f"{k} x{n}" for k, n in sorted(prepared.redactions.items())) or "none"
    print(prepared.text)
    print(
        f"{prepared.excerpt.total_lines} lines in, {len(prepared.excerpt.lines)} kept; "
        f"first fatal error: {found}; redacted: {redacted}",
        file=sys.stderr,
    )
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ci-triage", description="Find the root cause of a failed CI build."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser(
        "prepare", help="print the cleaned, redacted excerpt a model would see (no model call)"
    )
    prepare.add_argument("log", help="path to a raw CI log, or - for stdin")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        raw = _read_log(args.log)
    except OSError as e:
        print(f"error: cannot read {args.log}: {e.strerror}", file=sys.stderr)
        return 2
    if not raw.strip():
        print("error: the log is empty", file=sys.stderr)
        return 2
    return _prepare(raw)


if __name__ == "__main__":
    sys.exit(main())
