---
name: academic-docx
description: Deterministic academic DOCX engineering, OMML math conversion, three-line tables, vector SVG embedding (Windows Word COM), blind/named dual builds, and XML/metadata auditing.
---

# Academic DOCX Engineering Skill

Build, patch (on copies only), scrub, and audit publication-grade `.docx` and `.pdf` deliverables via `tools/docx_engine.py`, `tools/meta_scrubber.py`, and `tools/pdf_exporter.py`.

## Core Practices

1.Preserve original files: patch user-provided `.docx` documents on a copy, and regenerate code-built documents from source.
2.Native OMML math: convert MathML/LaTeX via `MML2OMML.XSL` (set `ACADEMIC_MML2OMML_XSL` or use Windows Office default). Before delivery, scan `<w:t>` and `<m:t>` XML nodes to confirm zero special Unicode spaces (`U+3000`, `U+2000-U+200F`, `U+202F`, `U+205F`, `U+00A0`, `U+FEFF`) and balanced `<m:d>` delimiters.
3.Three-line tables: enable `tblHeader` for repeating headers, `cantSplit` to avoid split rows, `keep_with_next` for captions, and single-slash compound units.
4.Metadata scrubbing: rewrite `docProps/core.xml` and `docProps/app.xml` while keeping `AppVersion="16.0000"` (preventing Word corruption warnings). Use `--blind` to clear author/title identity fields, and configure named builds via `--author` or `ACADEMIC_AUTHOR`.
5.Vector PDF export & visual review: run `writing_pipeline.py export-pdf`, `audit`, and `contact-sheet` to inspect whitespace, line-start punctuation, fonts, and missing glyph boxes (`U+25A1`).
