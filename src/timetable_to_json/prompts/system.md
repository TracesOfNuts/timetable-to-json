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
