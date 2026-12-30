# Flexible Academic Writing Workflow

This guide defines an adaptable, evidence-first human-AI co-creation workflow for journal manuscripts (Nature, Science, IEEE, ASME, Elsevier, and Chinese core engineering journals) as well as technical reports and theses.

## Core Principles

1.Start directly from existing drafts, datasets, figures, or reviewer comments. Templates and directory layouts are optional helpers, never blockers.
2.Keep raw experimental data immutable. Clearly separate measured observations, calibrated fits, model predictions, and synthetic demos.
3.When updating code, tables, figures, text, or citations, trace downstream dependencies and keep every quantitative claim synchronized.

## Optional Project Scaffolding

To isolate a new paper project with a clean four-folder layout (`00-plan`, `01-data-refs`, `02-workspace`, `03-output`), run:

```bash
node tools/init_paper_project.mjs "./my-paper" --venue nature --lang en --format latex
```

For milestone snapshots with anti-pollution `.gitignore` rules:

```bash
node tools/git-checkpoint.mjs --project "./my-paper" --message "feat: draft methods and results"
```

## Four Parallel Action Loops

1.Evidence Search & Reference Verification
（1）Index and search your own local PDF folders via `python -B tools/writing_pipeline.py search "query" --folder ./papers --semantic --compare`. Always verify quoted claims on the original PDF page instead of relying solely on OCR snippets.
（2）Normalize `.bib`/`.ris` exports with `ref-sync` and verify DOIs, titles, years, authors, and retraction status with `cite-verify`. Note that metadata verification confirms existence, not semantic alignment with your claim.

2.Modeling, Units & Numeric Reconciliation
（1）Store canonical quantitative outcomes in CSV/JSON with explicit `result_id`, `value`, `unit`, and `status` fields.
（2）Cross-check every manuscript number against source records with `python -B tools/writing_pipeline.py numbers draft.md --table results.csv --source calculation.json --strict`.

3.Writing, Figure Design & Style Auditing
（1）Build reproducible plotting scripts using `tools/mpl_academic_style.py` and `tools/paper_figure_replot.py` to export high-DPI RGB PNG, editable SVG, outlined Word SVG, Type 42 PDF, `figurespec.yaml`, and `validation.json`.
（2）Run `prose-lint` (advisory by default, `--strict-style` for strict gating) alongside contextual editing to strip empty transitions, defensive hedging, and formatting defects.

4.Peer Review, Compilation & Delivery Hygiene
（1）Run targeted or four-perspective simulated peer review (`guides/skills/academic-peer-review/SKILL.md`) and track fixes via a Rebuttal Matrix.
（2）Compile `.md`/`.typ`/`.tex`/`.docx` via `writing_pipeline.py compile` in isolated temp directories.
（3）Before final submission, run `scrub` (add `--blind` for double-blind review), `audit`, and `contact-sheet` to inspect rendered pages visually.
