import json
from pathlib import Path

from timetable_to_json.summary import compute_summary

FIXTURES = Path(__file__).parent / "fixtures"


def load_timetable(name: str) -> list[dict]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_total_curriculum_slots_counts_only_curriculum_pe_aesthetics_cce_enrichment():
    timetable = load_timetable("timetable_with_recess_break.json")
    summary = compute_summary(timetable, slot_definitions=[])
    # 4 entries total, but recess/admin/break excluded → 1 curriculum entry
    assert summary["total_curriculum_slots"] == 1


def test_per_subject_minutes_distributed_across_bands():
    timetable = load_timetable("timetable_with_bands.json")
    summary = compute_summary(timetable, slot_definitions=[])

    # EL: 30 min for all bands
    assert summary["per_subject_minutes"]["English Language"] == {"G1": 30, "G2": 30, "G3": 30}
    # MATH (G2,3): 30 min only for G2/G3
    assert summary["per_subject_minutes"]["Mathematics"] == {"G1": 0, "G2": 30, "G3": 30}
    # G1 HUM: 30 min only for G1
    assert summary["per_subject_minutes"]["G1 Humanities Module"] == {"G1": 30, "G2": 0, "G3": 0}


def test_recess_break_admin_excluded_from_per_subject_minutes():
    timetable = load_timetable("timetable_with_recess_break.json")
    summary = compute_summary(timetable, slot_definitions=[])

    assert "Recess" not in summary["per_subject_minutes"]
    assert "Break" not in summary["per_subject_minutes"]
    assert "CCE/Assembly" not in summary["per_subject_minutes"]


def test_falls_back_to_slot_definitions_when_duration_min_missing():
    timetable = [
        {"day": "Monday", "slot_start": 1, "slot_end": 2, "duration_min": None,
         "cell_raw": "EL", "subject_raw": "EL", "subject_canonical": "English Language",
         "subject_type": "curriculum", "bands": ["G1"],
         "room": None, "teachers": [], "is_recess": False, "is_break": False, "notes": None}
    ]
    slot_defs = [
        {"slot_number": 1, "start_time": "08:00", "end_time": "08:30", "duration_min": 30},
        {"slot_number": 2, "start_time": "08:30", "end_time": "09:00", "duration_min": 30},
    ]
    summary = compute_summary(timetable, slot_defs)
    assert summary["per_subject_minutes"]["English Language"]["G1"] == 60


def test_skips_entries_with_unknown_duration_and_no_slot_def():
    timetable = [
        {"day": "Monday", "slot_start": 1, "slot_end": 1, "duration_min": None,
         "cell_raw": "EL", "subject_raw": "EL", "subject_canonical": "English Language",
         "subject_type": "curriculum", "bands": ["G1"],
         "room": None, "teachers": [], "is_recess": False, "is_break": False, "notes": None}
    ]
    summary = compute_summary(timetable, slot_definitions=[])
    # No duration available; subject still appears with 0 minutes
    assert summary["per_subject_minutes"]["English Language"]["G1"] == 0


def test_summary_includes_notes_field_as_none_by_default():
    summary = compute_summary([], slot_definitions=[])
    assert summary["per_subject_minutes_notes"] is None
    assert summary["per_subject_minutes"] == {}
    assert summary["total_curriculum_slots"] == 0
