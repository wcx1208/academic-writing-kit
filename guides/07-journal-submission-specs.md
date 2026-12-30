# Journal Submission Specifications Quick Reference

This table summarizes layout dimensions, figure resolution, typography, and standard LaTeX/CSL choices aligned with `tools/mpl_academic_style.py`.

| Venue / Publisher | LaTeX Class | Typical CSL / BST | Single Col (mm) | Double Col (mm) | Font & Size (pt) | Min DPI | Vector Format |
|---|---|---|---|---|---|---|---|
| Nature Portfolio | `sn-jnl.cls` | `nature.csl` / `sn-nature.bst` | 88-89 | 180-183 | Arial / Helvetica, 5-7 pt (`a,b` 8 pt bold) | Line 600; photo/mixed 300-450 | PDF (Type 42) / EPS / editable SVG |
| Science Family | AAAS `scifile` | `science.csl` | 55-58 | 175-183 | Helvetica / Arial, 6-8 pt (`A,B` 8 pt bold) | Line 600; photo/mixed 300 | PDF / EPS / TIFF |
| Cell Press | Publisher template | Cell style | 85 | 174 | Arial / Helvetica, 6.5-7.5 pt (`A,B` 9 pt bold) | 300-500 | PDF / EPS / TIFF |
| Elsevier (*IJMS*/*MMT*/*MSSP*) | `elsarticle.cls` / `cas-dc.cls` | `elsevier-with-titles.csl` | 90 | 190 | Arial / Times, 6.5-7.5 pt (`(a),(b)`) | Line 1000; combo 500; color 300 | EPS / PDF (embedded fonts) |
| ASME | `asmeconf.cls` / `asme2ej.cls` | `asme.csl` / `asmems4.bst` | 82.5-85 | 171-178 | Times / Arial, 7-9 pt (`(a),(b)`) | Line 600; gray/color 300 | PDF / EPS (no alpha) |
| IEEE (*T-MECH*/*T-RO*) | `IEEEtran.cls` | `ieee.csl` / `IEEEtran.bst` | 88.9 | 181.9 | Times / Helvetica, 7-9 pt (`(a),(b)`) | Line 600; gray/color 300 | PDF / EPS (IEEE PDF eXpress ready) |
| Chinese Mech Journals | Publisher template | `gbt7714-numeric.bst` | 78 | 160 | CJK sans/serif + Arial, 7.5-8 pt (`(a),(b)`) | 300-600 | PDF / EPS / SVG |

## Practical Tips

1.Draw figures at 1:1 physical column width in Matplotlib so exported font sizes match the printed journal exactly.
2.Strip alpha transparency for print/PDF eXpress compatibility (`mpl_academic_style.py` converts PNG outputs to opaque RGB white backgrounds automatically).
3.Use redundant encoding (color + linestyle or marker) so grayscale prints and colorblind readers can distinguish every curve.
4.Official `.cls`, `.bst`, and `.csl` files can be downloaded from CTAN, the CSL repository, or publisher author centers and optionally placed under `templates/latex/` or `templates/bst/` (automatically added to `TEXINPUTS`/`BSTINPUTS` by `writing_pipeline.py compile`).
