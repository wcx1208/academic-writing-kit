# Quickstart Prompts for AI Coding & Writing Agents

Copy and adapt any prompt below directly into your AI assistant when working inside a paper repository alongside `academic-writing-kit`.

## 1.Technical Report / Thesis Draft (DOCX or LaTeX)

```text
Draft and format a technical report/thesis on [TOPIC] using the files in the current directory.
Requirements:
1.Keep all raw experimental data untouched and reconcile key quantitative claims using result_id markers and `python -B tools/writing_pipeline.py numbers`.
2.Check prose with `prose-lint` (remove AI clichés, defensive hedges, redundant parenthetical numbers, special Unicode spaces, and half-width tilde numeric ranges).
3.Verify all `.bib` entries via `cite-verify` (report UNVERIFIED items honestly when offline).
4.Compile via `writing_pipeline.py compile`, scrub metadata (use `--blind` if anonymized), audit output, and generate a contact sheet for visual review.
```

## 2.English Journal Manuscript & Simulated Peer Review

```text
Prepare a submission-ready manuscript for [TARGET JOURNAL] on [TOPIC] from the materials in this directory.
Align abstract structure, figure dimensions, panel labels, and captions with guides/07-journal-submission-specs.md and guides/05-journal-writing-and-figure-playbook.md.
Run guides/skills/academic-de-ai/SKILL.md for contextual editing, verify citations with cite-verify, and run a four-perspective simulated peer review with a Rebuttal Matrix.
```

## 3.Style-Matched Publication Figure Replotting

```text
Analyze the visual style of my reference figure and replot my dataset [data.csv/xlsx] for [JOURNAL].
Use `replot-extract` -> `replot-style` -> `replot`, inspect data columns/units/n/error definitions first (never fabricate error bars or p-values), export PNG/SVG/Word-SVG/PDF/reproduce.py/figurespec.yaml/validation.json, and run `fig-audit`.
```

## 4.Existing Draft Audit & Reference Check

```text
Audit the draft, data table, and `.bib` file in this directory:
1.Run `ref-sync` and `cite-verify` to check metadata and DOI validity.
2.Run `numbers` and `prose-lint` to catch mismatched figures, formatting defects, and empty transitions.
3.Return a concise change log plus the clean revised manuscript, explicitly noting which checks were executed vs skipped.
```
