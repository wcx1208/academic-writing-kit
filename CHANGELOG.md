# Changelog

All notable changes to `academic-writing-kit` are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-30

### Added

**Unified Academic Writing CLI (`tools/writing_pipeline.py` & `tools/writing_doctor.py`):** Initial portable release with zero mandatory Python dependencies (`--help`, `--version`, `numbers`, `prose-lint`, `doctor`, and offline `ref-sync` / `cite-verify` run on pure Python 3.10+ stdlib) and lazy-loaded optional extras (`search`, `cite`, `docs`, `plot`, `windows`, `all`).

**Local Literature Search & Indexing (`tools/paper_index.py`, `tools/paper_search.py`, `scripts/search_papers.cmd`):** Added bring-your-own-PDF local indexing with full-text, regex, bilingual LSA `--semantic`, `--compare`, `--kind figure|table|equation`, and optional Tesseract OCR support without modifying source PDFs.

**Quantitative Auditing, Prose Linting & Citations (`tools/result_check.py`, `tools/prose_linter.py`, `tools/cite_verifier.py`):** Added `result_id`-based cross-file reconciliation (with SI unit equivalence), anti-AI prose & formatting checks, stdlib BibTeX/RIS normalization, and offline/online citation verification.

**Publication Plotting, Compilation & Metadata Hygiene (`tools/mpl_academic_style.py`, `tools/paper_figure_replot.py`, `tools/docx_engine.py`, `tools/pdf_exporter.py`, `tools/meta_scrubber.py`):** Added journal width/palette presets (Okabe-Ito, Nature, Mech), figure auditing, Word/LaTeX/PDF compilation, configurable `ACADEMIC_AUTHOR` metadata scrubbing (`--blind` support), and visual PDF contact-sheet rendering.

**Node.js Scaffolding, Guides, Examples & Tests:** Added `tools/init_paper_project.mjs`, `tools/git-checkpoint.mjs`, 9 writing SOPs/cheatsheets (`guides/`), 4 modular Agent Skills (`guides/skills/`), 4 reusable templates (`templates/`), a 2-second runnable demo dataset (`examples/`), `docs/ci.yml.example`, 11 offline unit tests (`tests/test_academic_kit.py`), bilingual READMEs, `AGENTS.md`, `CONTRIBUTING.md`, and dark/light vector diagrams (`assets/banner.svg`, `assets/pipeline.svg`).
