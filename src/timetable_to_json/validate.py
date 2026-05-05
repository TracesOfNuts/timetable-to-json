"""Two-tier validation of extracted timetable JSON.

Returns (structural_errors, content_warnings). Structural errors mean the
JSON is not shaped like a timetable at all; content warnings mean the
shape is right but specific entries look wrong.
"""

from __future__ import annotations

DAYS = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday"}


def validate(parsed: dict) -> tuple[list[str], list[str]]:
    structural: list[str] = []
    content: list[str] = []

    if "classes" in parsed:
        classes = parsed["classes"]
        if not isinstance(classes, list):
            structural.append("`classes` must be a list")
            return structural, content
        for i, class_obj in enumerate(classes):
            s, c = _validate_class(class_obj, prefix=f"classes[{i}].")
            structural.extend(s)
            content.extend(c)
    else:
        s, c = _validate_class(parsed, prefix="")
        structural.extend(s)
        content.extend(c)

    return structural, content


def _validate_class(obj: dict, prefix: str) -> tuple[list[str], list[str]]:
    structural: list[str] = []
    content: list[str] = []

    if not isinstance(obj, dict):
        structural.append(f"{prefix or 'root'}: expected a JSON object")
        return structural, content

    for key in ("metadata", "slot_definitions", "timetable"):
        if key not in obj:
            structural.append(f"{prefix}{key} missing")
    if structural:
        return structural, content

    if not isinstance(obj["timetable"], list):
        structural.append(f"{prefix}timetable must be a list")
        return structural, content

    slot_durations = _build_slot_duration_map(obj.get("slot_definitions") or [])

    for i, entry in enumerate(obj["timetable"]):
        loc = f"{prefix}timetable[{i}]"
        _check_entry(entry, loc, slot_durations, content)

    return structural, content


def _check_entry(entry: dict, loc: str, slot_durations: dict[int, int], warnings: list[str]) -> None:
    start = entry.get("slot_start")
    end = entry.get("slot_end")
    if isinstance(start, int) and isinstance(end, int) and end < start:
        warnings.append(f"{loc}: slot_end ({end}) < slot_start ({start})")

    bands = entry.get("bands")
    if not isinstance(bands, list) or len(bands) == 0:
        warnings.append(f"{loc}: bands must be a non-empty list")

    day = entry.get("day")
    if day not in DAYS:
        warnings.append(f"{loc}: day '{day}' not in {sorted(DAYS)}")

    duration = entry.get("duration_min")
    if isinstance(duration, int) and slot_durations and isinstance(start, int) and isinstance(end, int):
        expected = _expected_duration(start, end, slot_durations)
        if expected is not None and abs(duration - expected) > 1:
            warnings.append(f"{loc}: duration_min {duration} inconsistent with slot span {expected} min")


def _build_slot_duration_map(slot_defs: list[dict]) -> dict[int, int]:
    result: dict[int, int] = {}
    for sd in slot_defs:
        if not isinstance(sd, dict):
            continue
        slot_n = sd.get("slot_number")
        start = sd.get("start_time")
        end = sd.get("end_time")
        if isinstance(slot_n, int) and isinstance(start, str) and isinstance(end, str):
            try:
                sh, sm = map(int, start.split(":"))
                eh, em = map(int, end.split(":"))
                result[slot_n] = (eh * 60 + em) - (sh * 60 + sm)
            except ValueError:
                pass
    return result


def _expected_duration(start: int, end: int, slot_durations: dict[int, int]) -> int | None:
    if start > end:
        return None
    total = 0
    for n in range(start, end + 1):
        if n not in slot_durations:
            return None
        total += slot_durations[n]
    return total
