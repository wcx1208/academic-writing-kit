#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Zero-dependency numeric reconciliation for result_id values across data, tables, and manuscripts."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import zipfile
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from xml.etree import ElementTree as ET

ID = re.compile(r"(?<![A-Za-z0-9_])R\d+(?:[-_][A-Za-z0-9]+)*(?![A-Za-z0-9_])", re.I)
VALUE = re.compile(
    r"(?<![A-Za-z0-9_.])[-+]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?:[eE][-+]?\d+)?"
)
UNITS: dict[str, tuple[str, Decimal]] = {}
for _names, _kind, _scale in [
    ("% ％ percent 百分比", "ratio", "0.01"),
    ("比例 ratio fraction", "ratio", "1"),
    ("pp 百分点", "pp", "1"),
    ("s sec second seconds 秒", "time", "1"),
    ("min minutes minute 分钟", "time", "60"),
    ("h hr hour hours 小时", "time", "3600"),
    ("ms 毫秒", "time", "0.001"),
    ("m 米", "length", "1"),
    ("mm 毫米", "length", "0.001"),
    ("cm 厘米", "length", "0.01"),
    ("km 千米", "length", "1000"),
    ("g 克", "mass", "0.001"),
    ("kg 千克", "mass", "1"),
    ("m/s", "speed", "1"),
    ("km/h", "speed", "0.2777777777777777777777777778"),
    ("W 瓦", "power", "1"),
    ("kW", "power", "1000"),
    ("mW", "power", "0.001"),
    ("J 焦耳", "energy", "1"),
    ("kJ", "energy", "1000"),
    ("Wh", "energy", "3600"),
    ("kWh", "energy", "3600000"),
    ("A", "current", "1"),
    ("mA", "current", "0.001"),
    ("V", "voltage", "1"),
    ("mV", "voltage", "0.001"),
    ("N", "force", "1"),
    ("kN", "force", "1000"),
    ("Pa", "pressure", "1"),
    ("kPa", "pressure", "1000"),
    ("MPa", "pressure", "1000000"),
    ("Ah", "capacity", "1"),
    ("mAh", "capacity", "0.001"),
    ("°C ℃", "celsius", "1"),
    ("K", "kelvin", "1"),
]:
    for _word in _names.split():
        UNITS[_word] = (_kind, Decimal(_scale))

UNIT = re.compile(
    r"\s*(" + "|".join(map(re.escape, sorted(UNITS, key=len, reverse=True))) + r")(?![A-Za-z/])"
)
STATE = re.compile(r"未核|待核|待验|停用|已替代|弃用|已核|通过|verified|pending|retired|approved", re.I)
LIVE = {"已核", "通过", "verified", "approved"}


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def normal(raw: object) -> str:
    txt = str(raw).replace("−", "-").replace("％", "%").replace(r"\%", "%").replace("\u00a0", " ")
    txt = re.sub(r"\\(?:,|;|!|quad\b)|[$~]", " ", txt)
    txt = re.sub(r"\\(?:text|mathrm|mathbf|num|textbf|textit|emph)\{([^{}]*)\}", r"\1", txt)
    txt = re.sub(r"\\(?:SI|qty)\{([^{}]+)\}\{([^{}]+)\}", r"\1 \2", txt)
    txt = re.sub(
        r"\\(?:eqref|ref|cite\w*|label|includegraphics|pageref|url)(?:\[[^\]]*\])?\{[^}]*\}",
        " ",
        txt,
    )
    txt = re.sub(r"\s*(?:\\times|×)\s*10\s*\^\s*\{?([+-]?\d+)\}?", r"e\1", txt)
    return txt


def quantities(text: object):
    t = ID.sub(lambda m: " " * len(m[0]), normal(text))
    for match in VALUE.finditer(t):
        try:
            v = Decimal(match[0].replace(",", ""))
        except InvalidOperation:
            continue
        unit = UNIT.match(t, match.end())
        yield (v, unit[1] if unit else "", match.start(), unit.end() if unit else match.end())


