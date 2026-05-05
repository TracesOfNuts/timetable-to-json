"""Command-line entry point for timetable-to-json."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

import anthropic

from timetable_to_json.extract import ExtractionError, extract
from timetable_to_json.postprocess import inject_source_file
from timetable_to_json.summary import compute_summary
from timetable_to_json.validate import validate

DEFAULT_MODEL = "claude-sonnet-4-6"
DEFAULT_MAX_TOKENS = 32000

logger = logging.getLogger("timetable_to_json")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="timetable-to-json",
        description="Convert a school timetable file to structured JSON.",
    )
    parser.add_argument("path", type=Path, help="Path to a PDF, image, or text timetable.")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Anthropic model id (default: {DEFAULT_MODEL}).")
    parser.add_argument("--stdout", action="store_true", help="Print JSON to stdout instead of writing a file.")
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable INFO logging to stderr.")
    args = parser.parse_args(argv)

    _configure_logging(args.verbose)
    _try_load_dotenv()

    if not args.path.exists():
        print(f"error: file not found: {args.path}", file=sys.stderr)
        return 2
    if not args.path.is_file():
        print(f"error: not a regular file: {args.path}", file=sys.stderr)
        return 2

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print(
            "error: ANTHROPIC_API_KEY is not set. Set it in the environment or in a .env file.",
            file=sys.stderr,
        )
        return 2

    client = anthropic.Anthropic()

    try:
        parsed = extract(args.path, args.model, DEFAULT_MAX_TOKENS, client)
    except ExtractionError as exc:
        return _handle_non_json_response(args.path, str(exc), exc.raw_response)
    except anthropic.APIError as exc:
        print(f"error: Anthropic API error: {exc}", file=sys.stderr)
        return 1

    inject_source_file(parsed, args.path.name)
    _attach_summaries(parsed)

    structural, content_warnings = validate(parsed)
    if structural:
        for err in structural:
            logger.error("structural: %s", err)
        return _handle_non_json_response(
            args.path,
            "Structural validation failed; see errors above.",
            json.dumps(parsed, indent=2, ensure_ascii=False),
        )

    for warning in content_warnings:
        logger.warning("content: %s", warning)

    return _emit(parsed, args)


def _attach_summaries(parsed: dict) -> None:
    if "classes" in parsed and isinstance(parsed["classes"], list):
        for class_obj in parsed["classes"]:
            if isinstance(class_obj, dict):
                _attach_one_summary(class_obj)
    else:
        _attach_one_summary(parsed)


def _attach_one_summary(class_obj: dict) -> None:
    timetable = class_obj.get("timetable") or []
    slot_defs = class_obj.get("slot_definitions") or []
    class_obj["summary"] = compute_summary(timetable, slot_defs)


def _emit(parsed: dict, args: argparse.Namespace) -> int:
    text = json.dumps(parsed, indent=2, ensure_ascii=False) + "\n"
    if args.stdout:
        sys.stdout.buffer.write(text.encode("utf-8"))
        return 0
    out_path = args.path.with_suffix(".json")
    out_path.write_text(text, encoding="utf-8")
    print(str(out_path))
    return 0


def _handle_non_json_response(input_path: Path, message: str, raw: str) -> int:
    raw_path = input_path.with_suffix(".raw.txt")
    raw_path.write_text(raw, encoding="utf-8")
    print(f"error: {message}", file=sys.stderr)
    print(f"raw response written to {raw_path}", file=sys.stderr)
    return 1


def _configure_logging(verbose: bool) -> None:
    level = logging.INFO if verbose else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )


def _try_load_dotenv() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv()


if __name__ == "__main__":
    raise SystemExit(main())
