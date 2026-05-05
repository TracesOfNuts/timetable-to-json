# timetable-to-json — Design

**Date:** 2026-05-05
**Status:** Revised after grill-me pass; spec under user review

## Goal

A reusable Python CLI that converts a single school timetable file (PDF, image, or plain text) into structured JSON conforming to the project's extraction schema. The model performs the visual extraction; the CLI is plumbing — input encoding, post-processing of deterministic fields (`source_file`, `summary`), validation, and file output.

## Output Schema

The CLI writes one JSON file per input. The shape depends on whether the source contains a single class timetable or multiple.

**Single class** — the file is a single `class_object`:

```jsonc
{
  "metadata": {
    "school_name": "string | null",
    "school_code": "string | null",
    "academic_year": "integer | null",
    "level": "string | null",
    "class_name": "string | null",
    "week_type": "Even | Odd | Standard | A | B | null",
    "source_file": "string",            // CLI injected, never null
    "days_present": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
    "extraction_notes": "string | null"
  },

  "slot_definitions": [
    {
      "slot_number": "integer",
      "start_time": "HH:MM | null",
      "end_time": "HH:MM | null",
      "duration_min": "integer | null"
    }
  ],

  "timetable": [
    {
      "day": "Monday | Tuesday | Wednesday | Thursday | Friday",
      "slot_start": "integer",
      "slot_end": "integer",
      "duration_min": "integer | null",
      "cell_raw": "string | null",                  // verbatim cell text (Q13)
      "subject_raw": "string | null",
      "subject_canonical": "string | null",
      "subject_type": "curriculum | pe | aesthetics | cce | admin | enrichment | recess | break | null",
      "bands": ["G1" | "G2" | "G3", ...],           // never empty
      "room": "string | null",
      "teachers": ["string", ...],
      "is_recess": "boolean",
      "is_break": "boolean",
      "notes": "string | null"
    }
  ],

  "summary": {                                       // CLI computed (Q4)
    "total_curriculum_slots": "integer",
    "per_subject_minutes": {
      "<subject_canonical>": {
        "G1": "integer",
        "G2": "integer",
        "G3": "integer"
      }
    },
    "per_subject_minutes_notes": "string | null"
  }
}
```

**Multiple classes** — the file is a `classes` wrapper:

```jsonc
{
  "classes": [
    { /* class_object as above */ },
    { /* class_object as above */ }
  ]
}
```

Each `class_object` inside the wrapper carries its own `metadata`, `slot_definitions`, `timetable`, and `summary`. `source_file` is injected into every class's `metadata`. `summary` is computed independently per class.

