# Contributing to `academic-writing-kit`

Contributions that improve portability, verification accuracy, journal presets, citation handling, and documentation are welcome.

## Strict Copyright, Binary & Privacy Rules

1.Never commit copyrighted third-party PDFs, full-text article dumps, or proprietary publisher templates. All literature search features must remain bring-your-own-PDFs.

2.Never commit local executables, shared libraries, OCR weight packs, virtual environments, caches, or build artifacts (`.exe`, `.dll`, `.traineddata`, `.venv`, `node_modules`, `.sqlite3`, `.npz`, `.log`, `_research/`, `_cache/`).

3.Never hardcode personal usernames, absolute local user paths, private competition directories, or personal author names. Always resolve paths relative to `Path(__file__).resolve().parent.parent` or clean environment variables (`ACADEMIC_WRITING_ROOT`, `ACADEMIC_AUTHOR`, etc.).

4.Preserve LF (`\n`) line endings on all source, guide, template, YAML, JSON, and SVG files (`.gitattributes` enforces LF everywhere except `.cmd` files). Keep zero forbidden Unicode spaces (`U+3000`, `U+00A0`, `U+2000` to `U+200F`, `U+FEFF`) in Markdown guides and scripts.

## Core Design Expectations

1.Keep core CLI commands (`--help`, `--version`, `numbers`, `prose-lint`, `doctor`, and offline `ref-sync` / `cite-verify`) functional on pure Python 3.10+ stdlib by lazy-importing optional packages (`PyMuPDF`, `scikit-learn`, `python-docx`, `matplotlib`, `pypdf`, etc.).

2.Add or update unit tests in `tests/test_academic_kit.py` for every new subcommand, linter rule, unit conversion, or metadata scrub rule. Tests must run offline in temporary directories without modifying user libraries.

3.If you add a new journal preset or palette, document its width/font basis in `guides/07-journal-submission-specs.md` and verify `fig-audit` / `replot-style` against it.

## Local Verification Matrix

Run all checks before opening a pull request (Windows PowerShell 5.1):

```powershell
python -B -m py_compile tools/__init__.py tools/writing_pipeline.py tools/writing_doctor.py tools/paper_index.py tools/paper_search.py tools/result_check.py tools/prose_linter.py tools/cite_verifier.py tools/meta_scrubber.py tools/docx_engine.py tools/pdf_exporter.py tools/mpl_academic_style.py tools/paper_figure_replot.py tests/test_academic_kit.py
python -B -m unittest discover -s tests -v
node --check tools/init_paper_project.mjs
node --check tools/git-checkpoint.mjs
python -B tools/writing_pipeline.py numbers examples/sample_draft.md --table examples/results.csv --source examples/calculation.json --strict
python -B tools/writing_pipeline.py prose-lint examples/sample_draft.md --data examples/results.csv --strict-style
python -B tools/writing_pipeline.py doctor
```

## Enabling GitHub Actions CI in a Fork

Because default GitHub CLI tokens do not include the `workflow` scope, the CI definition is shipped as a template at [docs/ci.yml.example](docs/ci.yml.example). Copy it to `.github/workflows/ci.yml` through the GitHub Web UI or after running `gh auth refresh -h github.com -s workflow`.

## Filing Issues

Use [Bug Report](.github/ISSUE_TEMPLATE/bug_report.yml) or [Feature Request](.github/ISSUE_TEMPLATE/feature_request.yml), and redact any personal paths or unpublished manuscript excerpts before posting.
