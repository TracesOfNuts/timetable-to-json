"""Smoke test: run the CLI against Courage_1.pdf and pretty-print key fields.

Usage:
    uv run python scripts/smoke.py
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

INPUT = Path("Courage_1.pdf")


def main() -> int:
    if not INPUT.exists():
        print(f"missing {INPUT}", file=sys.stderr)
        return 1

    result = subprocess.run(
        ["uv", "run", "timetable-to-json", str(INPUT), "-v"],
        check=False,
    )
    if result.returncode != 0:
        return result.returncode

    output = INPUT.with_suffix(".json")
    parsed = json.loads(output.read_text(encoding="utf-8"))

    if "classes" in parsed:
        classes = parsed["classes"]
    else:
        classes = [parsed]

    for i, class_obj in enumerate(classes):
        meta = class_obj.get("metadata", {})
        summary = class_obj.get("summary", {})
        timetable = class_obj.get("timetable", [])
        print(f"--- class {i}: {meta.get('class_name')} ({meta.get('week_type')}) ---")
        print(f"  source_file: {meta.get('source_file')}")
        print(f"  entries: {len(timetable)}")
        print(f"  total_curriculum_slots: {summary.get('total_curriculum_slots')}")
        print(f"  subjects: {sorted(summary.get('per_subject_minutes', {}).keys())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
