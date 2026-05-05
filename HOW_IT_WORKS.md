# How It Works — timetable-to-json

> **ELI5 version:** Imagine you have a big paper school timetable full of tiny boxes — each box says what subject happens, which teacher, which room, and for which group of students. This tool reads that paper (as a PDF or image), hands it to a very smart AI, and asks the AI to copy everything out into a neat list that a computer can easily understand. Then the computer double-checks the AI's homework and adds a few things the AI wasn't asked to do (like totalling up the minutes per subject).

---

## Table of Contents

1. [Bird's-eye view](#1-birds-eye-view)
2. [The example: Courage\_1.pdf → Courage\_1.json](#2-the-example-courage_1pdf--courage_1json)
3. [The prompt](#3-the-prompt)
4. [Module walk-through](#4-module-walk-through)
5. [Data schema](#5-data-schema)
6. [How a single timetable cell becomes JSON](#6-how-a-single-timetable-cell-becomes-json)
7. [End-to-end sequence diagram](#7-end-to-end-sequence-diagram)
8. [Component diagram](#8-component-diagram)

---

## 1. Bird's-eye view

```
┌──────────────┐    base64 PDF / image / text     ┌─────────────────┐
│  Your file   │  ──────────────────────────────▶  │  Claude (AI)    │
│ (e.g. .pdf)  │                                   │  + thinking     │
└──────────────┘                                   └────────┬────────┘
                                                            │ raw JSON text
                                                            ▼
                                               ┌────────────────────────┐
                                               │  Parse + strip fences  │
                                               └────────────┬───────────┘
                                                            │
                                               ┌────────────▼───────────┐
                                               │  Inject source_file    │
                                               │  Compute summary       │
                                               │  Validate structure    │
                                               └────────────┬───────────┘
                                                            │
                                                     Courage_1.json
```

The heavy lifting — reading a dense, visually noisy PDF and understanding merged cells, overlapping text, and band annotations — is done entirely by the Claude AI model. The Python code around it is a thin shell that:

- feeds the file in,
- checks the AI's output is valid JSON with the right shape,
- fills in a couple of fields the AI was explicitly told to leave blank, and
- recomputes the summary numbers from scratch (because AI is unreliable at arithmetic across hundreds of entries).

---

## 2. The example: Courage\_1.pdf → Courage\_1.json

### What the PDF looks like

`Courage_1.pdf` is a 2-page school timetable for class **Courage 1** at Bendemeer Secondary School, Singapore, for Term 2 2026. Page 1 is the **Odd Week** timetable; page 2 is the **Even Week** timetable.

Each page is a large grid:

| Dimension | Detail |
|-----------|--------|
| Rows (time slots) | 15 slots, numbered 0–14, running 07:30–15:55 in 35-min blocks |
| Columns (days) | Monday through Friday |
| Cells | Each cell can contain **multiple simultaneous subjects** for different student bands (G1, G2, G3) and Mother Tongue language groups (CL, HCL, TL, HTL, ML, HML…) |

A single cell on Monday slots 10–14 reads (roughly):

```
D&T_LS
Dawn Lim / Han HK / Esther Chin
DT Workshop 1, DT Workshop 2
```

That is one merged cell spanning 5 slots (175 min), one subject, two rooms, three teachers, all bands.

Another cell on the same day slots 4–5, same column, contains **five simultaneous EL lessons** stacked vertically — one per ability group:

```
EL  Glenn Tan     A1-01  1EL_G3A
EL  Brandon Ong   A1-04  1EL_G3B
EL  Daniel Tan    A1-02  1EL_G2A
EL  Tan Ler Nie   A1-03  1EL_G2B
EL  Daryl Toy           1EL_G1A
```

The AI must detect this as five separate timetable entries sharing the same `day`, `slot_start`, and `slot_end`.

### What the JSON looks like

Because the PDF has two week-types, the top-level JSON wraps everything in a `classes` array:

```json
{
  "classes": [
    { /* Odd Week timetable object */ },
    { /* Even Week timetable object */ }
  ]
}
```

Each timetable object has three sections:

```json
{
  "metadata": { "school_name": "Bendemeer Secondary School, Singapore", "class_name": "Courage 1", "week_type": "Odd", ... },
  "slot_definitions": [ { "slot_number": 1, "start_time": "07:45", "end_time": "08:20", "duration_min": 35 }, ... ],
  "timetable": [ { "day": "Monday", "slot_start": 1, "slot_end": 2, "subject_canonical": "CCE/Assembly", ... }, ... ],
  "summary": { "total_curriculum_slots": 105, "per_subject_minutes": { "English Language": { "G1": 315, "G2": 350, "G3": 350 }, ... } }
}
```

The Odd Week timetable alone has **105 curriculum slots** and over 2,600 lines of JSON.

### Command used

```bash
timetable-to-json Courage_1.pdf
# writes Courage_1.json
```

---

## 3. The prompt

The system prompt lives in `src/timetable_to_json/prompts/system.md`. It is loaded once at import time and sent verbatim with every API call. Here it is in full:

---

> You are given one or more school timetables in PDF, image, or text format.
>
> Extract the timetable into structured JSON. Return only valid JSON, with no markdown, explanation, or commentary.
>
> Your goal is to capture every visible lesson, recess, break, administrative period, and enrichment slot accurately. Read the full timetable before producing output.
>
> Do not guess missing or unclear information. Use null where information is not visible. When information is *visible but ambiguous* (overlapping text, blurred boundaries, sub-row bleed), record your best guess in the appropriate field and explain the uncertainty in `notes`. When information is *illegible or missing entirely*, set the field to null and explain in `notes` or `extraction_notes`.
>
> If multiple class timetables are present, return:
>
> ```json
> { "classes": [ { ...one timetable object per class... } ] }
> ```
>
> Otherwise return a single timetable object using the schema defined below.
>
> Always leave `metadata.source_file` as `null`. The host application fills it in.

### Extraction rules (verbatim)

1. Preserve the exact printed subject text in `subject_raw`. Preserve the entire raw cell text — every character visible in that cell, in reading order — in `cell_raw`.
2. Use null for illegible, blank, or missing information. Do not invent data. For ambiguous-but-visible information (overlapping text, partial obscuration), record your best guess and explain the uncertainty in `notes`.
3. Detect merged cells. If a lesson spans multiple slots, create one entry with `slot_start` and `slot_end` covering the full span.
4. If a cell contains two simultaneous subjects (e.g., `GEO / G1 HUM`), or visible sub-rows showing different subjects for different bands in the same time slot, create separate timetable entries for each subject. Each entry has the same `day`, `slot_start`, `slot_end`, and `duration_min`, but its own `bands`, `subject_raw`, `subject_canonical`, `room`, `teachers`, and `cell_raw`.
5. For bands: parse explicit annotations such as `SCI (G2,3)` as `["G2", "G3"]`; if no band is shown, default to `["G1", "G2", "G3"]`.
6. Recess, lunch, break, and interval periods must have `is_recess` or `is_break` set correctly and must be excluded from curriculum totals.
7. Administrative periods such as FTT, Assembly, Flag Raising, and Pastoral should use `subject_canonical: "CCE/Assembly"` and `subject_type: "admin"`.
8. If both Even and Odd week timetables are provided for the same class, include both as separate class objects in the `classes` array, distinguished by `metadata.week_type`.

### Canonical subject mapping (verbatim)

| Raw forms | Canonical | Type |
|-----------|-----------|------|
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

### Examples in the prompt

The prompt includes four worked examples to steer the model's output format:

**Example 1 — simple cell** (`EL`):
```json
{ "subject_raw": "EL", "subject_canonical": "English Language", "subject_type": "curriculum", "bands": ["G1","G2","G3"], "room": null, "teachers": [], "cell_raw": "EL", "is_recess": false, "is_break": false, "notes": null }
```

**Example 2 — crowded cell** (`MATH (G2,3) Mrs Lim Rm 3-14`):
```json
{ "subject_raw": "MATH (G2,3)", "subject_canonical": "Mathematics", "bands": ["G2","G3"], "room": "Rm 3-14", "teachers": ["Mrs Lim"], ... }
```

**Example 3 — split cell, two simultaneous subjects** (`GEO / G1 HUM`): two separate entries with the same `slot_start`/`slot_end` but different `bands`.

**Example 4 — sub-row cell, band-specific lessons**: top sub-row `G1: ART (Mrs Wong) Rm 4-12`, bottom `G2,3: SCI (Mr Tan) Lab 2` → two entries.

### Self-validation checklist (at end of prompt)

Before returning JSON, the model is instructed to verify:

- Every visible timetable slot is represented.
- No lesson has `slot_end` less than `slot_start`.
- `duration_min` matches the slot span where slot times are known.
- `bands` is never empty.
- Split-slot subjects are represented as separate entries.
- Each entry's `cell_raw` matches what is visibly printed in that cell.
- The output is valid JSON.

---

## 4. Module walk-through

### `cli.py` — the entry point

Parses arguments, validates the input file exists, checks `ANTHROPIC_API_KEY` is set, calls `extract()`, then pipes the result through post-processing, validation, and output.

```
timetable-to-json Courage_1.pdf
        │
        ▼
   cli.main()
   ├─ check file exists
   ├─ check ANTHROPIC_API_KEY
   ├─ extract(path, model, max_tokens, client)   ← calls the AI
   ├─ inject_source_file(parsed, "Courage_1.pdf")
   ├─ compute_summary(...)  for each class
   ├─ validate(parsed)
   └─ write Courage_1.json  (or print to stdout)
```

### `extract.py` — the AI call

1. **Encode the input.** PDFs and images are base64-encoded and sent as structured content blocks (Anthropic's native document/image types). Plain text is sent as-is.
2. **Stream the response.** Because timetables can produce very long JSON (tens of thousands of tokens), the call uses `client.messages.stream()` rather than a one-shot request. This prevents timeouts.
3. **Enable extended thinking.** A 16,000-token "thinking budget" is passed. This allows the model to reason internally (working through merged cells, overlapping text, etc.) before writing the final JSON. The thinking tokens are never exposed in the output.
4. **Strip markdown fences.** The prompt says "return only valid JSON," but if the model wraps its output in ` ```json ... ``` `, the code peels that off before parsing.
5. **Detect truncation.** If `stop_reason == "max_tokens"`, the response is incomplete — an `ExtractionError` is raised and the raw response is written to a `.raw.txt` file for inspection.

### `postprocess.py` — inject source file

The prompt instructs the model to leave `metadata.source_file` as `null`. After extraction, this module sets it to the actual filename (`"Courage_1.pdf"`). This ensures the field is always accurate regardless of where the file was when the AI saw it.

### `summary.py` — recompute arithmetic

The original prompt asked the model to compute a `summary` block (total curriculum slots, minutes per subject per band). That was removed from the prompt because AI models are unreliable at summing hundreds of multi-band entries with varying durations.

This module recomputes the summary deterministically:
- Skips entries with `subject_type` in `{"recess", "break", "admin"}`.
- Resolves duration from `duration_min` or, failing that, from `slot_definitions`.
- Accumulates minutes per `(subject_canonical, band)` pair.

### `validate.py` — two-tier checking

Runs two kinds of checks:

| Tier | Name | Effect on exit |
|------|------|---------------|
| 1 | **Structural errors** | Missing `metadata`, `slot_definitions`, or `timetable` keys; `timetable` not a list. Aborts with exit code 1. |
| 2 | **Content warnings** | `slot_end < slot_start`; empty `bands`; invalid `day` name; `duration_min` inconsistent with slot span. Logged as warnings; output is still written. |

---

## 5. Data schema

```mermaid
classDiagram
    class Root {
        +classes: Class[]
    }

    class Class {
        +metadata: Metadata
        +slot_definitions: SlotDef[]
        +timetable: TimetableEntry[]
        +summary: Summary
    }

    class Metadata {
        +school_name: string|null
        +school_code: string|null
        +academic_year: int|null
        +level: string|null
        +class_name: string|null
        +week_type: "Odd|Even|Standard|A|B|null"
        +source_file: string   ← injected by host
        +days_present: string[]
        +extraction_notes: string|null
    }

    class SlotDef {
        +slot_number: int
        +start_time: "HH:MM"|null
        +end_time: "HH:MM"|null
        +duration_min: int|null
    }

    class TimetableEntry {
        +day: "Monday..Friday"
        +slot_start: int
        +slot_end: int
        +duration_min: int|null
        +cell_raw: string|null
        +subject_raw: string|null
        +subject_canonical: string|null
        +subject_type: SubjectType
        +bands: string[]
        +room: string|null
        +teachers: string[]
        +is_recess: bool
        +is_break: bool
        +notes: string|null
    }

    class SubjectType {
        <<enumeration>>
        curriculum
        pe
        aesthetics
        cce
        admin
        enrichment
        recess
        break
    }

    class Summary {
        +total_curriculum_slots: int
        +per_subject_minutes: dict
        +per_subject_minutes_notes: string|null
    }

    Root "1" *-- "1..*" Class
    Class *-- Metadata
    Class *-- "0..*" SlotDef
    Class *-- "1..*" TimetableEntry
    Class *-- Summary
    TimetableEntry --> SubjectType
```

---

## 6. How a single timetable cell becomes JSON

This is what happens to the Monday slot 10–14 D&T block from Courage_1.pdf (Odd Week):

### In the PDF (page 1, right side of Monday row)

```
┌──────────────────────────────────────────────────┐
│  D&T_LS                                          │
│  Dawn Lim / Han HK / Esther Chin                 │
│  DT Workshop 1, DT Workshop 2                    │
│                                                  │
│  (spans columns 10, 11, 12, 13, 14)              │
└──────────────────────────────────────────────────┘
```

### Step 1 — AI reads the PDF

Claude's extended thinking reasons: *"This cell spans 5 columns (slots 10–14), so slot_start=10, slot_end=14. Duration = 5 × 35 min = 175 min. Subject is D&T_LS. Three teachers listed. Two rooms listed. No band annotation → default to all bands."*

### Step 2 — AI emits JSON for that cell

```json
{
  "day": "Monday",
  "slot_start": 10,
  "slot_end": 14,
  "duration_min": 175,
  "cell_raw": "D&T_LS Dawn Lim / Han HK / Esther Chin DT Workshop 1,DT Workshop 2",
  "subject_raw": "D&T_LS",
  "subject_canonical": "Design and Technology",
  "subject_type": "aesthetics",
  "bands": ["G1", "G2", "G3"],
  "room": "DT Workshop 1,DT Workshop 2",
  "teachers": ["Dawn Lim", "Han HK", "Esther Chin"],
  "is_recess": false,
  "is_break": false,
  "notes": null
}
```

### Step 3 — Python validates

`validate.py` checks:
- `slot_end (14) >= slot_start (10)` ✓
- `bands` non-empty ✓
- `day` is "Monday" ✓
- `duration_min (175) == 5 × 35 min = 175` ✓

### Step 4 — Summary picks it up

`summary.py` sees `subject_type: "aesthetics"` (not recess/break/admin), so it adds 175 min to `"Design and Technology"` for G1, G2, and G3.

---

## 7. End-to-end sequence diagram

```mermaid
sequenceDiagram
    actor User
    participant CLI as cli.py
    participant Extract as extract.py
    participant API as Anthropic API<br/>(Claude)
    participant Post as postprocess.py
    participant Sum as summary.py
    participant Val as validate.py

    User->>CLI: timetable-to-json Courage_1.pdf

    CLI->>CLI: check file exists, check API key
    CLI->>Extract: extract(path, model, max_tokens, client)

    Extract->>Extract: base64-encode Courage_1.pdf
    Extract->>API: messages.stream(<br/>  system=system_prompt,<br/>  content=[{type:"document", data:...}],<br/>  thinking={budget:16000}<br/>)

    Note over API: Extended thinking:<br/>Claude reasons through<br/>merged cells, sub-rows,<br/>band annotations...

    API-->>Extract: streaming JSON text

    Extract->>Extract: strip markdown fences
    Extract->>Extract: json.loads()
    Extract-->>CLI: parsed dict

    CLI->>Post: inject_source_file(parsed, "Courage_1.pdf")
    Post-->>CLI: (mutates in place)

    CLI->>Sum: compute_summary(timetable, slot_defs)
    Sum-->>CLI: summary dict → attached to each class

    CLI->>Val: validate(parsed)
    Val-->>CLI: (structural_errors=[], content_warnings=[...])

    CLI->>CLI: json.dumps → write Courage_1.json
    CLI-->>User: Courage_1.json  (exit 0)
```

---

## 8. Component diagram

```mermaid
graph TD
    subgraph Input
        PDF[Courage_1.pdf]
        IMG[image .png/.jpg/.webp]
        TXT[plain text .txt]
    end

    subgraph timetable_to_json package
        CLI[cli.py<br/>─ arg parsing<br/>─ orchestration<br/>─ file I/O]
        EXT[extract.py<br/>─ file encoding<br/>─ API call + streaming<br/>─ JSON parsing]
        POST[postprocess.py<br/>─ inject source_file]
        SUM[summary.py<br/>─ per-subject-minutes<br/>─ curriculum slot count]
        VAL[validate.py<br/>─ structural checks<br/>─ content warnings]
        PROMPT[prompts/system.md<br/>─ schema definition<br/>─ extraction rules<br/>─ subject mapping<br/>─ examples]
    end

    subgraph External
        CLAUDE[Claude API<br/>claude-sonnet-4-6<br/>+ extended thinking]
        ENV[ANTHROPIC_API_KEY<br/>env / .env]
    end

    subgraph Output
        JSON[Courage_1.json]
        RAW[Courage_1.raw.txt<br/>on error only]
    end

    PDF & IMG & TXT --> CLI
    CLI --> EXT
    PROMPT --> EXT
    ENV --> EXT
    EXT <-->|base64 doc + stream| CLAUDE
    EXT --> CLI
    CLI --> POST --> CLI
    CLI --> SUM --> CLI
    CLI --> VAL --> CLI
    CLI --> JSON
    CLI -->|on failure| RAW
```

---

## Quick-reference: what the AI does vs. what Python does

| Task | Who does it | Why |
|------|-------------|-----|
| Read the PDF visually | Claude (AI) | Python can't parse arbitrary layout PDFs reliably |
| Detect merged cells | Claude (AI) | Requires visual understanding of the grid |
| Identify subjects / rooms / teachers | Claude (AI) | Requires reading and interpreting text |
| Canonicalise subject names | Claude (AI) | Uses the mapping table in the prompt |
| Compute minutes per subject | **Python** (`summary.py`) | AI is unreliable at arithmetic across hundreds of entries |
| Inject `source_file` | **Python** (`postprocess.py`) | Keeps AI output reproducible regardless of file location |
| Validate JSON shape | **Python** (`validate.py`) | Deterministic, fast, and catches AI hallucinations |
| Strip markdown fences | **Python** (`extract.py`) | Defensive — prompt says JSON-only but models sometimes add fences |
