"""Post-extraction transforms applied to the parsed model output."""

from __future__ import annotations


def inject_source_file(parsed: dict, source_file: str) -> None:
    """Set metadata.source_file = source_file. Mutates `parsed` in place.

    Handles both single-class and {"classes": [...]} shapes.

    When the parsed object has a `classes` key with a list value, this function
    only mutates each class's `metadata`; the top-level object's `metadata`
    (if any) is left untouched.
    """
    if "classes" in parsed and isinstance(parsed["classes"], list):
        for class_obj in parsed["classes"]:
            if isinstance(class_obj, dict):
                _set_source_file(class_obj, source_file)
    else:
        _set_source_file(parsed, source_file)


def _set_source_file(class_obj: dict, source_file: str) -> None:
    metadata = class_obj.setdefault("metadata", {})
    metadata["source_file"] = source_file
