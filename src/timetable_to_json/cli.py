"""Command-line entry point for timetable-to-json."""

from __future__ import annotations

import argparse
import itertools
import json
import logging
import os
import sys
import threading
import time
from pathlib import Path

import anthropic

from timetable_to_json.extract import ExtractionError, extract
from timetable_to_json.postprocess import inject_source_file
from timetable_to_json.summary import compute_summary
from timetable_to_json.validate import validate

DEFAULT_MODEL = "claude-sonnet-4-6"
DEFAULT_MAX_TOKENS = 100_000

logger = logging.getLogger("timetable_to_json")

# (input $/MTok, output $/MTok, cache_write $/MTok, cache_read $/MTok)
_PRICING: dict[str, tuple[float, float, float, float]] = {
    "claude-opus-4-7":           (15.00, 75.00, 18.75, 1.50),
    "claude-sonnet-4-6":         ( 3.00, 15.00,  3.75, 0.30),
    "claude-haiku-4-5":          ( 0.80,  4.00,  1.00, 0.08),
}


class _Spinner:
    _FRAMES = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")

    def __init__(self, message: str) -> None:
        self._message = message
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._last_len = 0

    def _run(self) -> None:
        started = time.monotonic()
        for frame in itertools.cycle(self._FRAMES):
            if self._stop.is_set():
                break
            elapsed = time.monotonic() - started
            line = f"{frame} {self._message}  {elapsed:.1f}s"
            pad = max(0, self._last_len - len(line))
            print(f"\r{line}{' ' * pad}", end="", flush=True, file=sys.stderr)
            self._last_len = len(line)
            time.sleep(0.1)

    def __enter__(self) -> "_Spinner":
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._stop.set()
        self._thread.join()
        print(f"\r{' ' * self._last_len}\r", end="", flush=True, file=sys.stderr)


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

    t0 = time.monotonic()
    with _Spinner(f"Extracting timetable via {args.model}…"):
        try:
            parsed, usage = extract(args.path, args.model, DEFAULT_MAX_TOKENS, client)
        except ExtractionError as exc:
            return _handle_non_json_response(args.path, str(exc), exc.raw_response)
        except anthropic.APIError as exc:
            print(f"error: Anthropic API error: {exc}", file=sys.stderr)
            return 1
    _print_stats(args.model, usage, time.monotonic() - t0)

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


def _compute_cost(model: str, usage: anthropic.types.Usage) -> float | None:
    rates = next((v for k, v in _PRICING.items() if model.startswith(k)), None)
    if rates is None:
        return None
    in_r, out_r, cw_r, cr_r = rates
    cost = (
        usage.input_tokens * in_r
        + usage.output_tokens * out_r
        + (getattr(usage, "cache_creation_input_tokens", 0) or 0) * cw_r
        + (getattr(usage, "cache_read_input_tokens", 0) or 0) * cr_r
    ) / 1_000_000
    return cost


def _print_stats(model: str, usage: anthropic.types.Usage | None, elapsed: float) -> None:
    parts: list[str] = [f"{elapsed:.1f}s"]
    if usage is not None:
        parts.append(f"{usage.input_tokens:,} in / {usage.output_tokens:,} out tokens")
        cost = _compute_cost(model, usage)
        if cost is not None:
            parts.append(f"~${cost:.4f}")
    print("✓ " + "  ·  ".join(parts), file=sys.stderr)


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
