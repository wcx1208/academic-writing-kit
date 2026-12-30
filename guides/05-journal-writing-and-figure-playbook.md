# Journal Writing & Figure Structure Playbook

This playbook distills structural, statistical, and visual conventions observed across top-tier multidisciplinary journals (*Nature*, *Science*, *Science Robotics*, *Nature Machine Intelligence*, *Nature Communications*, *Communications Engineering*), international mechanical/control journals (*IJMS*, *MMT*, *MSSP*, *IEEE/ASME TMech*, *CJME*), and leading Chinese engineering journals.

Note: This open-source kit provides **structural guides and formatting tools only**—no copyrighted third-party paper PDFs are bundled.

## 1.Abstract Templates by Venue

1.Nature Portfolio (single paragraph, no subheadings):
Target 160-210 words (*Nature*) or 130-155 words (*Nat. Commun.*). Sequence: field need -> bottleneck (`Yet`/`However`) -> `Here we introduce/report...` -> physical mechanism & absolute+relative gains -> 2-3 validations -> restrained outlook (`may`/`could`).

2.Science Family:
Keep the main abstract within 120-145 words and add a <=15-word `One-Sentence Summary` stating what was designed and what performance was achieved.

3.IEEE / ASME / Elsevier Engineering Journals:
Target 150-240 words. Name the system/method explicitly, report quantitative error reductions against tuned baselines (e.g., PID/MPC), and cite hardware validation tasks.

4.Chinese Engineering Flagship Journals:
Target 280-450 Chinese characters covering: engineering pain point -> design/method -> analytical/constitutive/dynamics model -> key simulation and experimental error metrics -> conclusion. Mirror faithfully in the English abstract using objective third-person/passive voice.

## 2.Figure Dimensions & Panel Tagging

1.Physical 1:1 sizing: configure `figsize` directly to the journal column width (85-90 mm single column, 170-183 mm double column) so tick and label fonts render at 5.5-8.0 pt without rescaling.
2.Panel tags must match body citations 100%:
（1）*Nature* family: lowercase bold `a`, `b`, `c` (no parentheses).
（2）*Science* / *Comms. Eng.*: uppercase bold `A`, `B`, `C` (no parentheses).
（3）Elsevier / IEEE / ASME / Chinese engineering journals: lowercase `(a)`, `(b)`, `(c)`.
3.Four-part captions: `Fig. X | Bold summary title. a, Panel A setup and encodings. b, Panel B comparison (model curve vs experimental markers). Error bars denote 1 s.d. (n = 5 independent trials).`

## 3.Core Quality Checklist (Hard Redlines vs Best Practices)

Hard redlines:
1.Report exact material grades, sensor/controller models, sampling intervals, and test standards.
2.State solver settings, constitutive parameters, boundary conditions, and mesh/step-independence checks.
3.Plot model/simulation curves alongside experimental data with explicit error metrics (`MAE`, `RMSE`, `NRMSE`, relative error). Never alter measured data to fit theory.
4.Label every mean, error bar, and shaded band with sample size `n` and definition (SD, SE, or CI).
5.Use three-line tables (no vertical rules) with explicit `quantity / unit` headers and repeating headers across pages.
6.Enforce clean typography (zero special Unicode spaces, zero half-width tilde `~` numeric ranges, clean metadata scrubbed before submission).

Best practices:
1.Start Results paragraphs with a physical finding or quantitative trend—never "As shown in Fig. X".
2.Pair baseline values, target values, and relative improvements without repeating approximate numbers in parentheses.
3.Include at least one cross-method benchmark plot or comparison table (Table I style).
4.Use Discussion to state 1-2 explicit engineering limitations or failure boundaries alongside concrete next steps.
