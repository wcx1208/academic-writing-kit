# AI-Agent Research & Writing Protocol (`academic-writing-kit`)

This runbook defines how AI coding and research assistants operate with `academic-writing-kit` when searching literature, reconciling quantitative results, polishing manuscripts, generating figures, and compiling submission-ready documents.

## Execution Principles

1.Let the user's current objective and authorized scope determine work depth. When sufficient local materials exist, carry through end-to-end across literature lookup, derivation, verification, plotting, revision, compilation, and final quality checks rather than forcing unnecessary step-by-step confirmation menus.

2.Use existing project files and context directly. Do not ask the user to fill forms or restate files that are already present in the workspace. When minor non-critical details are missing, proceed on stated assumptions and ask focused questions only on ambiguities that materially alter the outcome.

3.Work in place inside existing paper directories. Never force project scaffolding (`init_paper_project.mjs`) or create unsolicited Git commits inside an existing repository unless the user asks to scaffold a new paper project or create a checkpoint.

4.Protect original data and uncommitted work. Identify upstream and downstream dependencies before making cross-file edits. When an earlier number or claim is found to be wrong, trace its source, correct it, and synchronize every dependent table, figure, and paragraph.

## Evidence, Verification & Academic Integrity

1.Distinguish clearly between measured experimental data, derived calculations, stated assumptions, and illustrative demo values. Never fabricate data or suggest altering experimental measurements to match theoretical expectations.

2.Reconcile quantitative claims systematically using `python -B tools/writing_pipeline.py numbers <manuscript> --table <results.csv> --source <calc.json> --strict` whenever result tables or calculation outputs exist. Remember that matching digits prove cross-file consistency, not underlying scientific validity.

3.Treat OCR snippets as discovery leads only. When running `python -B tools/writing_pipeline.py search`, distinguish native PDF text from OCR output and verify key equations, tables, and quotes directly against the original source page.

4.Run `python -B tools/writing_pipeline.py prose-lint <draft> --data <results.csv> --strict-style` before final delivery to catch AI clichés, defensive filler, spacing defects, and unbound numbers.

5.Run `python -B tools/writing_pipeline.py doctor` before assuming optional dependencies (`PyMuPDF`, `python-docx`, `matplotlib`, `pandoc`, LaTeX, LibreOffice, or Tesseract) are available in the current environment.

## Deliverable Hygiene & Privacy

1.Before sharing or submitting compiled `.docx` or `.pdf` files, scrub generator tags (`python-docx`, `LibreOffice`, etc.) and review metadata using `scrub` and `audit` (add `--blind` for double-blind submissions). Configure author identity explicitly via `--author` or `ACADEMIC_AUTHOR` rather than relying on hardcoded defaults.

2.When generating visual deliverables, inspect rendered pages using `contact-sheet` and check figure DPI/width conformance with `fig-audit`.

3.Never send unpublished confidential manuscripts or private datasets to external APIs; limit online `cite-verify` calls strictly to public bibliographic metadata, or pass `--offline` when working without network access.

4.When reporting completion, highlight concrete results, verification commands actually run, and any checks that were skipped due to missing optional tools.
