# timetable-to-json

Convert a school timetable file (PDF, image, or plain text) into structured JSON. Uses Claude vision to read the timetable; computes the summary block deterministically from the parsed timetable array.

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
