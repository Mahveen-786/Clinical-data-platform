# Design note

**Flow.** CSV → reject log → normalise (dates, units, drug names) → de-identify → DuckDB → API and page.
Raw identifiers stay in memory.

**Rules.** Exact repeats removed. Blank required fields, impossible or future dates, unknown patients and
unreadable lines rejected (`out/rejects.csv`). Invalid stop dates blanked. One unit per test. Globulin
`g/L` values (2.0–3.5) are on the g/dL scale, so only the label is changed. Text results are kept only
when 10+ patients share the exact text.

**Privacy.** Keyed fake IDs. Birth dates are dropped; every other date is shifted by one offset per patient.
The study's age is computed from real dates first. New age questions run from the raw files (`study.py`).

**Query protection.** Counts under 10 refused; cohorts differing by 1–9 from the total, the study or an
earlier answer refused; counts rounded to 10; fixed lab bands; saved history, budget 200. The study
question is pre-registered and exact.

**Own features.** Each run attacks its own guard and reports the result. "Would the answer change?"
alters one rule at a time, because two researchers can get different counts by applying different rules.

## Multi-query attacks
In default mode A, B and (A ∪ B plus one person) each pass; rounding blurs but cannot rule out inference.
**Strict mode** (`start.py --strict`) keeps every overlap region of all answered cohorts at 0 or 10+
patients, so no sum or difference of answers describes 1–9 people. It is not the default because it
refuses most queries: on the supplied data only 47 of 133 diagnoses and 44 of 101 drugs as a first
query. For real data: per-user budgets, approved query templates, audit and differential privacy.

## Limits and what was left out
- Drug names are rule based with a hand-written brand table; RxNorm ingredient data would be better.
- If strict CSV parsing fails, a lenient pass is used; rows with extra fields are rejected.
- Only HbA1c has a plausibility range. mL/min is assumed equal to mL/min/1.73 m² for one code.
- Name redaction can miss a single name placed in a coded field. The data is pseudonymous, not anonymous.
- No login or encryption at rest. Left out: AI agents and free-form questions.

## AI log
- **Used for:** planning, most of the code, tests, debugging, review and drafting this note (Claude).
- **Got wrong:** drug names kept doses; the first guard could be beaten; a patient name in a code field
  passed the privacy check; patient IDs were written to `study.json`; a self-test could not fail; a three-query attack passed (strict mode blocks it, at a large cost in refused queries);
  birth dates were saved; a very long field or an empty file crashed the run.
- **My problems applying it:** hand edits caused a missing column, a missing space and an outdated file.
- **Changed or rejected:** left out a proposed multi-agent system and PostgreSQL. A review suggested
  redacting names only in free text; rejected, as names in coded fields would then get through.
