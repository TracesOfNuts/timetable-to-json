# timetable-to-json Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Python CLI that converts a school timetable file (PDF, image, or plain text) into structured JSON via Anthropic's vision API, with deterministic post-processing for `metadata.source_file` and `summary`.

**Architecture:** Vision-LLM-as-extractor with thin Python plumbing. The model produces the bulk of the JSON; the CLI injects `source_file`, computes `summary` deterministically, performs two-tier validation (structural errors vs. content warnings), and writes the file. Single-file-at-a-time CLI; no batch mode.

**Tech Stack:** Python ≥3.13 (originally ≥3.14; relaxed because 3.14 stable is not yet on the user's system and the code uses no 3.14-specific features), `anthropic` SDK, `hatchling` build backend, `uv` for install/run, `pytest` for tests, optional `python-dotenv`.

**Spec:** `docs/superpowers/specs/2026-05-05-timetable-to-json-design.md`

---

## Notes for the implementer

- The working directory is **not** a git repo at the start of this plan. Task 1 includes `git init`. If the user has already initialized one, skip that step.
- The Anthropic SDK reads `ANTHROPIC_API_KEY` from the environment automatically. The CLI does not need to pass it explicitly.
- The Anthropic SDK already retries transient errors (HTTP 408/409/429/5xx, connection errors) up to 2 times by default. Do not add custom retry logic.
- Default model id: `claude-sonnet-4-6`. Default `max_tokens`: `32000`.
- All commit messages use Conventional Commits style (`feat:`, `test:`, `chore:`, `docs:`).

---

## Task 1: Project scaffolding

**Files:**
- Create: `pyproject.toml`
- Create: `.env.example`
- Create: `src/timetable_to_json/__init__.py`
- Create: `src/timetable_to_json/__main__.py`
- Create: `src/timetable_to_json/prompts/__init__.py`
- Create: `tests/__init__.py`
- Create: `.gitignore`

- [ ] **Step 1: Initialize git repo**

```bash
git init
git add -N .  # so subsequent diffs work cleanly
```

If a git repo already exists, skip.

- [ ] **Step 2: Create `.gitignore`**

```gitignore
__pycache__/
*.py[cod]
*.egg-info/
.venv/
.env
dist/
build/
.pytest_cache/
.coverage
*.json.raw.txt
```

- [ ] **Step 3: Create `pyproject.toml`**

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "timetable-to-json"
version = "0.1.0"
description = "Convert school timetable PDFs/images/text to structured JSON"
readme = "README.md"
requires-python = ">=3.13"
dependencies = [
    "anthropic>=0.40.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "python-dotenv>=1.0",
]

[project.scripts]
timetable-to-json = "timetable_to_json.cli:main"

[tool.hatch.build.targets.wheel]
packages = ["src/timetable_to_json"]
```

- [ ] **Step 4: Create empty package files**

`src/timetable_to_json/__init__.py`:
```python
```

`src/timetable_to_json/__main__.py`:
```python
from timetable_to_json.cli import main

raise SystemExit(main())
```

`src/timetable_to_json/prompts/__init__.py`:
```python
```

`tests/__init__.py`:
```python
```

- [ ] **Step 5: Create `.env.example`**

```
ANTHROPIC_API_KEY=sk-ant-...
```

- [ ] **Step 6: Install in dev mode and verify**

```bash
uv sync --extra dev
uv run python -c "import timetable_to_json; print('ok')"
```

Expected: prints `ok`. If `uv` is not installed, fall back to `pip install -e .[dev]` inside a venv.

- [ ] **Step 7: Commit**

```bash
git add pyproject.toml .env.example .gitignore src/ tests/
git commit -m "chore: scaffold project structure"
```

---

## Task 2: System prompt content

**Files:**
- Create: `src/timetable_to_json/prompts/system.md`

This is a single markdown file containing the modified prompt. No code, no tests — content only.

- [ ] **Step 1: Create `src/timetable_to_json/prompts/system.md`**

```markdown
You are given one or more school timetables in PDF, image, or text format.

Extract the timetable into structured JSON. Return only valid JSON, with no markdown, explanation, or commentary.

Your goal is to capture every visible lesson, recess, break, administrative period, and enrichment slot accurately. Read the full timetable before producing output.

Do not guess missing or unclear information. Use null where information is not visible. When information is *visible but ambiguous* (overlapping text, blurred boundaries, sub-row bleed), record your best guess in the appropriate field and explain the uncertainty in `notes`. When information is *illegible or missing entirely*, set the field to null and explain in `notes` or `extraction_notes`.

If multiple class timetables are present, return:

```
{
  "classes": [
    { ...one timetable object per class... }
  ]
}
```

Otherwise return a single timetable object using this schema:

```
{
  "metadata": {
    "school_name": "string or null",
    "school_code": "string or null",
    "academic_year": "integer or null",
    "level": "string or null",
    "class_name": "string or null",
    "week_type": "Even | Odd | Standard | A | B | null",
    "source_file": null,
    "days_present": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
    "extraction_notes": "string or null"
  },

  "slot_definitions": [
    {
      "slot_number": "integer",
      "start_time": "HH:MM or null",
      "end_time": "HH:MM or null",
      "duration_min": "integer or null"
    }
  ],

  "timetable": [
    {
      "day": "Monday | Tuesday | Wednesday | Thursday | Friday",
      "slot_start": "integer",
      "slot_end": "integer",
      "duration_min": "integer or null",
      "cell_raw": "string or null",
      "subject_raw": "string or null",
      "subject_canonical": "string or null",
      "subject_type": "curriculum | pe | aesthetics | cce | admin | enrichment | recess | break | null",
      "bands": ["G1", "G2", "G3"],
      "room": "string or null",
      "teachers": ["string"],
      "is_recess": "boolean",
      "is_break": "boolean",
      "notes": "string or null"
    }
  ]
}
```

Always leave `metadata.source_file` as `null`. The host application fills it in.

## Extraction rules

1. Preserve the exact printed subject text in `subject_raw`. Preserve the entire raw cell text — every character visible in that cell, in reading order — in `cell_raw`.
2. Use null for illegible, blank, or missing information. Do not invent data. For ambiguous-but-visible information (overlapping text, partial obscuration), record your best guess and explain the uncertainty in `notes`.
3. Detect merged cells. If a lesson spans multiple slots, create one entry with `slot_start` and `slot_end` covering the full span.
4. If a cell contains two simultaneous subjects (e.g., `GEO / G1 HUM`), or visible sub-rows showing different subjects for different bands in the same time slot, create separate timetable entries for each subject. Each entry has the same `day`, `slot_start`, `slot_end`, and `duration_min`, but its own `bands`, `subject_raw`, `subject_canonical`, `room`, `teachers`, and `cell_raw` (each entry's `cell_raw` should reflect just that sub-row's text).
5. For bands:
   - Parse explicit annotations such as `SCI (G2,3)` as `["G2", "G3"]`.
   - If no band is shown, default to `["G1", "G2", "G3"]`.
   - If the timetable clearly shows the class has no G1 students, default unannotated subjects to `["G2", "G3"]` and explain this in `extraction_notes`.
6. Recess, lunch, break, and interval periods must have `is_recess` or `is_break` set correctly and must be excluded from curriculum totals.
7. Administrative periods such as FTT, Assembly, Flag Raising, and Pastoral should use:
   - `subject_canonical: "CCE/Assembly"`
   - `subject_type: "admin"`
8. If both Even and Odd week timetables are provided for the same class, include both as separate class objects in the `classes` array, distinguished by `metadata.week_type`.
9. If only one alternating week is provided, do not flag this as an issue.

## Canonical subject mapping

| Raw forms | Canonical | Type |
| --- | --- | --- |
| EL, English, ENG | English Language | curriculum |
| MATH, Maths, Mathematics | Mathematics | curriculum |
| SCI, Science, LS Sci | Science (Lower Secondary) | curriculum |
| MT, CL, ML, TL, Mother Tongue | Mother Tongue Language | curriculum |
| HMT, HCL, HML, Higher MT | Higher Mother Tongue | curriculum |
| GEO, Geography | Geography | curriculum |
| HIS, History | History | curriculum |
| LIT, Literature, Lit in English | Literature in English | curriculum |
| SS, Social Studies | Social Studies | curriculum |
| HUM, G1 HUM, G1 Humanities | G1 Humanities Module | curriculum |
| PE, Physical Ed | Physical Education | pe |
| ART, Art | Art | aesthetics |
| MUSIC, Music | Music | aesthetics |
| D&T, D & T, Design & Tech | Design and Technology | aesthetics |
| FCE, Food & Consumer Ed | Food and Consumer Education | aesthetics |
| CCE, Character Ed | Character and Citizenship Education | cce |
| FTT, Form Teacher Time | CCE/Assembly | admin |
| Assembly, Assem, Flag Raising | CCE/Assembly | admin |
| SDL, Self-Directed Learning | Self-Directed Learning | enrichment |
| ALP, Applied Learning | Applied Learning Programme | enrichment |
| DEP, Distinctive Education | Distinctive Education Programme | enrichment |
| CCA, Co-Curricular | Co-Curricular Activity | enrichment |
| DRAMA, Drama | Drama | aesthetics |
| ICT, Computer Studies | ICT/Computer Studies | curriculum |
| Recess | Recess | recess |
| Lunch, Break, Interval | Break | break |

If a subject is not in the mapping, choose the most reasonable canonical name and `subject_type`, but flag it in `notes`.

## Examples

**Example 1 — simple cell.** Cell text: `EL`. Disaggregates to:
```json
{
  "subject_raw": "EL",
  "subject_canonical": "English Language",
  "subject_type": "curriculum",
  "bands": ["G1", "G2", "G3"],
  "room": null,
  "teachers": [],
  "cell_raw": "EL",
  "is_recess": false,
  "is_break": false,
  "notes": null
}
```

**Example 2 — crowded cell with all four field types.** Cell text: `MATH (G2,3) Mrs Lim Rm 3-14`. Disaggregates to:
```json
{
  "subject_raw": "MATH (G2,3)",
  "subject_canonical": "Mathematics",
  "subject_type": "curriculum",
  "bands": ["G2", "G3"],
  "room": "Rm 3-14",
  "teachers": ["Mrs Lim"],
  "cell_raw": "MATH (G2,3) Mrs Lim Rm 3-14",
  "is_recess": false,
  "is_break": false,
  "notes": null
}
```

**Example 3 — split-cell, two simultaneous subjects.** Cell text: `GEO / G1 HUM`. Produces two separate entries with the same `slot_start`/`slot_end`/`day`:
```json
[
  {
    "subject_raw": "GEO",
    "subject_canonical": "Geography",
    "subject_type": "curriculum",
    "bands": ["G2", "G3"],
    "cell_raw": "GEO",
    "...": "..."
  },
  {
    "subject_raw": "G1 HUM",
    "subject_canonical": "G1 Humanities Module",
    "subject_type": "curriculum",
    "bands": ["G1"],
    "cell_raw": "G1 HUM",
    "...": "..."
  }
]
```

**Example 4 — sub-row cell, band-specific lessons.** A cell visually divided into two horizontal sub-rows: top row `G1: ART (Mrs Wong) Rm 4-12`, bottom row `G2,3: SCI (Mr Tan) Lab 2`. Produces two entries:
```json
[
  {
    "subject_raw": "ART",
    "subject_canonical": "Art",
    "subject_type": "aesthetics",
    "bands": ["G1"],
    "room": "Rm 4-12",
    "teachers": ["Mrs Wong"],
    "cell_raw": "G1: ART (Mrs Wong) Rm 4-12",
    "...": "..."
  },
  {
    "subject_raw": "SCI",
    "subject_canonical": "Science (Lower Secondary)",
    "subject_type": "curriculum",
    "bands": ["G2", "G3"],
    "room": "Lab 2",
    "teachers": ["Mr Tan"],
    "cell_raw": "G2,3: SCI (Mr Tan) Lab 2",
    "...": "..."
  }
]
```

## Before returning JSON, validate that

- Every visible timetable slot is represented.
- No lesson has `slot_end` less than `slot_start`.
- `duration_min` matches the slot span where slot times are known.
- `bands` is never empty.
- Split-slot subjects are represented as separate entries.
- Each entry's `cell_raw` matches what is visibly printed in that (sub-)cell.
- The output is valid JSON.

---

## Provenance

The original prompt this file derives from is preserved below verbatim for traceability. Differences from the original:
- The schema's `summary` block is removed (host computes it).
- `metadata.source_file` is annotated as always-null on output (host injects).
- Per-entry schema gains `cell_raw`.
- Rule 2 distinguishes illegible from ambiguous.
- Rule 8 (summary exclusions) is removed.
- An "Examples" section is added.

### Original prompt

> You are given one or more school timetables in PDF, image, or text format.
>
> Extract the timetable into structured JSON. Return only valid JSON, with no markdown, explanation, or commentary.
>
> Your goal is to capture every visible lesson, recess, break, administrative period, and enrichment slot accurately. Read the full timetable before producing output.
>
> Do not guess missing or unclear information. Use null where information is not visible, and explain uncertainty in notes or extraction_notes.
>
> If multiple class timetables are present, return:
>
> ```
> {
>   "classes": [
>     { ...one timetable object per class... }
>   ]
> }
> ```
>
> Otherwise return a single timetable object using this schema:
>
> ```
> {
>   "metadata": { "school_name": "string or null", "school_code": "string or null", "academic_year": "integer or null", "level": "string or null", "class_name": "string or null", "week_type": "Even | Odd | Standard | A | B | null", "source_file": "string or null", "days_present": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"], "extraction_notes": "string or null" },
>   "slot_definitions": [ { "slot_number": "integer", "start_time": "HH:MM or null", "end_time": "HH:MM or null", "duration_min": "integer or null" } ],
>   "timetable": [ { "day": "Monday | Tuesday | Wednesday | Thursday | Friday", "slot_start": "integer", "slot_end": "integer", "duration_min": "integer or null", "subject_raw": "string or null", "subject_canonical": "string or null", "subject_type": "curriculum | pe | aesthetics | cce | admin | enrichment | recess | break | null", "bands": ["G1", "G2", "G3"], "room": "string or null", "teachers": ["string"], "is_recess": "boolean", "is_break": "boolean", "notes": "string or null" } ],
>   "summary": { "total_curriculum_slots": "integer", "per_subject_minutes": { "subject_canonical": { "G1": "integer", "G2": "integer", "G3": "integer" } }, "per_subject_minutes_notes": "string or null" }
> }
> ```
>
> Extraction rules:
>
> 1. Preserve the exact printed subject text in subject_raw.
> 2. Use null for illegible, blank, or missing information. Do not invent data.
> 3. Detect merged cells. If a lesson spans multiple slots, create one entry with slot_start and slot_end covering the full span.
> 4. If a cell contains two simultaneous subjects, such as "GEO / G1 HUM", create separate timetable entries for each subject with the same day, slot_start, slot_end, and duration.
> 5. For bands: parse explicit annotations such as "SCI (G2,3)" as ["G2", "G3"]; if no band is shown, default to ["G1", "G2", "G3"]; if the timetable clearly shows the class has no G1 students, default unannotated subjects to ["G2", "G3"] and explain this in extraction_notes.
> 6. Recess, lunch, break, and interval periods must have is_recess or is_break set correctly and must be excluded from curriculum totals.
> 7. Administrative periods such as FTT, Assembly, Flag Raising, and Pastoral should use subject_canonical: "CCE/Assembly" and subject_type: "admin".
> 8. Summary totals must exclude recess, break, and admin slots.
> 9. If both Even and Odd week timetables are provided for the same class, include both timetable objects and add weekly_average_minutes where appropriate.
> 10. If only one alternating week is provided, do not compute averages. Note this clearly.
>
> Canonical subject mapping: EL/English/ENG → English Language | curriculum; MATH/Maths/Mathematics → Mathematics | curriculum; SCI/Science/LS Sci → Science (Lower Secondary) | curriculum; MT/CL/ML/TL/Mother Tongue → Mother Tongue Language | curriculum; HMT/HCL/HML/Higher MT → Higher Mother Tongue | curriculum; GEO/Geography → Geography | curriculum; HIS/History → History | curriculum; LIT/Literature/Lit in English → Literature in English | curriculum; SS/Social Studies → Social Studies | curriculum; HUM/G1 HUM/G1 Humanities → G1 Humanities Module | curriculum; PE/Physical Ed → Physical Education | pe; ART/Art → Art | aesthetics; MUSIC/Music → Music | aesthetics; D&T/D & T/Design & Tech → Design and Technology | aesthetics; FCE/Food & Consumer Ed → Food and Consumer Education | aesthetics; CCE/Character Ed → Character and Citizenship Education | cce; FTT/Form Teacher Time → CCE/Assembly | admin; Assembly/Assem/Flag Raising → CCE/Assembly | admin; SDL/Self-Directed Learning → Self-Directed Learning | enrichment; ALP/Applied Learning → Applied Learning Programme | enrichment; DEP/Distinctive Education → Distinctive Education Programme | enrichment; CCA/Co-Curricular → Co-Curricular Activity | enrichment; DRAMA/Drama → Drama | aesthetics; ICT/Computer Studies → ICT/Computer Studies | curriculum; Recess → Recess | recess; Lunch/Break/Interval → Break | break.
>
> If a subject is not in the mapping, choose the most reasonable canonical name and subject_type, but flag it in notes.
>
> Before returning JSON, validate that: every visible timetable slot is represented; no lesson has slot_end less than slot_start; duration_min matches the slot span where slot times are known; bands is never empty; split-slot subjects are represented as separate entries; per_subject_minutes excludes recess, break, and admin periods; the output is valid JSON.
```

- [ ] **Step 2: Verify the file is included as a package resource**

```bash
uv run python -c "from importlib.resources import files; print(files('timetable_to_json.prompts').joinpath('system.md').read_text(encoding='utf-8')[:200])"
```

Expected: prints the first 200 characters of the prompt.

- [ ] **Step 3: Commit**

```bash
git add src/timetable_to_json/prompts/system.md
git commit -m "feat: add system prompt with cell_raw, ambiguity rule, and examples"
```

---

## Task 3: Validation module

Test-driven. Write all tests first, run them to confirm they fail, then implement.

**Files:**
- Create: `src/timetable_to_json/validate.py`
- Create: `tests/test_validate.py`
- Create: `tests/fixtures/valid_single_class.json`
- Create: `tests/fixtures/structural_missing_timetable.json`
- Create: `tests/fixtures/content_slot_order.json`
- Create: `tests/fixtures/content_empty_bands.json`
- Create: `tests/fixtures/content_bad_day.json`
- Create: `tests/fixtures/content_duration_mismatch.json`
- Create: `tests/fixtures/valid_multi_class.json`

- [ ] **Step 1: Create fixture `valid_single_class.json`**

```json
{
  "metadata": {
    "school_name": "Test School",
    "school_code": null,
    "academic_year": 2026,
    "level": "Sec 2",
    "class_name": "2A",
    "week_type": "Standard",
    "source_file": null,
    "days_present": ["Monday"],
    "extraction_notes": null
  },
  "slot_definitions": [
    {"slot_number": 1, "start_time": "08:00", "end_time": "08:30", "duration_min": 30},
    {"slot_number": 2, "start_time": "08:30", "end_time": "09:00", "duration_min": 30}
  ],
  "timetable": [
    {
      "day": "Monday", "slot_start": 1, "slot_end": 2, "duration_min": 60,
      "cell_raw": "EL", "subject_raw": "EL", "subject_canonical": "English Language",
      "subject_type": "curriculum", "bands": ["G1", "G2", "G3"],
      "room": null, "teachers": [], "is_recess": false, "is_break": false, "notes": null
    }
  ]
}
```

- [ ] **Step 2: Create fixture `structural_missing_timetable.json`**

```json
{
  "metadata": {"school_name": "X", "days_present": []},
  "slot_definitions": []
}
```

- [ ] **Step 3: Create fixture `content_slot_order.json`**

Same as `valid_single_class.json` but with one entry where `slot_end` < `slot_start`.

```json
{
  "metadata": {"school_name": null, "school_code": null, "academic_year": null, "level": null, "class_name": null, "week_type": null, "source_file": null, "days_present": [], "extraction_notes": null},
  "slot_definitions": [],
  "timetable": [
    {
      "day": "Monday", "slot_start": 3, "slot_end": 1, "duration_min": null,
      "cell_raw": "EL", "subject_raw": "EL", "subject_canonical": "English Language",
      "subject_type": "curriculum", "bands": ["G1", "G2", "G3"],
      "room": null, "teachers": [], "is_recess": false, "is_break": false, "notes": null
    }
  ]
}
```

- [ ] **Step 4: Create fixture `content_empty_bands.json`**

```json
{
  "metadata": {"school_name": null, "school_code": null, "academic_year": null, "level": null, "class_name": null, "week_type": null, "source_file": null, "days_present": [], "extraction_notes": null},
  "slot_definitions": [],
  "timetable": [
    {
      "day": "Monday", "slot_start": 1, "slot_end": 1, "duration_min": null,
      "cell_raw": "EL", "subject_raw": "EL", "subject_canonical": "English Language",
      "subject_type": "curriculum", "bands": [],
      "room": null, "teachers": [], "is_recess": false, "is_break": false, "notes": null
    }
  ]
}
```

- [ ] **Step 5: Create fixture `content_bad_day.json`**

```json
{
  "metadata": {"school_name": null, "school_code": null, "academic_year": null, "level": null, "class_name": null, "week_type": null, "source_file": null, "days_present": [], "extraction_notes": null},
  "slot_definitions": [],
  "timetable": [
    {
      "day": "Funday", "slot_start": 1, "slot_end": 1, "duration_min": null,
      "cell_raw": "EL", "subject_raw": "EL", "subject_canonical": "English Language",
      "subject_type": "curriculum", "bands": ["G1"],
      "room": null, "teachers": [], "is_recess": false, "is_break": false, "notes": null
    }
  ]
}
```

- [ ] **Step 6: Create fixture `content_duration_mismatch.json`**

Slot durations sum to 60 min; entry claims 90 min.

```json
{
  "metadata": {"school_name": null, "school_code": null, "academic_year": null, "level": null, "class_name": null, "week_type": null, "source_file": null, "days_present": [], "extraction_notes": null},
  "slot_definitions": [
    {"slot_number": 1, "start_time": "08:00", "end_time": "08:30", "duration_min": 30},
    {"slot_number": 2, "start_time": "08:30", "end_time": "09:00", "duration_min": 30}
  ],
  "timetable": [
    {
      "day": "Monday", "slot_start": 1, "slot_end": 2, "duration_min": 90,
      "cell_raw": "EL", "subject_raw": "EL", "subject_canonical": "English Language",
      "subject_type": "curriculum", "bands": ["G1"],
      "room": null, "teachers": [], "is_recess": false, "is_break": false, "notes": null
    }
  ]
}
```

- [ ] **Step 7: Create fixture `valid_multi_class.json`**

Two classes wrapped in `classes` array. Reuse the single-class shape twice.

```json
{
  "classes": [
    {
      "metadata": {"school_name": "Test", "school_code": null, "academic_year": null, "level": null, "class_name": "2A", "week_type": "Even", "source_file": null, "days_present": [], "extraction_notes": null},
      "slot_definitions": [],
      "timetable": [
        {"day": "Monday", "slot_start": 1, "slot_end": 1, "duration_min": null, "cell_raw": "EL", "subject_raw": "EL", "subject_canonical": "English Language", "subject_type": "curriculum", "bands": ["G1"], "room": null, "teachers": [], "is_recess": false, "is_break": false, "notes": null}
      ]
    },
    {
      "metadata": {"school_name": "Test", "school_code": null, "academic_year": null, "level": null, "class_name": "2A", "week_type": "Odd", "source_file": null, "days_present": [], "extraction_notes": null},
      "slot_definitions": [],
      "timetable": [
        {"day": "Monday", "slot_start": 1, "slot_end": 1, "duration_min": null, "cell_raw": "MATH", "subject_raw": "MATH", "subject_canonical": "Mathematics", "subject_type": "curriculum", "bands": ["G1"], "room": null, "teachers": [], "is_recess": false, "is_break": false, "notes": null}
      ]
    }
  ]
}
```

- [ ] **Step 8: Write `tests/test_validate.py`**

```python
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
```

- [ ] **Step 9: Run tests to confirm they fail**

```bash
uv run pytest tests/test_validate.py -v
```

Expected: every test fails with `ImportError` or `ModuleNotFoundError` for `timetable_to_json.validate`.

- [ ] **Step 10: Implement `src/timetable_to_json/validate.py`**

```python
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
```

- [ ] **Step 11: Run tests to confirm they pass**

```bash
uv run pytest tests/test_validate.py -v
```

Expected: all tests pass.

- [ ] **Step 12: Commit**

```bash
git add src/timetable_to_json/validate.py tests/test_validate.py tests/fixtures/
git commit -m "feat: add two-tier validation (structural errors + content warnings)"
```

---

## Task 4: Summary computation

Test-driven. Computes `summary.total_curriculum_slots` and `summary.per_subject_minutes` per band, deterministically, from the `timetable` array.

**Files:**
- Create: `src/timetable_to_json/summary.py`
- Create: `tests/test_summary.py`
- Create: `tests/fixtures/timetable_with_bands.json`
- Create: `tests/fixtures/timetable_with_recess_break.json`

- [ ] **Step 1: Create fixture `timetable_with_bands.json`**

A timetable array (just the list — fixture for unit tests of `compute_summary`).

```json
[
  {"day": "Monday", "slot_start": 1, "slot_end": 1, "duration_min": 30, "cell_raw": "EL", "subject_raw": "EL", "subject_canonical": "English Language", "subject_type": "curriculum", "bands": ["G1", "G2", "G3"], "room": null, "teachers": [], "is_recess": false, "is_break": false, "notes": null},
  {"day": "Monday", "slot_start": 2, "slot_end": 2, "duration_min": 30, "cell_raw": "MATH (G2,3)", "subject_raw": "MATH (G2,3)", "subject_canonical": "Mathematics", "subject_type": "curriculum", "bands": ["G2", "G3"], "room": null, "teachers": [], "is_recess": false, "is_break": false, "notes": null},
  {"day": "Monday", "slot_start": 2, "slot_end": 2, "duration_min": 30, "cell_raw": "G1 HUM", "subject_raw": "G1 HUM", "subject_canonical": "G1 Humanities Module", "subject_type": "curriculum", "bands": ["G1"], "room": null, "teachers": [], "is_recess": false, "is_break": false, "notes": null}
]
```

- [ ] **Step 2: Create fixture `timetable_with_recess_break.json`**

```json
[
  {"day": "Monday", "slot_start": 1, "slot_end": 1, "duration_min": 30, "cell_raw": "EL", "subject_raw": "EL", "subject_canonical": "English Language", "subject_type": "curriculum", "bands": ["G1", "G2", "G3"], "room": null, "teachers": [], "is_recess": false, "is_break": false, "notes": null},
  {"day": "Monday", "slot_start": 2, "slot_end": 2, "duration_min": 30, "cell_raw": "Recess", "subject_raw": "Recess", "subject_canonical": "Recess", "subject_type": "recess", "bands": ["G1", "G2", "G3"], "room": null, "teachers": [], "is_recess": true, "is_break": false, "notes": null},
  {"day": "Monday", "slot_start": 3, "slot_end": 3, "duration_min": 30, "cell_raw": "FTT", "subject_raw": "FTT", "subject_canonical": "CCE/Assembly", "subject_type": "admin", "bands": ["G1", "G2", "G3"], "room": null, "teachers": [], "is_recess": false, "is_break": false, "notes": null},
  {"day": "Monday", "slot_start": 4, "slot_end": 4, "duration_min": 30, "cell_raw": "Lunch", "subject_raw": "Lunch", "subject_canonical": "Break", "subject_type": "break", "bands": ["G1", "G2", "G3"], "room": null, "teachers": [], "is_recess": false, "is_break": true, "notes": null}
]
```

- [ ] **Step 3: Write `tests/test_summary.py`**

```python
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
```

- [ ] **Step 4: Run tests to confirm they fail**

```bash
uv run pytest tests/test_summary.py -v
```

Expected: tests fail with `ModuleNotFoundError`.

- [ ] **Step 5: Implement `src/timetable_to_json/summary.py`**

```python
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
```

- [ ] **Step 6: Run tests to confirm they pass**

```bash
uv run pytest tests/test_summary.py -v
```

Expected: all tests pass.

- [ ] **Step 7: Commit**

```bash
git add src/timetable_to_json/summary.py tests/test_summary.py tests/fixtures/timetable_with_bands.json tests/fixtures/timetable_with_recess_break.json
git commit -m "feat: compute summary deterministically from timetable array"
```

---

## Task 5: Metadata source_file injection

Test-driven. The CLI must inject the input filename into `metadata.source_file` for both single-class and multi-class outputs. This is a small helper.

**Files:**
- Create: `src/timetable_to_json/postprocess.py`
- Create: `tests/test_metadata.py`

- [ ] **Step 1: Write `tests/test_metadata.py`**

```python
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
```

- [ ] **Step 2: Run tests to confirm they fail**

```bash
uv run pytest tests/test_metadata.py -v
```

Expected: tests fail with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `src/timetable_to_json/postprocess.py`**

```python
"""Post-extraction transforms applied to the parsed model output."""

from __future__ import annotations


def inject_source_file(parsed: dict, source_file: str) -> None:
    """Set metadata.source_file = source_file. Mutates `parsed` in place.

    Handles both single-class and {"classes": [...]} shapes.
    """
    if "classes" in parsed and isinstance(parsed["classes"], list):
        for class_obj in parsed["classes"]:
            _set_source_file(class_obj, source_file)
    else:
        _set_source_file(parsed, source_file)


def _set_source_file(class_obj: dict, source_file: str) -> None:
    metadata = class_obj.setdefault("metadata", {})
    metadata["source_file"] = source_file
```

- [ ] **Step 4: Run tests to confirm they pass**

```bash
uv run pytest tests/test_metadata.py -v
```

Expected: all tests pass.

- [ ] **Step 5: Commit**

```bash
git add src/timetable_to_json/postprocess.py tests/test_metadata.py
git commit -m "feat: inject source_file into metadata post-extraction"
```

---

## Task 6: Extract module (API call + input encoding)

This module is exercised by the manual smoke test, not unit tests (per spec). Direct implementation.

**Files:**
- Create: `src/timetable_to_json/extract.py`

- [ ] **Step 1: Implement `src/timetable_to_json/extract.py`**

```python
"""Send a timetable file to the Anthropic API and parse the JSON response."""

from __future__ import annotations

import base64
import json
import logging
import re
import time
from importlib.resources import files
from pathlib import Path

import anthropic

logger = logging.getLogger(__name__)

PDF_EXTS = {".pdf"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
IMAGE_MEDIA_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


def _load_system_prompt() -> str:
    return files("timetable_to_json.prompts").joinpath("system.md").read_text(encoding="utf-8")


SYSTEM_PROMPT = _load_system_prompt()


class ExtractionError(Exception):
    """Raised when the model's response cannot be parsed as JSON."""

    def __init__(self, message: str, raw_response: str) -> None:
        super().__init__(message)
        self.raw_response = raw_response


def build_user_content(path: Path) -> list[dict]:
    suffix = path.suffix.lower()
    if suffix in PDF_EXTS:
        data = base64.standard_b64encode(path.read_bytes()).decode("ascii")
        return [{
            "type": "document",
            "source": {"type": "base64", "media_type": "application/pdf", "data": data},
        }]
    if suffix in IMAGE_EXTS:
        media_type = IMAGE_MEDIA_TYPES[suffix]
        data = base64.standard_b64encode(path.read_bytes()).decode("ascii")
        return [{
            "type": "image",
            "source": {"type": "base64", "media_type": media_type, "data": data},
        }]
    return [{"type": "text", "text": path.read_text(encoding="utf-8")}]


def extract(path: Path, model: str, max_tokens: int, client: anthropic.Anthropic) -> dict:
    content = build_user_content(path)

    started = time.monotonic()
    response = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": content}],
    )
    elapsed_ms = int((time.monotonic() - started) * 1000)

    request_id = getattr(response, "_request_id", None) or getattr(response, "id", None)
    usage = getattr(response, "usage", None)
    if usage is not None:
        logger.info(
            "model=%s request_id=%s input_tokens=%s output_tokens=%s elapsed_ms=%d",
            model, request_id, usage.input_tokens, usage.output_tokens, elapsed_ms,
        )
    else:
        logger.info("model=%s request_id=%s elapsed_ms=%d", model, request_id, elapsed_ms)

    text = _extract_text(response)
    return _parse_json(text)


def _extract_text(response: anthropic.types.Message) -> str:
    parts = []
    for block in response.content:
        if getattr(block, "type", None) == "text":
            parts.append(block.text)
    return "".join(parts)


def _parse_json(text: str) -> dict:
    candidate = text.strip()
    fence_match = _FENCE_RE.match(candidate)
    if fence_match:
        candidate = fence_match.group(1).strip()

    try:
        return json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise ExtractionError(f"Model response is not valid JSON: {exc}", raw_response=text) from exc
```

- [ ] **Step 2: Verify the module imports cleanly**

```bash
uv run python -c "from timetable_to_json.extract import extract, ExtractionError, build_user_content; print('ok')"
```

Expected: prints `ok`.

- [ ] **Step 3: Commit**

```bash
git add src/timetable_to_json/extract.py
git commit -m "feat: add extract module (input encoding + Anthropic call + JSON parsing)"
```

---

## Task 7: CLI orchestration

Wires everything together. Direct implementation; smoke test against `Courage_1.pdf` at the end.

**Files:**
- Create: `src/timetable_to_json/cli.py`

- [ ] **Step 1: Implement `src/timetable_to_json/cli.py`**

```python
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
        sys.stdout.write(text)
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
```

- [ ] **Step 2: Verify CLI is wired up**

```bash
uv run timetable-to-json --help
```

Expected: prints the argparse help text including `path`, `--model`, `--stdout`, `-v`.

- [ ] **Step 3: Smoke test against Courage_1.pdf**

Set `ANTHROPIC_API_KEY` (env or `.env` file), then:

```bash
uv run timetable-to-json Courage_1.pdf -v
```

Expected:
- Logs to stderr include `model=claude-sonnet-4-6`, request id, input/output token counts, elapsed ms.
- Stdout prints the path of the new file: `Courage_1.json`.
- `Courage_1.json` exists and is valid JSON. Visually inspect it: `metadata.source_file` should equal `"Courage_1.pdf"`, `summary.total_curriculum_slots` should be a positive integer, and `timetable[*].cell_raw` should hold the raw cell text for each entry.

- [ ] **Step 4: Spot-check disaggregation**

Open `Courage_1.json` and pick 3–5 random entries. For each:
- Compare `cell_raw` to the corresponding cell in `Courage_1.pdf`.
- Confirm `subject_raw`, `room`, `teachers`, `bands` match what's visible.
- If any are wrong, file a note for prompt iteration — do not block the commit on this; the prompt is iterative.

- [ ] **Step 5: Run the full test suite to confirm nothing regressed**

```bash
uv run pytest -v
```

Expected: all tests in `test_validate.py`, `test_summary.py`, `test_metadata.py` pass.

- [ ] **Step 6: Commit**

```bash
git add src/timetable_to_json/cli.py
git commit -m "feat: add CLI entry point with two-tier validation and summary attach"
```

---

## Task 8: README and smoke script

**Files:**
- Create: `README.md`
- Create: `scripts/smoke.py`

- [ ] **Step 1: Write `README.md`**

```markdown
# timetable-to-json

Convert a school timetable file (PDF, image, or plain text) into structured JSON. Uses Claude vision to read the timetable; computes the summary block deterministically from the parsed timetable array.

## Install

Requires Python ≥ 3.14.

```bash
uv tool install .
```

Or for development:

```bash
uv sync --extra dev
```

## Configure

```bash
cp .env.example .env
# Edit .env to set ANTHROPIC_API_KEY
```

The CLI also reads `ANTHROPIC_API_KEY` directly from the environment; `.env` is only used when `python-dotenv` is installed.

## Usage

```bash
timetable-to-json path/to/timetable.pdf
```

Writes `path/to/timetable.json` next to the input. Pretty-printed UTF-8 with non-ASCII characters preserved.

Options:

- `--model MODEL` — override the default model id (default: `claude-sonnet-4-6`).
- `--stdout` — print JSON to stdout instead of writing a file.
- `-v`, `--verbose` — log model id, request id, token counts, and duration to stderr.

## Inputs

- PDF (`.pdf`)
- Images (`.png`, `.jpg`, `.jpeg`, `.webp`)
- Plain text (anything else, read as UTF-8)

## Output schema

See `docs/superpowers/specs/2026-05-05-timetable-to-json-design.md` for the full schema. Key fields:

- `metadata.source_file` — always the input filename (CLI-injected).
- `summary` — total curriculum slots and per-subject minutes per band (CLI-computed).
- `timetable[].cell_raw` — verbatim source text for each cell, useful for auditing extraction.

## Exit codes

- `0` — success (content warnings, if any, printed to stderr).
- non-zero — hard error: missing API key, API error, model returned non-JSON, or structural validation failed. The raw model response is dumped to `<input-stem>.raw.txt`.

## Tests

```bash
uv run pytest -v
```

## Spec

`docs/superpowers/specs/2026-05-05-timetable-to-json-design.md`
```

- [ ] **Step 2: Write `scripts/smoke.py`**

```python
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
```

- [ ] **Step 3: Run smoke script**

```bash
uv run python scripts/smoke.py
```

Expected: prints class summaries with non-zero entry counts and at least a few subjects per class.

- [ ] **Step 4: Commit**

```bash
git add README.md scripts/smoke.py
git commit -m "docs: add README and smoke script"
```

---

## Done

After Task 8:
- `uv run pytest -v` shows all unit tests passing.
- `uv run timetable-to-json Courage_1.pdf` produces `Courage_1.json` with the expected schema.
- `uv run python scripts/smoke.py` summarizes the result.
- The repo has 8 commits, one per task.

If extraction quality on `Courage_1.pdf` is imperfect (subjects misclassified, sub-rows misread), iterate on `prompts/system.md` — primarily by adding more concrete few-shot examples drawn from the actual failure mode. Each prompt iteration is its own commit (`prompt: ...`).