**Even/Odd weeks** — if a single class has both Even and Odd week timetables, both appear as separate `class_object`s in the `classes` array, distinguished by `metadata.week_type`. The CLI does not compute weekly averages across them in v1 (the user's original prompt rule 9 mentions `weekly_average_minutes`, but cross-class averaging is out of scope here). If only one week is provided, `metadata.extraction_notes` flags this.

### Differences from the user's original prompt schema

- **Added:** `timetable[].cell_raw` (Q13).
- **Field always set by CLI:** `metadata.source_file` (no longer `null` in practice — Q1).
- **Field always set by CLI:** `summary.total_curriculum_slots` and `summary.per_subject_minutes` (Q4).
- **Otherwise unchanged.**

## Cell-Disaggregation Hardening

Real timetable cells typically pack 4+ pieces of information (subject, room, band/SBB level, teacher) with overlapping text and sub-row splits. The design hardens extraction quality on this front through three coupled mechanisms:

1. **Verbatim source preservation (Q13).** Each `timetable` entry gains a `cell_raw: string | null` field — the exact printed text the model sees in the cell, before any disaggregation. This gives a debugging trail when disaggregation goes wrong and allows re-processing without re-OCR.
2. **Few-shot examples (Q14).** The system prompt includes 2–3 worked text examples showing how to disaggregate a crowded cell into the structured schema. Examples cover: a simple single-subject cell, a crowded cell with all four field types, a split-cell with two simultaneous subjects, and a sub-row cell where different bands take different subjects in the same slot.
3. **Ambiguity policy (Q15).** Rule 2 in the prompt is extended to distinguish *illegible* (null + note) from *ambiguous* (best guess in field + note flagging the uncertainty). Combined with `cell_raw`, this lets the user audit whatever disaggregation choices the model made.

Cell layouts that span multiple columns or split into sub-rows are already handled structurally:
- Multi-slot cells → existing rule 3 (single entry with `slot_start`/`slot_end` covering the span).
- Sub-row cells with band-specific subjects → existing rule 4 (separate entries, same slot range, different `bands`).

The few-shot examples must demonstrate both layouts so the model applies the rules correctly.

## Non-Goals

- Batch processing or parallelism.
- Custom retries (the Anthropic SDK retries transient errors by default).
- Deterministic PDF parsing fallback (no `pypdf`/`pdf2image`).
- Web UI or service deployment.
- Strict JSON-schema enforcement via `jsonschema`. Lightweight custom validation is enough.
- Cross-class averaging (e.g., `summary.weekly_average_minutes` across Even/Odd weeks for the same class). User can derive offline.

## Division of Responsibility (Model vs. CLI)

A clear split derived from grill-me decisions:

| Concern | Owner | Reason |
| --- | --- | --- |
| Reading the timetable image / PDF | Model | Vision task |
| Parsing merged cells, split-slot subjects | Model | Visual / contextual |
| Mapping `subject_raw` → `subject_canonical` + `subject_type` | Model | Categorical inference with context (handles abbreviation variants, school-specific conventions) |
| `metadata.source_file` | **CLI** | Filename isn't visible to the model |
| `summary.total_curriculum_slots`, `summary.per_subject_minutes` per band | **CLI** | Arithmetic; LLMs miscount, especially with band-restricted entries (`SCI (G2,3)`) |
| Per-class transforms when output is `{classes: [...]}` | CLI | Same logic, applied to each class |

Consequence: the prompt is *shorter* than the user's original — the `summary` block and `source_file` field are removed from the schema description, and validation rule 8 ("Summary totals must exclude…") is dropped. The original full prompt is preserved verbatim as a `## Provenance` appendix in `system.md`.

## User-Facing Behavior

```
timetable-to-json <path> [--model MODEL] [--stdout] [-v]
```

- `<path>` — single file. Extension determines input handling:
  - `.pdf` → sent as `document` content block.
  - `.png` / `.jpg` / `.jpeg` / `.webp` → sent as `image` content block.
  - `.txt` or other → read as UTF-8 text and sent as `text` content block.
- `--model` — overrides the default model id. Default: `claude-sonnet-4-6`. Pass-through; not whitelisted (the API rejects unsupported models with its own error).
- `--stdout` — print JSON to stdout instead of writing a file.
- `-v` — enable INFO logging (model used, input/output tokens, request id, duration). Default level is WARNING. All log output goes to stderr.
- Default output: `<input-stem>.json` written next to the input. Pretty-printed (`indent=2`, `ensure_ascii=False`, trailing newline). Existing files are silently overwritten.
- Multi-class extractions write a single file containing `{"classes": [...]}`.

### Exit codes

- `0` — JSON parsed, structural validation passed, file written. Content warnings (if any) printed to stderr.
- non-zero — hard error: missing API key, Anthropic API error, model returned non-JSON, structural validation failed (missing top-level keys, no `timetable` array, wrong wrapper).

On non-JSON or structural-validation failure, the raw model response is dumped to `<input-stem>.raw.txt` next to the would-be output for inspection.

## Architecture

```
timetable-to-json/
├── pyproject.toml              # hatchling backend; console_script: timetable-to-json
├── .env.example                # ANTHROPIC_API_KEY=...
├── README.md
├── src/timetable_to_json/
│   ├── __init__.py             # empty (package consumed via CLI)
│   ├── __main__.py             # python -m timetable_to_json → cli.main()
│   ├── cli.py                  # argparse, logging setup, orchestration
│   ├── extract.py              # build user content, call API, parse JSON
│   ├── summary.py              # compute_summary(timetable) → dict
│   ├── validate.py             # validate(parsed) → (structural_errors, content_warnings)
│   └── prompts/
│       ├── __init__.py         # empty
│       └── system.md           # the system prompt (loaded via importlib.resources)
└── tests/
    ├── test_validate.py
    ├── test_summary.py
    ├── test_metadata.py        # source_file injection (single + multi-class)
    └── fixtures/
        ├── valid_single_class.json
        ├── valid_multi_class.json
        ├── structural_missing_timetable.json
        ├── content_slot_order.json
        ├── content_empty_bands.json
        ├── content_bad_day.json
        ├── content_duration_mismatch.json
        ├── timetable_with_bands.json
        └── timetable_with_recess_break.json
```

### Module responsibilities

**`prompts/system.md`** — The system prompt as Markdown. Edited as a real markdown file with editor tooling. Loaded once at module-import time via `importlib.resources.files("timetable_to_json.prompts").joinpath("system.md").read_text(encoding="utf-8")`. Packaged as a resource so it ships with `uv tool install .`. Contents derived from the user's original prompt with these adjustments (see "Division of Responsibility" and "Cell-Disaggregation Hardening"):
  - Schema's `summary` block removed; `metadata.source_file` annotated as "leave null — CLI fills this in".
  - Schema's per-entry shape gains `cell_raw: string | null`.
  - Rule 2 extended to distinguish illegible (null + note) vs. ambiguous (best guess + note).
  - Rule 8 ("Summary totals must exclude…") and the `per_subject_minutes excludes…` validation reminder are removed.
  - A new "Examples" section adds 2–3 worked text examples covering: simple cell, crowded cell with all four field types, split-cell with two simultaneous subjects, and sub-row cell with band-specific subjects.

The original prompt is preserved verbatim in a `## Provenance` appendix for traceability.

**`extract.py`**
- `build_user_content(path: Path) -> list[dict]` — reads the file, returns the appropriate Anthropic content-block list (document / image / text).
- `extract(path: Path, model: str, max_tokens: int, client: anthropic.Anthropic) -> dict` — builds the request, calls `messages.create` with `system=SYSTEM_PROMPT`, parses the response into a dict. Logs the model, request id, input/output token counts, and duration at INFO level. Strips ```` ```json ```` fences defensively if present. Raises `ExtractionError` on parse failure with the raw response attached.
- Default `max_tokens=32000`. Not exposed as a flag — `max_tokens` is a cap, not an allocation, so a high default is free.

**`summary.py`**
- `compute_summary(timetable: list[dict], slot_definitions: list[dict]) -> dict` — iterates over `timetable`, derives `total_curriculum_slots` and `per_subject_minutes` keyed by `subject_canonical` and band (G1/G2/G3). Excludes entries with `subject_type` in `{recess, break, admin}`. Handles band-restricted entries (`bands: ["G2", "G3"]`) by only adding minutes to those bands. Uses each entry's `duration_min`; falls back to slot-span × slot duration if `duration_min` is null and slot times are known.

**`validate.py`**
- `validate(parsed: dict) -> tuple[list[str], list[str]]` — returns `(structural_errors, content_warnings)`. Handles both single-class and `classes`-wrapped outputs by recursing into each class for the per-entry checks.
- **Structural** (any → hard error):
  - Top-level keys present: `metadata`, `slot_definitions`, `timetable` (or `classes` wrapper containing those).
  - `timetable` is a list.
- **Content** (any → stderr warning):
  - Each `timetable` entry: `slot_end >= slot_start`.
  - `bands` is a non-empty list.
  - `day` ∈ `{Monday, Tuesday, Wednesday, Thursday, Friday}`.
  - If `slot_definitions` has `start_time` and `end_time`, `duration_min` is consistent with the spanned slots (within 1-minute tolerance).
- Note: validation does **not** check `summary` content — the CLI computes summary deterministically, so it's correct by construction.

**`cli.py`**
- `main(argv=None) -> int` — parses args, configures `logging` (WARNING default, INFO with `-v`), loads `.env` if `python-dotenv` is importable (soft fail otherwise), instantiates `anthropic.Anthropic` (SDK picks up `ANTHROPIC_API_KEY`).
- Calls `extract.extract(...)`, then post-processes:
  1. Inject `metadata.source_file = <input filename>`. For `classes`-wrapped output, inject into each class's `metadata`.
  2. Compute `summary` via `summary.compute_summary(...)` and assign. For multi-class, per class.
- Calls `validate.validate(...)`. If any structural errors → log them, dump raw response to `<stem>.raw.txt`, return non-zero. Otherwise log content warnings to stderr.
- Writes output (file or stdout) and returns 0.
- Handles `anthropic.APIError`, `ExtractionError`, and missing API key with friendly stderr messages and non-zero exit.

**`__main__.py`** — `from .cli import main; raise SystemExit(main())`. Enables `python -m timetable_to_json`.

### Data flow

1. CLI receives a path. Existence and readability checked.
2. `extract.build_user_content(path)` produces the API content blocks based on extension.
3. Single Anthropic `messages.create` call:
   - `model` from flag or default.
   - `system=SYSTEM_PROMPT` (loaded from `prompts/system.md`).
   - `messages=[{"role": "user", "content": [<content blocks>]}]`.
   - `max_tokens=32000`.
4. Response text → `json.loads` (with defensive fence stripping).
5. CLI post-processing: inject `source_file`, compute `summary`. Per-class for multi-class output.
6. `validate.validate(...)` returns `(structural_errors, content_warnings)`.
7. If structural errors → dump raw text to `.raw.txt`, exit non-zero.
8. Otherwise: write output (file or stdout), log content warnings to stderr, exit 0.

## Configuration

- `ANTHROPIC_API_KEY` — required, from environment. Auto-loaded from `.env` if `python-dotenv` is installed.
- No config files. Model selection is a CLI flag.

## Dependencies

- `anthropic` — official SDK.
- `python-dotenv` — optional convenience for local `.env` (soft import).

No PDF/image parsing libraries: Claude handles those natively as content blocks. No `jsonschema` library: validation is a small set of structural and per-entry checks written directly.

## Packaging and Installation

- Build backend: `hatchling`.
- Python: `>=3.13` (originally `>=3.14`; relaxed to `>=3.13` because Python 3.14 stable was not available on the user's system; the code does not use any 3.14-specific features).
- Console script: `timetable-to-json = timetable_to_json.cli:main`.
- Install for use: `uv tool install .` (recommended) or `pipx install .` / `pip install .`.
- Dev: `uv run timetable-to-json …`.

## Error Handling

- **Missing API key** → friendly stderr message + non-zero exit. No traceback.
- **Anthropic API errors** (rate limits, network) — SDK has built-in retries (2 by default for transient classes). Unrecoverable errors propagate; `cli.main` catches at the top level and prints a clean error to stderr.
- **Non-JSON response** → after defensive fence stripping fails, dump the raw response text to `<input-stem>.raw.txt` and exit non-zero.
- **Structural validation failure** → log structured errors, dump raw response to `<input-stem>.raw.txt`, exit non-zero.
- **Content validation warnings** → printed to stderr, JSON still written, exit 0.

## Testing

- **Unit tests** with `pytest`:
  - `test_validate.py` — one fixture per invariant: structural (missing top-level keys, no timetable list) and content (slot order, empty bands, bad day, duration mismatch). Validation does not check `cell_raw` content; the field is purely for debugging.
  - `test_summary.py` — golden timetable arrays mapped to expected `total_curriculum_slots` and `per_subject_minutes`. Cases: plain entries, band-restricted entries (`SCI (G2,3)`), split-cell entries (same slot pair, two subjects), recess/break/admin exclusion, multi-class (each class summarized independently).
  - `test_metadata.py` — `source_file` injection for single-class and `classes`-wrapped outputs.
  - Fixtures live in `tests/fixtures/` as JSON files. No Anthropic mocking.
- **Smoke test**: `scripts/smoke.py` (not in CI) runs the CLI against `Courage_1.pdf` and pretty-prints the result. Manual verification of model behavior.

## Open Questions

None.

## Provenance

The system prompt in `prompts/system.md` is derived from the user's original extraction prompt, with the following adjustments:

**To reflect the model/CLI division of responsibility (Q1, Q4, Q6):**
- The `summary` block is removed from the schema description.
- `metadata.source_file` is annotated as "leave null — CLI fills this in".
- Rule 8 ("Summary totals must exclude recess, break, and admin slots") is removed.
- The pre-return validation list drops the `per_subject_minutes excludes…` item.

**To improve cell-disaggregation reliability (Q13, Q14, Q15):**
- The per-entry schema gains `cell_raw: string | null` (verbatim source text for the cell).
- Rule 2 is extended to distinguish *illegible* (use null + note) from *ambiguous* (best guess in field + note flagging the uncertainty).
- An "Examples" section is added with 2–3 worked text examples covering simple, crowded, split-subject, and sub-row cells.

The original prompt is preserved verbatim as a "Provenance" appendix at the bottom of `system.md`.
