---
name: academic-de-ai
description: Contextual de-AI editing, anti-defensive academic prose refinement, and formatting hygiene for English and Chinese scientific manuscripts. Aligned with tools/prose_linter.py.
---

# Academic De-AI & Style Hygiene Skill

Refine drafted scientific text into direct, restrained, evidence-backed prose compatible with top international and Chinese engineering journals. Pair with `python -B tools/writing_pipeline.py prose-lint <file>` (advisory by default; `--strict-style` to fail on advisories).

## Non-Negotiable Integrity Rules

1.Never alter measured data, simulation JSONs, or experimental uncertainties to smooth prose or match theoretical expectations.
2.Separate calibrated fits from out-of-sample predictions. Parameters fitted on dataset A yield **calibrated/fitted** values on dataset A, and **predictions** only on held-out conditions.

## Contextual Style Audit

1.Audit hollow AI transitions rather than banning terms blindly:
（1）Chinese examples: 值得注意的是, 综上所述, 不难看出, 由此可见, 如前所述, 总而言之, 奠定了坚实基础, 发挥了关键作用.
（2）English examples: `delve into`, `testament to`, `tapestry of`, `pivotal role`, `underscore the importance`, `it is worth noting that`, `multifaceted`, `game-changer`. Retain domain-specific technical terms (such as `robust` when paired with quantitative stability margins or statistical bounds).
2.Remove defensive hedging ("Although our method has limitations, it still shows great potential...") and state model boundaries concretely at the end of Discussion.
3.Remove redundant parenthetical restatements of exact numbers (e.g., drop `(approx. 25%)` right after `25.4%`).
4.Keep single-factor sweep thresholds tied to their fixed parameters—never merge thresholds obtained under different fixed conditions into a false joint condition.
5.Formatting checks: zero special Unicode spaces (`U+3000`, `U+2000-U+200F`, `U+202F`, `U+205F`, `U+00A0`, `U+FEFF`), zero half-width tilde `~` numeric ranges, full double percent signs (`20%-40%`), leading zeros (`0.08`), and at most one slash in compound units (`W/(m·K)` or `kg·m²·s⁻¹`).
