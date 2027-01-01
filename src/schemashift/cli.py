"""Dependency-free CLI for comparing JSON payload observations in CI."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .core import Json, Schema, diff, infer_schema, merge_schemas


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError(f"invalid JSON numeric constant: {value}")


def _load(path: str, *, samples: bool) -> Schema:
    value: Json = json.loads(
        Path(path).read_text(encoding="utf-8"),
        object_pairs_hook=_unique_object,
        parse_constant=_reject_constant,
    )
    if samples:
        if not isinstance(value, list) or not value:
            raise ValueError("--samples requires a nonempty JSON array of observations")
        return merge_schemas([infer_schema(item) for item in value])
    return infer_schema(value)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="schemashift", description=__doc__)
    parser.add_argument("--version", action="version", version="schemashift 0.1.0")
    sub = parser.add_subparsers(dest="command", required=True)
    infer = sub.add_parser("infer", help="infer a schema from JSON")
    infer.add_argument("file")
    compare = sub.add_parser("compare", help="compare before and after JSON")
    compare.add_argument("before")
    compare.add_argument("after")
    for cmd in (infer, compare):
        cmd.add_argument(
            "--samples", action="store_true", help="treat input arrays as observations"
        )
    compare.add_argument(
        "--strict-input", action="store_true", help="use strict input-contract policy"
    )
    compare.add_argument("--fail-on-change", action="store_true", help="fail on any change")
    compare.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    try:
        if args.command == "infer":
            print(json.dumps(_load(args.file, samples=args.samples), indent=2))
            return 0
        changes = diff(
            _load(args.before, samples=args.samples),
            _load(args.after, samples=args.samples),
            added_fields_breaking=args.strict_input,
        )
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        print(f"schemashift: {exc}", file=sys.stderr)
        return 2
    breaking = sum(change.breaking for change in changes)
    if args.format == "json":
        print(
            json.dumps(
                {
                    "breaking": breaking,
                    "total": len(changes),
                    "changes": [asdict(c) for c in changes],
                },
                indent=2,
            )
        )
    else:
        for change in changes:
            severity = "BREAKING" if change.breaking else "CHANGE"
            print(f"{severity} {change.path}: {change.kind}")
        print(f"{breaking} breaking change(s), {len(changes)} total.")
    return int(bool(breaking or (args.fail_on_change and changes)))


if __name__ == "__main__":
    raise SystemExit(main())
