# timetable-to-json

Convert a Singapore MOE secondary school class timetable (PDF, image, or plain text) into structured JSON. Built to handle the dense, visually complex format produced by Singapore schools — merged cells, band-differentiated subjects (G1/G2/G3), Mother Tongue subgroups, split-slot entries, and staggered recess — which makes rule-based parsing impractical.

**How it works:** Claude reads the timetable visually and disaggregates each cell into structured fields. The CLI handles the deterministic parts: injecting `source_file`, computing the `summary` block (so arithmetic isn't left to the model), validating the output, and writing the file.

> **Note:** Tested against Bendemeer Secondary timetables (Term 2, 2026). Other schools' formats may need prompt tuning.

Sample timetables can be found by searching:
```
timetable site:moe.edu.sg
```

## Install

Requires Python ≥ 3.13.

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

Writes `path/to/timetable.json` next to the input. A live spinner shows progress and elapsed time; once done, token usage and estimated cost are printed to stderr:

```
✓ 14.2s  ·  3,421 in / 892 out tokens  ·  ~$0.0237
```

Output is pretty-printed UTF-8 with non-ASCII characters preserved (useful for Mother Tongue subject names).

Options:

- `--model MODEL` — override the default model id (default: `claude-sonnet-4-6`).
- `--stdout` — print JSON to stdout instead of writing a file.
- `-v`, `--verbose` — log model id, request id, token counts, and duration to stderr.

## Inputs

- PDF (`.pdf`) — sent as a native document block; Claude reads it directly.
- Images (`.png`, `.jpg`, `.jpeg`, `.webp`) — sent as an image block.
- Plain text (any other extension) — read as UTF-8 and sent as text.

## Output schema

Each run produces either a single `class_object` (one class timetable) or a `{"classes": [...]}` wrapper (multiple classes or Even/Odd week pairs).

Key fields per `class_object`:

| Field | Set by | Notes |
|---|---|---|
| `metadata.source_file` | CLI | Always the input filename |
| `metadata.week_type` | Model | `Even`, `Odd`, `Standard`, `A`, `B`, or `null` |
| `metadata.days_present` | Model | Days actually found in the timetable |
| `slot_definitions[]` | Model | Slot number, start/end time, duration |
| `timetable[].cell_raw` | Model | Verbatim source text — useful for auditing extraction |
| `timetable[].bands` | Model | Which SBB bands this entry applies to (`G1`, `G2`, `G3`) |
| `timetable[].subject_type` | Model | `curriculum`, `pe`, `aesthetics`, `cce`, `admin`, `recess`, `break`, etc. |
| `summary` | CLI | `total_curriculum_slots` + `per_subject_minutes` per band; computed deterministically |

Full schema: `docs/superpowers/specs/2026-05-05-timetable-to-json-design.md`

## Exit codes

- `0` — success (content warnings, if any, printed to stderr).
- non-zero — hard error: missing API key, API error, model returned non-JSON, or structural validation failed. The raw model response is dumped to `<input-stem>.raw.txt` for inspection.

## Tests

```bash
uv run pytest -v
```

Unit tests cover validation rules, summary computation, and metadata injection. No Anthropic mocking — tests run against fixture JSON files only.
