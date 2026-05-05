import json
from pathlib import Path

import pytest

from timetable_to_json.validate import validate

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_valid_single_class_has_no_errors_or_warnings():
    structural, content = validate(load("valid_single_class.json"))
    assert structural == []
    assert content == []


def test_valid_multi_class_has_no_errors_or_warnings():
    structural, content = validate(load("valid_multi_class.json"))
    assert structural == []
    assert content == []


def test_missing_timetable_is_structural_error():
    structural, _ = validate(load("structural_missing_timetable.json"))
    assert any("timetable" in e for e in structural)


def test_slot_order_reversed_is_content_warning():
    structural, content = validate(load("content_slot_order.json"))
    assert structural == []
    assert any("slot_end" in w and "slot_start" in w for w in content)


def test_empty_bands_is_content_warning():
    structural, content = validate(load("content_empty_bands.json"))
    assert structural == []
    assert any("bands" in w for w in content)


def test_bad_day_is_content_warning():
    structural, content = validate(load("content_bad_day.json"))
    assert structural == []
    assert any("day" in w for w in content)


def test_duration_mismatch_is_content_warning():
    structural, content = validate(load("content_duration_mismatch.json"))
    assert structural == []
    assert any("duration" in w for w in content)


def test_classes_wrapper_must_be_list():
    structural, _ = validate({"classes": "not a list"})
    assert any("classes" in e for e in structural)


def test_returns_tuple_of_two_lists():
    result = validate(load("valid_single_class.json"))
    assert isinstance(result, tuple)
    assert len(result) == 2
    assert isinstance(result[0], list)
    assert isinstance(result[1], list)
