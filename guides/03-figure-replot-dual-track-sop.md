# Publication Figure Style Extraction & Dual-Track Replotting SOP

`tools/paper_figure_replot.py` and `tools/mpl_academic_style.py` let you extract visual styling (palette, aspect ratio, axes grammar, accessibility checks) from any reference figure and replot **your own** CSV/XLSX data to journal specifications—without reverse-engineering or copying reference data values.

## Standard Deliverable Contract (7 Assets)

Each `replot` run writes:
1.`figure_python.png` (450-600 dpi RGB, white background, alpha stripped, metadata scrubbed)
2.`figure_python.svg` (editable text, `svg.fonttype="none"`)
3.`figure_word.svg` (outlined text, `svg.fonttype="path"`, safe for cross-machine Word embedding)
4.`figure_python.pdf` (Type 42 fonts, metadata scrubbed, configurable `ACADEMIC_AUTHOR`)
5.`reproduce.py` (portable reproduction script with zero hardcoded machine paths)
6.`figurespec.yaml` (declarative spec compatible with dual-track OriginPro hooks)
7.`validation.json` (provenance tag, SHA-256 reference binding, audit pass/fail metrics)

## Four-Step CLI Workflow

1.Extract high-DPI figure pages from your own reference PDF:
```bash
python -B tools/writing_pipeline.py replot-extract reference.pdf --out-dir ./01_ref --dpi 300 --max-pages 4
```

2.Cluster foreground colors & audit WCAG contrast / CVD risk:
```bash
python -B tools/writing_pipeline.py replot-style ./01_ref/reference_p01_300dpi.png --out ./style_spec.json --n-colors 5
```
Optionally supply `--palette-catalog path/to/palette-catalog.json` (or `ACADEMIC_PALETTE_CATALOG`) to match against an external catalog; otherwise built-in colorblind-safe palettes (`okabe_ito`, `nature_editorial`, `mech_semantic`) are used automatically.

3.Replot your own CSV/XLSX dataset:
```bash
python -B tools/writing_pipeline.py replot --style ./style_spec.json --data ./my_data.csv --out-dir ./02_out --journal nature --provenance measured --backend python
```
Supported journal presets: `nature`, `science`, `cell`, `ieee`, `asme`, `elsevier`, `chinese_mech`.

4.Audit & visually inspect:
```bash
python -B tools/writing_pipeline.py fig-audit ./02_out/figure_python.png --journal nature --width-mm 183
python -B tools/meta_scrubber.py --scan ./02_out/figure_python.png ./02_out/figure_python.pdf ./02_out/figure_python.svg
```
Always visually inspect the rendered PNG for label clipping, legend overlap, and curve ordering.

## Anti-Fabrication Rule

Reference figures supply **visual grammar only** (colors, aspect ratio, ticks, spine visibility). Never digitize, infer, or embed third-party figure values, labels, or bitmaps. Label synthetic test datasets explicitly with `--provenance synthetic_demo`.
