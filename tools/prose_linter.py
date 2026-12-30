#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Academic prose linter: formatting hard checks, contextual style advisories, and data cross-check."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from typing import Any

AI_CLICHES_ZH = (
    "值得注意的是",
    "不言而喻",
    "显而易见",
    "总而言之",
    "综上所述",
    "如前所述",
    "毋庸置疑",
    "众所周知",
    "画龙点睛",
    "守恒会计",
    "总本钱",
    "大开杀戒",
    "最先掉链子",
    "转速疾飙",
    "赋能",
    "抓手",
    "显著提升了一个量级",
)

AI_CLICHES_EN = (
    "delve into",
    "testament to",
    "tapestry of",
    "underscore the importance",
    "multifaceted",
    "game-changer",
    "pivotal role",
    "it is worth noting that",
    "needless to say",
    "last but not least",
    "in today's fast-paced",
    "groundbreaking paradigm",
)

DEFENSIVE_HEDGES = (
    "在一定程度上可以说",
    "某种意义上而言",
    "或许在某种程度上",
    "might possibly",
    "could potentially",
    "somewhat arguably",
    "to some extent it seems",
)

SPECIAL_SPACE_RE = re.compile(r"[\u3000\u2000-\u200f\u202f\u205f\u00a0]")
REDUNDANT_PAREN_RE = re.compile(r"（(?:约|不足|降|至多|大约|接近)\s*\d[^）]{0,16}）")
INCOMPLETE_PCT_RE = re.compile(r"(?<!\d)\d+(?:\.\d+)?\s*[～\-至]\s*\d+(?:\.\d+)?%")
MISSING_LEADING_ZERO_RE = re.compile(r"(?<![\d.A-Za-z_])\.\d+")
DOUBLE_SLASH_UNIT_RE = re.compile(
    r"/\([^)]*/[^)]*\)|(?<![A-Za-z0-9_])[A-Za-z²³⁻¹]+/[A-Za-z²³⁻¹·]+/[A-Za-z²³⁻¹]+(?![A-Za-z0-9_])"
)
RANGE_TILDE_RE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:%|°|℃|mm|cm|m|km|kg|g|s|ms|min|h|Hz|kHz|MHz|Pa|kPa|MPa|GPa|N|kN|V|A|W|K)?\s*~\s*\d+(?:\.\d+)?\s*%?"
)
ORDINAL_SPACE_RE = re.compile(r"^\s*(?:\d+(?:\.\d+)*|（\d+）|[一二三四五六七八九十]+、)\s+\S")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
URL_RE = re.compile(r"(?:https?|file|ftp)://\S+", re.IGNORECASE)
WIN_PATH_RE = re.compile(r"[A-Za-z]:[\\/][^\s\"'`<>|()]+")
REL_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9_./()\-])(?:\.{1,2}[\\/]|[A-Za-z0-9_.-]+[\\/])[A-Za-z0-9_.\-/\\]+(?:\.[A-Za-z0-9]{1,8}\b|[\\/](?![A-Za-z0-9²³⁻¹·]))"
)
KEY_NUM_RE = re.compile(r"(?<![A-Za-z0-9_./-])(\d+(?:\.\d+)?%|\d+\.\d+)(?![A-Za-z0-9_./-])")


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _strip_code_links_paths(line: str) -> str:
    """Mask inline code, URLs, markdown link targets, and file paths before unit/prose checks."""
    s = INLINE_CODE_RE.sub(" ", line)
    s = MD_LINK_RE.sub(lambda m: m.group(1), s)
    s = URL_RE.sub(" ", s)
    s = WIN_PATH_RE.sub(" ", s)
    s = re.sub(
        r"(?<![A-Za-z0-9_./()\-²³⁻¹·])(?:\.{1,2}/|\.[A-Za-z0-9_-]+/|/(?!\())[A-Za-z0-9_.\-/]+"
        r"|(?<![A-Za-z0-9_./()\-²³⁻¹·])[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+(?:\.[A-Za-z0-9]{1,8}\b|/(?![A-Za-z0-9²³⁻¹·]))"
        r"|(?<![A-Za-z0-9_./()\-²³⁻¹·])[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+){3,}",
        " ",
        s,
    )
    s = REL_PATH_RE.sub(" ", s)
    return s


