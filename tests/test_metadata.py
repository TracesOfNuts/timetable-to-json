from timetable_to_json.postprocess import inject_source_file


def test_inject_into_single_class():
    parsed = {
        "metadata": {"school_name": "X", "source_file": None},
        "slot_definitions": [],
        "timetable": []
    }
    inject_source_file(parsed, "Courage_1.pdf")
    assert parsed["metadata"]["source_file"] == "Courage_1.pdf"


def test_inject_into_multi_class():
    parsed = {
        "classes": [
            {"metadata": {"source_file": None}, "slot_definitions": [], "timetable": []},
            {"metadata": {"source_file": None}, "slot_definitions": [], "timetable": []},
        ]
    }
    inject_source_file(parsed, "School_X.pdf")
    for c in parsed["classes"]:
        assert c["metadata"]["source_file"] == "School_X.pdf"


def test_overwrites_existing_value():
    parsed = {"metadata": {"source_file": "wrong.pdf"}, "slot_definitions": [], "timetable": []}
    inject_source_file(parsed, "right.pdf")
    assert parsed["metadata"]["source_file"] == "right.pdf"


def test_creates_metadata_if_missing():
    parsed = {"slot_definitions": [], "timetable": []}
    inject_source_file(parsed, "x.pdf")
    assert parsed["metadata"]["source_file"] == "x.pdf"


def test_creates_metadata_if_missing_in_class():
    parsed = {"classes": [{"slot_definitions": [], "timetable": []}]}
    inject_source_file(parsed, "x.pdf")
    assert parsed["classes"][0]["metadata"]["source_file"] == "x.pdf"


def test_skips_non_dict_class_items():
    parsed = {"classes": [{"metadata": {}, "slot_definitions": [], "timetable": []}, "garbage"]}
    inject_source_file(parsed, "x.pdf")
    assert parsed["classes"][0]["metadata"]["source_file"] == "x.pdf"
    assert parsed["classes"][1] == "garbage"