def label(q) -> str:
    return f"{q[0]}{q[1]}"


def equal(ref, shown, round_display: bool = True) -> bool:
    """Convert to displayed unit and compare with HALF_UP rounding to last displayed digit."""
    a, ka = UNITS.get(ref[1], (ref[1], Decimal(1)))
    b, kb = UNITS.get(shown[1], (shown[1], Decimal(1)))
    if a != b:
        return False
    goal = ref[0] * ka / kb
    if goal == shown[0]:
        return True
    if not round_display:
        return abs(goal - shown[0]) <= max(abs(goal), abs(shown[0])) * Decimal("1e-12")
    if goal * shown[0] < 0:
        return False
    try:
        step = Decimal(1).scaleb(shown[0].as_tuple().exponent)
        return goal.quantize(step, rounding=ROUND_HALF_UP) == shown[0]
    except InvalidOperation:
        return False


def records(path: Path):
    """Read structured records from JSON or CSV containing result_id and value."""
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text("utf-8-sig"), parse_float=Decimal)
        rows = data if isinstance(data, list) else [data]
    else:
        with path.open(encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
    for n, row in enumerate(rows, 1):
        key = str(row.get("result_id", row.get("id", row.get("ID", "")))).strip().upper()
        if not ID.fullmatch(key):
            continue
        if row.get("figure_sha256"):
            name = row.get("figure", "")
            if not name or Path(name).name != name:
                raise ValueError("Figure name must be a filename in the same directory as the record.")
            image = path.parent / name
            if not image.is_file() or image.is_symlink():
                raise ValueError(f"{key}: figure not found: {name}")
            if hashlib.sha256(image.read_bytes()).hexdigest() != row["figure_sha256"]:
                raise ValueError(f"{key}: figure {name} changed since it was recorded.")
        val = row.get("value")
        if val is None and isinstance(row.get("metrics"), dict):
            metrics = row["metrics"]
            val = metrics.get("value", metrics.get(key))
            if val is None and len(metrics) == 1:
                val = next(iter(metrics.values()))
            if isinstance(val, dict):
                row = {**row, **val}
                val = val.get("value")
            if val is None:
                raise ValueError(f"{key}: multi-metric record requires explicit value field.")
        unit = str(row.get("unit", "")).strip()
        values = list(quantities(val))
        if len(values) != 1:
            raise ValueError(f"{key}: requires a single finite numeric value.")
        v, sym, *_ = values[0]
        if unit and sym and unit != sym and UNITS.get(unit) != UNITS.get(sym):
            raise ValueError(f"{key}: conflicting unit fields ({unit!r} vs {sym!r}).")
        metric = str(row.get("metric", row.get("name", ""))).strip()
        yield key, (v, unit or sym), metric, str(row.get("status", "")).strip(), n


def lines(path: Path):
    ext = path.suffix.lower()
    if ext == ".docx":
        with zipfile.ZipFile(path) as z:
            tree = ET.fromstring(z.read("word/document.xml"))
        for par in tree.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
            yield "".join(x.text or "" for x in par.iter() if x.tag.endswith("}t"))
    elif ext == ".pdf":
        import fitz  # Optional PyMuPDF

        with fitz.open(path) as doc:
            for pg in doc:
                yield from pg.get_text(sort=True).splitlines()
    else:
        yield from path.read_text("utf-8-sig").splitlines()


def table_rows(path: Path):
    if path.suffix.lower() in {".json", ".csv"}:
        yield from records(path)
        return
    fenced = False
    for n, line in enumerate(lines(path), 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        cells = [s.strip(" `") for s in line.strip().replace("｜", "|").strip("|").split("|")]
        if not cells:
            continue
        match = ID.search(cells[0]) if len(cells) > 1 else ID.match(cells[0])
        if not match:
            continue
        value = cells[1] if len(cells) > 1 else cells[0][match.end():]
        if len(cells) > 2 and cells[2] in UNITS and not any(q[1] for q in quantities(value)):
            value += " " + cells[2]
        qs = list(quantities(value))
        state = STATE.search(cells[-1])
        name = cells[0][match.end():].strip(" /:：")
        if not name and qs:
            name = normal(value)[: qs[0][2]].strip(" /:：")
        yield match[0].upper(), qs[0] if len(qs) == 1 else None, name, state[0] if state else "", n


def check_numbers(table: Path | None, manuscripts, inputs=()):
    errors: list[str] = []
    warnings: list[str] = []
    refs: dict = {}
    names: dict[str, str] = {}
    states: dict[str, str] = {}
    verified: set[str] = set()
    used: set[str] = set()
    count = 0
    links = 0
    pending = 0

    def problem(text: str, fail: bool = False) -> None:
        target = errors if fail else warnings
        if text not in target:
            target.append(text)

    if table and table.is_file():
        try:
            for key, q, name, status, n in table_rows(table):
                if key in refs:
                    problem(f"{table.name}:{n} {key} duplicate result_id", True)
                    continue
                refs[key] = q
                states[key] = status.lower()
                if name and len(name) > 1:
                    names[key] = name
                if q is None:
                    problem(f"{table.name}:{n} {key} is not a single numeric value")
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as err:
            problem(f"{table.name} failed to parse summary table: {err}", True)
    elif table:
        problem(f"Summary table not found: {table}", True)

    known: dict = {}
    for p in dict.fromkeys(inputs):
        try:
            rows = list(records(p))
            if not rows:
                problem(f"{p.name} has no result_id,value rows to reconcile")
            for key, q, name, status, n in rows:
                loc = f"{p.name}:{n} {key}"
                if key in known and not equal(known[key], q, False):
                    problem(f"{loc} conflicting sources: {label(known[key])} vs {label(q)}", True)
                if status and status.lower() not in LIVE:
                    problem(f"{loc} source status is {status}; review required", True)
                known[key] = q
                if not table:
                    refs[key] = q
                    states[key] = status.lower()
                    if name:
                        names[key] = name
                elif key not in refs:
                    problem(f"{loc} missing from summary table")
                elif refs[key]:
                    links += 1
                    if not equal(q, refs[key]):
                        problem(f"{loc} source {label(q)} conflicts with table {label(refs[key])}", True)
                    else:
                        verified.add(key)
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as err:
            problem(f"{p.name} failed to parse source data: {err}", True)

    for p in manuscripts:
        p = Path(p)
        if not p.is_file():
            problem(f"Manuscript not found: {p}", True)
            continue
        fenced = False
        for n, raw in enumerate(lines(p), 1):
            if raw.strip().startswith("```"):
                fenced = not fenced
                continue
            if fenced:
                continue
            txt = raw
            tag = ""
            if p.suffix.lower() == ".tex":
                parts = re.split(r"(?<!\\)%", raw, maxsplit=1)
                txt = parts[0]
                if len(parts) > 1 and re.match(r"^\s*(?:@?result\s*[:= ]\s*)?R\d", parts[1], re.I):
                    tag = parts[1]
            elif "<!--" in raw:
                txt, tag = raw.split("<!--", 1)
            if not txt.strip():
                continue
            if txt.lstrip().startswith(
                (
                    "\\definecolor",
                    "\\usepackage",
                    "\\documentclass",
                    "\\graphicspath",
                    "\\colorlet",
                    "\\setlength",
                    "\\pdfinfo",
                )
            ):
                continue
            txt = normal(txt)
            ids = [i[0].upper() for i in ID.finditer(txt + " " + tag)]
            if not ids:
                ids = [k for k, v in names.items() if v.casefold() in txt.casefold()]
                ids.sort(key=lambda k: txt.casefold().find(names[k].casefold()))
            qs = list(quantities(txt))
            loc = f"{p.name}:{n}"
            if not qs and not tag and not any(k in refs for k in ids):
                continue
            if not tag and ids and all(len(k) == 2 and k not in refs for k in ids):
                continue
            if not ids:
                flags = [label(q) for q in qs if q[1]]
                if flags and (refs or "summary" in p.stem.lower()):
                    pending += 1
                    problem(f"{loc} unbound numeric values {' / '.join(flags[:6])}")
                continue
            for key in ids:
                if key not in refs:
                    problem(f"{loc} unknown result_id {key}", True)
                elif refs[key] is None:
                    problem(f"{loc} {key} has no single numeric value in table", True)
                elif states.get(key) not in LIVE:
                    problem(
                        f"{loc} {key} status is {states.get(key) or 'unspecified'}",
                        bool(states.get(key)),
                    )
            if len(qs) != len(ids):
                typed = [q for q in qs if q[1]]
                if len(typed) == len(ids) and all(refs.get(k) and refs[k][1] for k in ids):
                    qs = typed
                else:
                    pending += 1
                    problem(f"{loc} {','.join(ids)} paired with {len(qs)} numbers; split line or verify")
                    continue
            for key, q in zip(ids, qs):
                if not refs.get(key):
                    continue
                used.add(key)
                count += 1
                expected = refs[key]
                if not equal(expected, q):
                    problem(f"{loc} {key} manuscript {label(q)} != table {label(expected)}", True)
                elif key in verified and not equal(known[key], q):
                    problem(f"{loc} {key} manuscript {label(q)} != source {label(known[key])}", True)
    if refs and not count:
        problem("No reconcilable manuscript values matched; link values using R-IDs or metric names.")
    return dict(
        ok=not errors,
        errors=errors,
        warnings=warnings,
        defined=len(refs),
        checked=count,
        source_checks=links,
        unbound_lines=pending,
        unused=sorted(set(refs) - used),
        without_source=sorted(used - verified),
    )


def project_numbers(root: Path, files):
    table = root / "results_summary.md"
    inputs = []
    for folder in (root / "results", root / "paper" / "figures"):
        if folder.is_dir():
            for p in sorted(folder.rglob("*")):
                if p.suffix.lower() not in (".csv", ".json") or p.name.startswith("DEMO_"):
                    continue
                if folder.name == "figures" and not p.name.endswith((".results.csv", ".results.json")):
                    continue
                inputs.append(p)
    return check_numbers(
        table if table.is_file() else None,
        [p for p in files if p.stem not in ("07_references", "09_ai")],
        inputs,
    )


def command(args: argparse.Namespace) -> int:
    _configure_utf8_stdio()
    r = check_numbers(args.table, args.files, args.source)
    if not args.table and not args.source:
        r["errors"].append("Specify --table and/or --source.")
    if not r["defined"]:
        r["errors"].append("No valid R-ID records parsed.")
    if not r["checked"]:
        r["errors"].append("No manuscript values matched.")
    r["ok"] = not r["errors"]
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(
            f"Summary: {r['defined']} defined, {r['source_checks']} source checks, "
            f"{r['checked']} manuscript checks, {r['unbound_lines']} unbound line(s)"
        )
        for k in ("errors", "warnings"):
            for x in r[k]:
                print(f"[{k[:-1].upper()}] {x}")
        if r["without_source"]:
            print("Table-only (no --source check):", ", ".join(r["without_source"]))
    return int(not r["ok"] or (args.strict and bool(r["warnings"] or r["without_source"])))


def add_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("files", type=Path, nargs="+", help="TeX / Markdown / DOCX / PDF manuscript files.")
    parser.add_argument("--table", type=Path, help="Result summary table (Markdown / CSV / JSON).")
    parser.add_argument("--source", type=Path, action="append", default=[], help="Source calculation CSV/JSON (repeatable).")
    parser.add_argument("--strict", action="store_true", help="Fail on warnings or missing source records.")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON report.")
    parser.set_defaults(func=command)


if __name__ == "__main__":
    _configure_utf8_stdio()
    p = argparse.ArgumentParser(description=__doc__)
    add_options(p)
    raise SystemExit(command(p.parse_args()))