def _extract_text(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".docx":
        from docx import Document

        doc = Document(str(path))
        p_txt = "\n".join(p.text for p in doc.paragraphs)
        t_txt = "\n".join(c.text for t in doc.tables for r in t.rows for c in r.cells)
        return p_txt + "\n" + t_txt
    if ext == ".pdf":
        import fitz

        with fitz.open(str(path)) as pdf:
            return "\n".join(pg.get_text() for pg in pdf)
    return path.read_text(encoding="utf-8", errors="replace")


def _collect_float_values(obj: Any, out: list[float]) -> None:
    if isinstance(obj, dict):
        for v in obj.values():
            _collect_float_values(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _collect_float_values(v, out)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out.append(float(obj))
    elif isinstance(obj, str):
        s = obj.strip().replace("%", "")
        try:
            out.append(float(s))
        except ValueError:
            pass


def _load_reference_numbers(data_path: Path) -> list[float]:
    ext = data_path.suffix.lower()
    vals: list[float] = []
    if ext == ".json":
        raw_data = json.loads(data_path.read_text(encoding="utf-8-sig"))
        _collect_float_values(raw_data, vals)
    elif ext == ".csv":
        text = data_path.read_text(encoding="utf-8-sig", errors="replace")
        for row in csv.reader(text.splitlines()):
            for cell in row:
                _collect_float_values(cell, vals)
    else:
        raw_txt = data_path.read_text(encoding="utf-8-sig", errors="replace")
        for tok in re.findall(r"-?\d+(?:\.\d+)?", raw_txt):
            vals.append(float(tok))
    return vals


def _cross_check_numbers(text: str, data_path: Path) -> dict[str, Any]:
    ref_vals = _load_reference_numbers(data_path)
    clean_lines: list[str] = []
    in_code = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if not in_code:
            clean_lines.append(_strip_code_links_paths(line))
    prose_tokens: list[str] = []
    seen_tok: set[str] = set()
    for m in KEY_NUM_RE.findall("\n".join(clean_lines)):
        if m not in seen_tok:
            seen_tok.add(m)
            prose_tokens.append(m)

    matched: list[str] = []
    unmatched: list[str] = []
    for tok in prose_tokens:
        is_pct = tok.endswith("%")
        raw_str = tok[:-1] if is_pct else tok
        decimals = len(raw_str.split(".")[1]) if "." in raw_str else 0
        val = float(raw_str)
        tol = 0.55 * (10.0 ** (-decimals))
        hit = any(abs(val - rv) <= tol for rv in ref_vals)
        if not hit and is_pct:
            hit = any(abs(val - rv * 100.0) <= tol for rv in ref_vals)
        if hit:
            matched.append(tok)
        else:
            unmatched.append(tok)

    return {
        "data_file": str(data_path),
        "reference_number_count": len(ref_vals),
        "prose_key_number_count": len(prose_tokens),
        "matched_count": len(matched),
        "unmatched_count": len(unmatched),
        "matched": matched[:30],
        "unmatched_samples": unmatched[:30],
        "summary": (
            f"Matched {len(matched)}/{len(prose_tokens)} key numbers against source data"
            + (f" ({len(unmatched)} unmatched; verify derivations/conversions)." if unmatched else ".")
        ),
    }


def lint_text(
    text: str,
    file_label: str = "<text>",
    data_path: str | Path | None = None,
    check_ordinal_spaces: bool = True,
    strict_style: bool = False,
) -> dict[str, Any]:
    """Run hard formatting checks, contextual style advisories, and optional data cross-check."""
    errors: list[dict[str, Any]] = []
    advisories: list[dict[str, Any]] = []

    body_for_bom = text[1:] if text.startswith("\ufeff") else text
    bom_cnt = body_for_bom.count("\ufeff")
    if bom_cnt > 0:
        errors.append({"rule": "no_inline_bom", "severity": "error", "detail": f"Found {bom_cnt} inline U+FEFF character(s)"})

    special_hits: dict[str, int] = {}
    for ch in SPECIAL_SPACE_RE.findall(text):
        cp = f"U+{ord(ch):04X}"
        special_hits[cp] = special_hits.get(cp, 0) + 1
    if special_hits:
        errors.append({
            "rule": "no_special_unicode_spaces",
            "severity": "error",
            "detail": f"Special Unicode spaces found: {special_hits}",
        })

    box_cnt = text.count("\u25a1")
    if box_cnt > 0:
        errors.append({"rule": "no_box_glyph", "severity": "error", "detail": f"Found {box_cnt} box glyph(s) U+25A1"})

    in_code = False
    for idx, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        clean_line = _strip_code_links_paths(line)
        low_line = clean_line.lower()

        for phrase in AI_CLICHES_ZH:
            if phrase in clean_line:
                advisories.append({"rule": "ai_cliche_zh", "severity": "advisory", "line": idx, "detail": phrase})
        for phrase in AI_CLICHES_EN:
            if phrase in low_line:
                advisories.append({"rule": "ai_cliche_en", "severity": "advisory", "line": idx, "detail": phrase})
        for hedge in DEFENSIVE_HEDGES:
            if hedge in low_line:
                advisories.append({"rule": "defensive_hedge", "severity": "advisory", "line": idx, "detail": hedge})

        if RANGE_TILDE_RE.search(clean_line):
            errors.append({"rule": "no_halfwidth_tilde_range", "severity": "error", "line": idx, "detail": stripped[:80]})
        if check_ordinal_spaces and ORDINAL_SPACE_RE.match(line) and not stripped.startswith(("|", "#")):
            advisories.append({"rule": "ordinal_space", "severity": "advisory", "line": idx, "detail": stripped[:80]})
        for m in REDUNDANT_PAREN_RE.findall(clean_line):
            advisories.append({"rule": "redundant_parenthetical_num", "severity": "advisory", "line": idx, "detail": m})
        for m in INCOMPLETE_PCT_RE.findall(clean_line):
            if "%" not in m[:-1]:
                errors.append({"rule": "pct_range_missing_symbol", "severity": "error", "line": idx, "detail": m})
        for m in MISSING_LEADING_ZERO_RE.findall(clean_line):
            if not re.search(r"\.[0-9]{2,}\b", clean_line):
                continue
            advisories.append({"rule": "leading_zero", "severity": "advisory", "line": idx, "detail": m})
        for m in DOUBLE_SLASH_UNIT_RE.findall(clean_line):
            errors.append({"rule": "double_slash_unit", "severity": "error", "line": idx, "detail": m})

    data_check = _cross_check_numbers(text, Path(data_path).resolve()) if data_path else None
    is_ok = (len(errors) == 0) and (not strict_style or len(advisories) == 0)

    return {
        "file": file_label,
        "ok": is_ok,
        "strict_style": strict_style,
        "errors": errors,
        "advisories": advisories,
        "warnings": advisories,
        "data_cross_check": data_check,
    }


def lint_file(
    file_path: str | Path,
    data_path: str | Path | None = None,
    check_ordinal_spaces: bool = True,
    strict_style: bool = False,
) -> dict[str, Any]:
    """Lint an academic manuscript (.md/.tex/.typ/.docx/.pdf)."""
    p = Path(file_path).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"File not found: {p}")
    txt = _extract_text(p)
    rep = lint_text(
        txt,
        file_label=str(p),
        data_path=data_path,
        check_ordinal_spaces=check_ordinal_spaces,
        strict_style=strict_style,
    )

    if data_path:
        from result_check import check_numbers

        data = Path(data_path).resolve()
        if data.suffix.lower() in (".md", ".csv", ".json"):
            if data.suffix.lower() == ".md":
                numeric = check_numbers(data, [p])
            else:
                numeric = check_numbers(None, [p], [data])
            if numeric["defined"] or numeric["errors"]:
                rep["result_ids"] = numeric
                for problem in numeric["errors"]:
                    rep["errors"].append({"type": "result_id", "detail": problem})
                for issue in numeric["warnings"]:
                    rep["advisories"].append({"type": "result_id", "detail": issue})
                rep["ok"] = rep["ok"] and numeric["ok"] and not (strict_style and bool(numeric["warnings"]))
    return rep


def main() -> int:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description="Academic prose linter (formatting checks, style advisories, data cross-check)."
    )
    parser.add_argument("file", help="Target manuscript (.md/.tex/.typ/.docx/.pdf).")
    parser.add_argument("--data", help="Optional JSON/CSV/MD data file for numeric cross-check.")
    parser.add_argument("--no-ordinal-check", action="store_true")
    parser.add_argument("--strict-style", action="store_true", help="Treat style advisories as blocking failures.")
    parser.add_argument("--json", dest="json_out")
    args = parser.parse_args()

    rep = lint_file(
        args.file,
        data_path=args.data,
        check_ordinal_spaces=not args.no_ordinal_check,
        strict_style=args.strict_style,
    )
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
