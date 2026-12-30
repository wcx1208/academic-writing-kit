---
name: academic-replot
description: Dual-track publication figure style extraction and data replotting skill powered by tools/paper_figure_replot.py and tools/mpl_academic_style.py.
---

# Academic Replot Skill

Extract visual grammar (colors, aspect ratio, ticks, spine visibility, contrast/CVD checks) from any reference figure and replot your own CSV/XLSX data into publication-grade deliverables.

## Anti-Fabrication Redlines

1.Reference figures supply **visual style only**. Never digitize, reverse-engineer, copy, or embed reference data values, labels, error bars, p-values, or bitmaps.
2.Inspect user columns, units, `n`, and error definitions before plotting. Label synthetic test inputs explicitly with `--provenance synthetic_demo`.
3.Scrub metadata automatically on PNG, SVG, and PDF exports (author configured via `ACADEMIC_AUTHOR`, empty by default).

## Standard CLI Workflow

1.Extract reference pages:
```bash
python -B tools/writing_pipeline.py replot-extract reference.pdf --out-dir ./ref_pages --dpi 300
```
2.Analyze style & audit accessibility:
```bash
python -B tools/writing_pipeline.py replot-style ./ref_pages/reference_p01_300dpi.png --out ./style_spec.json --n-colors 5
```
3.Replot user data:
```bash
python -B tools/writing_pipeline.py replot --style ./style_spec.json --data ./data.csv --out-dir ./out --journal nature --backend python
```
4.Visually inspect `figure_python.png` and verify `validation.json` reports `"all_passed": true`.
