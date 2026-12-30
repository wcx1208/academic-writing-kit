# Paper Project Rules

Target: `{{VENUE}}` | Language: `{{LANG}}` | Format: `{{FORMAT}}`

## Core Principles

1.Work directly from existing files, datasets, and drafts. Keep raw experimental data immutable and clearly distinguish measured values, calibrated fits, model predictions, and synthetic demos.
2.Cross-check all quantitative claims across text, tables, figures, and source records using `result_id` markers (e.g. `<!-- R01 -->` in Markdown or `% R01` in LaTeX).
3.Verify all references against public scholarly metadata (`cite-verify`) and original PDF pages before citing. Never fabricate DOIs or citations.
4.Eliminate hollow transitions, defensive hedging, and redundant parenthetical restatements. Preserve strict technical terms with explicit quantitative boundaries.
5.Formatting hygiene: zero full-width or special Unicode spaces (`U+3000`, `U+2000-U+200F`, `U+202F`, `U+205F`, `U+00A0`, `U+FEFF`), zero half-width tilde `~` numeric ranges (use `-`, `to`, or `～`), full double percent signs in ranges (`20%-40%`), leading zeros on decimals (`0.08`), and at most one slash in compound units (`kg·m²·s⁻¹` or `W/(m·K)`).
6.Scrub document metadata before final delivery (`scrub` / `audit`). Use `--blind` to clear author identity for double-blind review.

## Optional Toolkit Entry

Point `ACADEMIC_WRITING_ROOT` to your local clone of `academic-writing-kit` and invoke `python -B tools/writing_pipeline.py --help`.
