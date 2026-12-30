<div align="center">

<img src="assets/banner.svg" alt="academic-writing-kit banner" width="100%" />

<br />
<br />

[![Version](https://img.shields.io/badge/Version-0.1.0-F59E0B.svg)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-38BDF8.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](#installation)
[![Core Deps](https://img.shields.io/badge/Core%20Deps-Zero%20(stdlib)-10B981.svg)](#2-second-quick-start)
[![Node.js](https://img.shields.io/badge/Node.js-18%2B%20(Optional)-339933.svg)](#installation)
[![CI](https://github.com/wcx1208/academic-writing-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/wcx1208/academic-writing-kit/actions/workflows/ci.yml)

**English** · [简体中文](README.zh-CN.md)

*A portable, AI-native scientific research and academic writing workbench: local bilingual & semantic PDF search, `result_id` quantitative anti-hallucination auditing, anti-AI prose linting, publication-grade Matplotlib styles, and metadata-clean Word/PDF export.*

</div>

---

AI assistants make drafting papers fast, yet they silently introduce three fatal failure modes: **numeric drift** between code outputs and manuscript prose, **formulaic AI prose** packed with defensive filler, and **messy submission artifacts** leaking tool metadata or broken citations. **`academic-writing-kit`** combines a single zero-core-dependency Python CLI (`tools/writing_pipeline.py`), Node.js project scaffolding, reusable SOPs/prompts/skills (`guides/`), and a runnable demo (`examples/`) so humans and AI coding agents produce verifiable, publication-ready manuscripts from raw data to final PDF.

> [!IMPORTANT]
> **100% Copyright-Clean (Bring Your Own PDFs):** This repository contains **zero** copyrighted third-party papers, **zero** local binaries (`.exe`, `.dll`, `.traineddata`), and **zero** personal paths. Point `search` to your own local PDF folders via `--folder` or a JSON config based on [templates/library_config.example.json](templates/library_config.example.json). All indexing runs locally and never modifies your PDFs.

## Why `academic-writing-kit` Exists

| Everyday Research & Writing Risk | Ad-Hoc Chat / Manual Checking | `academic-writing-kit` |
| :--- | :--- | :--- |
| Numbers in text disagree with CSV / calculation scripts | Spot-check by eye and miss silent unit or rounding drift | `numbers --strict` binds every claim via `result_id` (`<!-- R01 -->` / `% R01`) against CSV & JSON sources (with SI unit awareness like `0.5 s` == `500 ms`) |
| Searching dozens of local papers & scanned PDFs | Slow Ctrl+F per PDF; misses synonyms and scans | `search` builds a local SQLite + bilingual LSA semantic + optional Tesseract OCR index across custom folders (`--compare`, `--kind figure\|table\|equation`, `--regex`) |
| Robotic AI phrasing & defensive hedges | Reviewers flag unnatural prose and spacing defects | `prose-lint --strict-style` flags AI clichés, defensive filler, typography issues, and unverified figures |
| Inconsistent plots across subfigures | Re-tweaking font sizes, DPI, and palettes manually | `mpl_academic_style.py`, `replot-style`, and `fig-audit` enforce journal widths (`nature`, `science`, `cell`, `ieee`, `asme`, `elsevier`, `chinese_mech`) and colorblind-safe Okabe-Ito palettes |
| Dirty Word/PDF metadata on submission | `python-docx` / `LibreOffice` strings or author leaks in double-blind review | `compile`, `export-pdf`, `scrub`, `audit --blind`, and `contact-sheet` automate clean builds, metadata scrubbing (`ACADEMIC_AUTHOR`), and visual page QA |
| AI coding agents over-asking or hallucinating workflow steps | Long prompt repetition in every conversation | Self-contained [AGENTS.md](AGENTS.md) + modular [guides/](guides/00-flexible-writing-workflow.md) and [guides/skills/](guides/skills/academic-de-ai/SKILL.md) |

## End-to-End Pipeline

<div align="center">
  <img src="assets/pipeline.svg" alt="academic-writing-kit end-to-end research and writing pipeline" width="100%" />
</div>

## 2-Second Quick Start

Core commands (`--help`, `--version`, `numbers`, `prose-lint`, `doctor`, and offline `ref-sync` / `cite-verify`) run on **Python 3.10+ standard library with zero third-party packages required**. Clone and test against the bundled `examples/` dataset immediately:

```powershell
git clone https://github.com/wcx1208/academic-writing-kit.git
cd academic-writing-kit

# 1. Check local workbench health and installed optional tools
python -B tools/writing_pipeline.py doctor

# 2. Verify all quantitative claims in sample_draft.md against results.csv + calculation.json
python -B tools/writing_pipeline.py numbers examples/sample_draft.md --table examples/results.csv --source examples/calculation.json --strict

# 3. Run anti-AI prose, typography, and data-consistency linting
python -B tools/writing_pipeline.py prose-lint examples/sample_draft.md --data examples/results.csv --strict-style

# 4. Normalize a BibTeX/RIS bibliography offline
python -B tools/writing_pipeline.py ref-sync examples/sample_bib.bib --out ./normalized.bib
```

Expected smoke output on the bundled demo: `numbers --strict` validates `4` defined results across `4` source checks and `4` manuscript checks (`0` unbound), and `prose-lint --strict-style` reports `ok: true` with `Matched 4/4`.

## Installation

Install only the optional extras you need (Python `3.10+`; Node.js `18+` for project scaffolding, Git checkpoints, and optional Mermaid rendering):

```powershell
# Minimal core CLI (no pip packages required)
python -B tools/writing_pipeline.py --version

# Editable install with modular extras (pick any combination)
pip install -e ".[search]"   # PyMuPDF + scikit-learn + NumPy/SciPy for local PDF & semantic search
pip install -e ".[cite]"     # requests + bibtexparser for online Crossref/DOI verification
pip install -e ".[docs]"     # python-docx + lxml + pypdf + Pillow + latex2mathml for DOCX/PDF/OMML
pip install -e ".[plot]"     # Matplotlib + pandas + PyYAML + Pillow for journal replotting & fig-audit
pip install -e ".[all]"      # Everything (or: pip install -r requirements-optional.txt)
```

After `pip install -e .`, you can invoke the unified CLI either as `academic-kit <subcommand>` or `python -B tools/writing_pipeline.py <subcommand>`.

## Unified CLI Reference (`tools/writing_pipeline.py`)

Heavy optional dependencies are lazy-imported per subcommand so lightweight audits stay instant.

| Subcommand | Example Usage | Purpose |
| :--- | :--- | :--- |
| `doctor` | `python -B tools/writing_pipeline.py doctor [--json report.json] [--print-json]` | Inspect core scripts (`14/14`), Python/Node environment, and optional PDF/LaTeX/Word/OCR binaries |
| `numbers` | `... numbers draft.md --table results.csv --source calc.json --strict [--json]` | Cross-check `result_id`-tagged claims in Markdown/TeX/DOCX/PDF against tables and calculation JSON/CSV sources |
| `prose-lint` | `... prose-lint draft.md --data results.csv --strict-style [--json report.json]` | Audit anti-AI prose quality, defensive filler, formatting/spacing hygiene, and numeric alignment |
| `search` | `... search "battery" --folder ./my-pdfs --semantic --compare --limit 4 [--json]` | Local full-text, regex, bilingual LSA semantic, and optional OCR search across your own PDFs (`--kind figure\|table\|equation`, `--index-only`, `--rebuild`, `--interactive`) |
| `cite-verify` | `... cite-verify refs.bib [--offline] [--json report.json]` | Validate BibTeX structure offline (stdlib fallback) or verify public citation metadata online |
| `ref-sync` | `... ref-sync input.ris --out normalized.bib` | Normalize and deduplicate `.bib` / `.ris` bibliographies into clean BibTeX |
| `compile` | `... compile draft.md -o draft.docx --bibliography refs.bib [--blind]` | Compile Markdown or LaTeX to DOCX/PDF (`--tex-engine`, `--pdf-engine`, `--reference-doc`, `--csl`, `--title`, `--author`, `--blind`) |
| `export-pdf` | `... export-pdf draft.docx --out draft.pdf [--engine auto\|word\|libreoffice] [--blind]` | Export DOCX to PDF with configurable engine, timeout, and metadata/blind handling |
| `scrub` | `... scrub draft.docx draft.pdf [--title ...] [--author ...] [--blind]` | Strip generator tags (`python-docx`, `LibreOffice`, etc.) and personal metadata from DOCX/PDF/SVG deliverables |
| `audit` | `... audit draft.pdf [--blind] [--forbidden-term ...] [--json report.json]` | Inspect DOCX/PDF metadata hygiene, blind-review leakage, and forbidden terms |
| `contact-sheet` | `... contact-sheet draft.pdf --out-dir preview [--dpi 150] [--cols 3]` | Render a multi-page visual thumbnail contact sheet for fast layout and equation QA |
| `fig-audit` | `... fig-audit fig1.png --width-mm 89 --journal nature` | Check figure resolution, aspect ratio, clipping, and journal width conformance |
| `replot-extract` / `replot-style` / `replot` | `... replot-style ... [--palette-catalog ...]` | Extract figure parameters, apply journal Matplotlib presets (Okabe-Ito / Nature / Mech palettes), and replot reproducible figures |
| `diagram` | `... diagram arch.mmd arch.svg [--scale 2] [--theme neutral] [--transparent]` | Render Mermaid diagrams via optional `@mermaid-js/mermaid-cli` |
| `init` | `... init my-paper --venue custom --lang en --format docx` | Scaffold a clean paper workspace via `tools/init_paper_project.mjs` (or create safe checkpoints with `node tools/git-checkpoint.mjs`) |

Windows users can also launch interactive local PDF search with [scripts/search_papers.cmd](scripts/search_papers.cmd).

## Environment Variable Overrides

All paths resolve dynamically relative to the repository root (`Path(__file__).resolve().parent.parent`) with clean optional overrides:

| Environment Variable | Default / Role |
| :--- | :--- |
| `ACADEMIC_WRITING_ROOT` | Override workbench root directory |
| `ACADEMIC_LIBRARY_DIR` | Default local PDF library root for `search` |
| `ACADEMIC_CACHE_DIR` | Directory for local SQLite text and semantic search caches |
| `ACADEMIC_CONFIG` | Path to custom library JSON config (see [templates/library_config.example.json](templates/library_config.example.json)) |
| `TESSDATA_PREFIX` | Optional path to local [Tesseract `tessdata_fast`](https://github.com/tesseract-ocr/tessdata_fast) models for scanned PDF OCR |
| `ACADEMIC_AUTHOR` | Default author metadata written by `compile` / `scrub` / `export-pdf` (defaults to `""`, never hardcoded) |
| `ACADEMIC_PALETTE_CATALOG` | Optional custom palette YAML/JSON catalog for `replot-style` |
| `ACADEMIC_MML2OMML_XSL` | Optional path to Microsoft Word `MML2OMML.XSL` for native OMML equation conversion |
| `ACADEMIC_SOFFICE` | Optional explicit path to LibreOffice `soffice` binary |
| `ACADEMIC_USER_AGENT` | Optional polite User-Agent string for online `cite-verify` queries |

## Reusable SOPs, Skills & Templates

Beyond the CLI, the repository ships battle-tested, de-identified writing guides, agent skills, and reproducible templates:

| Category | Included Resources |
| :--- | :--- |
| Writing SOPs & Prompts (`guides/`) | [Flexible Writing Workflow](guides/00-flexible-writing-workflow.md), [Anti-AI & Anti-Defensive Style Guide](guides/01-de-ai-and-anti-defensive-style.md), [Peer-Review & Audit Prompts](guides/02-peer-review-and-audit-prompts.md), [Dual-Track Figure Replot SOP](guides/03-figure-replot-dual-track-sop.md), [Quickstart Prompts](guides/04-quickstart-prompts.md), [Journal Writing & Figure Playbook](guides/05-journal-writing-and-figure-playbook.md), [GB/T 7714 & 15835 Cheatsheet](guides/06-gb-t-7714-and-15835-cheatsheet.md), [Journal Submission Specs](guides/07-journal-submission-specs.md), [Reference Manager Bridge](guides/08-reference-manager-bridge.md) |
| Agent Skills (`guides/skills/`) | [academic-de-ai](guides/skills/academic-de-ai/SKILL.md), [academic-docx](guides/skills/academic-docx/SKILL.md), [academic-peer-review](guides/skills/academic-peer-review/SKILL.md), [academic-replot](guides/skills/academic-replot/SKILL.md) |
| Templates (`templates/`) | [figurespec_template.yaml](templates/figurespec_template.yaml), [library_config.example.json](templates/library_config.example.json), [project_agents_template.md](templates/project_agents_template.md), [reproduce_template.py](templates/reproduce_template.py) |
| Runnable Examples (`examples/`) | [sample_draft.md](examples/sample_draft.md), [results.csv](examples/results.csv), [calculation.json](examples/calculation.json), [sample_bib.bib](examples/sample_bib.bib) |

## AI-Agent Execution Protocol

Point your AI coding assistant to [AGENTS.md](AGENTS.md) so it operates directly on your local evidence, runs `writing_pipeline.py numbers` and `prose-lint` automatically, distinguishes OCR extracts from verified source pages, never fabricates experimental data, and scrubs metadata on final submission copies.

## Offline Verification & CI Template

Run the full automated test suite locally (requires only Python 3.10+ stdlib and Node.js 18+):

```powershell
python -B -m py_compile tools/__init__.py tools/writing_pipeline.py tools/writing_doctor.py tools/paper_index.py tools/paper_search.py tools/result_check.py tools/prose_linter.py tools/cite_verifier.py tools/meta_scrubber.py tools/docx_engine.py tools/pdf_exporter.py tools/mpl_academic_style.py tools/paper_figure_replot.py tests/test_academic_kit.py
python -B -m unittest discover -s tests -v
node --check tools/init_paper_project.mjs
node --check tools/git-checkpoint.mjs
```

A ready-to-enable GitHub Actions workflow template is provided at [docs/ci.yml.example](docs/ci.yml.example) (copy it to `.github/workflows/ci.yml` via the GitHub Web UI or after granting `workflow` scope).

## Research Integrity & License

**Never fabricate or massage data:** `numbers` verifies consistency across files, but identical digits never replace genuine experimental or analytical validity. Always report measured, derived, assumed, and demo numbers honestly.

**Public metadata only:** Online `cite-verify` sends only public bibliographic queries to literature APIs; never pass confidential manuscript drafts or private data into external lookup tools.

Original code, guides, templates, and example files in this repository are licensed under the [MIT License](LICENSE).
