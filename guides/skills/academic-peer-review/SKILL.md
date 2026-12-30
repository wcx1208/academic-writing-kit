---
name: academic-peer-review
description: Four-perspective simulated peer review and Rebuttal Matrix generator for scientific manuscripts, enforcing data, statistical, and citation honesty.
---

# Academic Peer Review Simulation Skill

Stress-test drafts before submission using targeted spot checks or a full four-reviewer simulation (Editor/Novelty, Methodology/Modeling Rigor, Claim-Evidence-Citation Auditor, Figure & Statistics Reviewer).

## Four Review Lenses

1.Reviewer A — Novelty & Structure: verify problem -> gap -> scientific question -> quantitative contribution flow; flag unsupported claims like "first" or "groundbreaking".
2.Reviewer B — Methodology & Rigor: check dimensional consistency, dimensionless numbers, solver/boundary assumptions, calibration vs prediction separation, baseline fairness, and error-source decomposition.
3.Reviewer C — Claim-Evidence-Citation Audit: trace every factual claim to a table/figure/equation, source record, or verified citation. Pair with `writing_pipeline.py cite-verify`.
4.Reviewer D — Figures & Statistics: verify physical column width, legible equivalent font sizes (>= 5-6 pt), redundant encoding (color + linestyle/marker), zeroed bar baselines, explicit SD/SE/CI and `n`, and block significance stars without reported statistical tests.

## Full Output Format

1.Overall recommendation (`Reject` / `Major Revision` / `Minor Revision`) and top 3 decisive weaknesses.
2.Major Comments (`[M1]`, `[M2]`, ...): exact location + evidence-backed issue + concrete fix.
3.Minor Comments (`[m1]`, `[m2]`, ...): notation, units, captions, prose conciseness.
4.Rebuttal Matrix: `ID | Core Concern | Planned Revision / Extra Experiment | Target Location`.
