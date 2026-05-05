"""Deterministic summary computation over a timetable array.

The model is unreliable at arithmetic over many entries, especially with
band-restricted entries. This module derives summary fields from the
already-extracted timetable list.
"""

from __future__ import annotations

EXCLUDED_TYPES = {"recess", "break", "admin"}
ALL_BANDS = ("G1", "G2", "G3")


def compute_summary(timetable: list[dict], slot_definitions: list[dict]) -> dict:
    slot_durations = _build_slot_duration_map(slot_definitions)

    per_subject: dict[str, dict[str, int]] = {}
    curriculum_slots = 0

    for entry in timetable:
        if entry.get("subject_type") in EXCLUDED_TYPES:
            continue
        if entry.get("is_recess") or entry.get("is_break"):
            continue

        curriculum_slots += 1

        canonical = entry.get("subject_canonical")
        if canonical is None:
            continue

        duration = _resolve_duration(entry, slot_durations)
        bands = entry.get("bands") or []

        bucket = per_subject.setdefault(canonical, {b: 0 for b in ALL_BANDS})
        for band in bands:
            if band in bucket:
                bucket[band] += duration

    return {
        "total_curriculum_slots": curriculum_slots,
        "per_subject_minutes": per_subject,
        "per_subject_minutes_notes": None,
    }


def _resolve_duration(entry: dict, slot_durations: dict[int, int]) -> int:
    duration = entry.get("duration_min")
    if isinstance(duration, int):
        return duration

    start = entry.get("slot_start")
    end = entry.get("slot_end")
    if not (isinstance(start, int) and isinstance(end, int)):
        return 0
    total = 0
    for n in range(start, end + 1):
        if n not in slot_durations:
            return 0
        total += slot_durations[n]
    return total


def _build_slot_duration_map(slot_defs: list[dict]) -> dict[int, int]:
    result: dict[int, int] = {}
    for sd in slot_defs:
        if not isinstance(sd, dict):
            continue
        slot_n = sd.get("slot_number")
        if not isinstance(slot_n, int):
            continue
        if isinstance(sd.get("duration_min"), int):
            result[slot_n] = sd["duration_min"]
            continue
        start = sd.get("start_time")
        end = sd.get("end_time")
        if isinstance(start, str) and isinstance(end, str):
            try:
                sh, sm = map(int, start.split(":"))
                eh, em = map(int, end.split(":"))
                result[slot_n] = (eh * 60 + em) - (sh * 60 + sm)
            except ValueError:
                pass
    return result
