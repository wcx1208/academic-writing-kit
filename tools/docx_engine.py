#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reusable academic DOCX engine: OMML math, Word COM SVG embedding, three-line tables, and audit."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from meta_scrubber import clean_docx_metadata, default_author, scan_file_traces

XSL_CANDIDATES = (
    os.getenv("ACADEMIC_MML2OMML_XSL", ""),
    r"C:\Program Files\Microsoft Office\root\Office16\MML2OMML.XSL",
    r"C:\Program Files (x86)\Microsoft Office\root\Office16\MML2OMML.XSL",
)
MML_NS = "http://www.w3.org/1998/Math/MathML"
OMML_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

SONG, HEI, TIMES = "宋体", "黑体", "Times New Roman"
GREEK_LOWER = set("αβγδεζηθικλμνξοπρστυφχψω")
UPRIGHT_SYM = {"Δ"}
SPECIAL_SPACE_RE = re.compile(r"[\u3000\u2000-\u200f\u202f\u205f\u00a0\ufeff]")
XML_SPACE_ATTR = "{http://www.w3.org/XML/1998/namespace}space"

_CACHED_XSLT: Any = None


def _find_xsl_path() -> Path:
    for cand in XSL_CANDIDATES:
        if cand and Path(cand).is_file():
            return Path(cand)
    raise FileNotFoundError(
        "MML2OMML.XSL not found. Set ACADEMIC_MML2OMML_XSL or install Microsoft Office on Windows."
    )


def _normalize_spaces(text: str) -> str:
    """Replace fullwidth and special Unicode spaces with standard ASCII space."""
    return SPECIAL_SPACE_RE.sub(" ", text)


def _normalize_omml_spaces(omml_el: Any) -> None:
    """Scrub special Unicode spaces inside <m:t> nodes and preserve ASCII spaces explicitly."""
    for mt in omml_el.findall(f".//{{{OMML_NS}}}t"):
        if mt.text and SPECIAL_SPACE_RE.search(mt.text):
            mt.text = _normalize_spaces(mt.text)
        if mt.text and (mt.text.startswith(" ") or mt.text.endswith(" ") or "  " in mt.text):
            mt.set(XML_SPACE_ATTR, "preserve")


def _get_xslt() -> Any:
    global _CACHED_XSLT
    from lxml import etree

    if _CACHED_XSLT is None:
        _CACHED_XSLT = etree.XSLT(etree.parse(str(_find_xsl_path())))
    return _CACHED_XSLT


def mml_to_omml(inner_mml: str, size_pt: float = 12.0) -> Any:
    """Convert Presentation MathML fragment into Word native <m:oMath> with Cambria Math font size."""
    from lxml import etree

    mml_clean = inner_mml.strip()
    if mml_clean.startswith("<math"):
        mml_el = etree.fromstring(mml_clean)
    else:
        mml_el = etree.fromstring(f'<math xmlns="{MML_NS}">{mml_clean}</math>')
    omml_el = _get_xslt()(mml_el).getroot()
    sz_half_pt = str(int(round(size_pt * 2)))
    for mr in omml_el.findall(f".//{{{OMML_NS}}}r"):
        rpr = etree.Element(f"{{{W_NS}}}rPr")
        rf = etree.SubElement(rpr, f"{{{W_NS}}}rFonts")
        rf.set(f"{{{W_NS}}}ascii", "Cambria Math")
        rf.set(f"{{{W_NS}}}hAnsi", "Cambria Math")
        sz = etree.SubElement(rpr, f"{{{W_NS}}}sz")
        sz.set(f"{{{W_NS}}}val", sz_half_pt)
        szcs = etree.SubElement(rpr, f"{{{W_NS}}}szCs")
        szcs.set(f"{{{W_NS}}}val", sz_half_pt)
        idx = 1 if (len(mr) > 0 and mr[0].tag == f"{{{OMML_NS}}}rPr") else 0
        mr.insert(idx, rpr)
    _normalize_omml_spaces(omml_el)
    return omml_el


def latex_to_omml(latex_expr: str, size_pt: float = 12.0) -> Any:
    """Convert LaTeX formula string to Word native <m:oMath> via latex2mathml + MML2OMML.XSL."""
    import latex2mathml.converter

    mml_xml = latex2mathml.converter.convert(latex_expr)
    return mml_to_omml(mml_xml, size_pt=size_pt)


def set_run_font(
    run: Any,
    size: float,
    east: str = SONG,
    ascii_f: str = TIMES,
    bold: bool = False,
    italic: bool = False,
    sub: bool = False,
    sup: bool = False,
) -> None:
    """Apply paired CJK + Latin fonts and optional script/weight flags to a run."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt

    run.font.size = Pt(size)
    run.font.name = ascii_f
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.rFonts
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), ascii_f)
    rfonts.set(qn("w:hAnsi"), ascii_f)
    rfonts.set(qn("w:eastAsia"), east)
    if not (sub or sup or italic):
        rfonts.set(qn("w:hint"), "eastAsia")
    run.font.bold = bold
    run.font.italic = italic
    if sub:
        run.font.subscript = True
    if sup:
        run.font.superscript = True


def add_formatted_runs(
    p: Any,
    text: str,
    size: float = 12.0,
    east: str = SONG,
    bold: bool = False,
    ascii_f: str = TIMES,
    inline_mml: dict[str, str] | None = None,
) -> None:
    """Write text supporting §var_sub^sup§ inline math and ⟦key⟧ inline OMML tokens."""
    text = _normalize_spaces(text)
    inline_mml = inline_mml or {}
    parts = re.split(r"(§[^§]*§|⟦[^⟦⟧]*⟧)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("⟦") and part.endswith("⟧"):
            key = part[1:-1]
            if key in inline_mml:
                p._p.append(mml_to_omml(inline_mml[key], size_pt=size))
            else:
                p._p.append(latex_to_omml(key, size_pt=size))
        elif part.startswith("§") and part.endswith("§"):
            s = part[1:-1]
            i = 0
            while i < len(s):
                ch = s[i]
                if ch == "_":
                    i += 1
                    if i < len(s) and s[i] == "{":
                        j = s.index("}", i)
                        sub_txt = s[i + 1 : j]
                        run = p.add_run(sub_txt)
                        set_run_font(run, size, east, ascii_f, bold, italic=(sub_txt == "G"), sub=True)
                        i = j + 1
                    elif i < len(s):
                        run = p.add_run(s[i])
                        set_run_font(run, size, east, ascii_f, bold, italic=(s[i] == "G"), sub=True)
                        i += 1
                elif ch == "^":
                    i += 1
                    if i < len(s) and s[i] == "{":
                        j = s.index("}", i)
                        run = p.add_run(s[i + 1 : j])
                        set_run_font(run, size, east, ascii_f, bold, False, sup=True)
                        i = j + 1
                    elif i < len(s):
                        run = p.add_run(s[i])
                        set_run_font(run, size, east, ascii_f, bold, False, sup=True)
                        i += 1
                elif ch in UPRIGHT_SYM:
                    run = p.add_run(ch)
                    set_run_font(run, size, east, ascii_f, bold, italic=False)
                    i += 1
                elif ch.isalpha() and (ch.islower() or ch.isupper() or ch in GREEK_LOWER):
                    run = p.add_run(ch)
                    set_run_font(run, size, east, ascii_f, bold, italic=True)
                    i += 1
                else:
                    run = p.add_run(ch)
                    set_run_font(run, size, east, ascii_f, bold)
                    i += 1
        else:
            run = p.add_run(part)
            set_run_font(run, size, east, ascii_f, bold)


def disable_autospace(p: Any) -> None:
    """Disable autoSpaceDN/DE so numbers and headings stay tight without extra gaps."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    ppr = p._p.get_or_add_pPr()
    for tag in ("w:autoSpaceDN", "w:autoSpaceDE"):
        el = ppr.find(qn(tag))
        if el is None:
            el = OxmlElement(tag)
            ppr.append(el)
        el.set(qn("w:val"), "0")


def set_outline_level(p: Any, lvl: int) -> None:
    """Set w:outlineLvl so Word exports native PDF bookmarks."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    ppr = p._p.get_or_add_pPr()
    el = ppr.find(qn("w:outlineLvl"))
    if el is None:
        el = OxmlElement("w:outlineLvl")
        ppr.append(el)
    el.set(qn("w:val"), str(lvl))


def configure_a4_document(
    top_cm: float = 2.54,
    bottom_cm: float = 2.54,
    left_cm: float = 3.18,
    right_cm: float = 3.18,
) -> Any:
    """Create an A4 Document with standard academic margins and zh-CN language settings."""
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm

    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(top_cm)
    sec.bottom_margin = Cm(bottom_cm)
    sec.left_margin = Cm(left_cm)
    sec.right_margin = Cm(right_cm)

    settings = doc.settings.element
    if settings.find(qn("w:themeFontLang")) is None:
        tfl = OxmlElement("w:themeFontLang")
        tfl.set(qn("w:val"), "en-US")
        tfl.set(qn("w:eastAsia"), "zh-CN")
        settings.append(tfl)
    return doc


def add_para(
    doc: Any,
    text: str = "",
    size: float = 12.0,
    east: str = SONG,
    bold: bool = False,
    align: Any = None,
    indent_chars: float = 2.0,
    before: float = 0.0,
    after: float = 0.2,
    line: float = 1.15,
    ascii_f: str = TIMES,
    no_autospace: bool = False,
    inline_mml: dict[str, str] | None = None,
) -> Any:
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    if align is None:
        align = WD_ALIGN_PARAGRAPH.JUSTIFY
    p = doc.add_paragraph()
    if no_autospace:
        disable_autospace(p)
    pf = p.paragraph_format
    pf.alignment = align
    if indent_chars:
        pf.first_line_indent = Pt(size * indent_chars)
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    if line:
        pf.line_spacing = line
    if text:
        add_formatted_runs(p, text, size, east, bold, ascii_f, inline_mml=inline_mml)
    return p


def add_heading(doc: Any, text: str, level: int = 1) -> Any:
    """Add academic chapter (level=1, 16pt Heiti centered) or section (level=2, 14pt Songti bold left)."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    if level == 1:
        p = add_para(
            doc, text, size=16, east=HEI, bold=False, align=WD_ALIGN_PARAGRAPH.CENTER,
            indent_chars=0, before=6.0, after=3.0, line=1.1, no_autospace=True,
        )
        p.paragraph_format.keep_with_next = True
        set_outline_level(p, 0)
        return p
    p = add_para(
        doc, text, size=14, east=SONG, bold=True, align=WD_ALIGN_PARAGRAPH.LEFT,
        indent_chars=0, before=4.0, after=2.0, line=1.1, no_autospace=True,
    )
    p.paragraph_format.keep_with_next = True
    set_outline_level(p, max(0, level - 1))
    return p


def add_formula_line(
    doc: Any,
    expr: str,
    num: int | str,
    lead_p: Any = None,
    is_mml: bool = False,
    indent_pt: float = 48.0,
    tab_cm: float = 14.64,
    size_pt: float = 12.0,
) -> Any:
    """Add numbered display equation using native Word OMML with right-aligned numbering."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
    from docx.shared import Cm, Pt

    if lead_p is not None:
        lead_p.paragraph_format.keep_with_next = True
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
    pf.left_indent = Pt(indent_pt)
    pf.tab_stops.add_tab_stop(Cm(tab_cm), WD_TAB_ALIGNMENT.RIGHT)
    pf.space_before = Pt(2.0)
    pf.space_after = Pt(2.0)
    pf.line_spacing = 1.05
    pf.keep_together = True
    pf.keep_with_next = True
    omml = mml_to_omml(expr, size_pt=size_pt) if is_mml else latex_to_omml(expr, size_pt=size_pt)
    p._p.append(omml)
    r_tab = p.add_run("\t")
    set_run_font(r_tab, size_pt)
    r_num = p.add_run(f"({num})")
    set_run_font(r_num, size_pt)
    return p


def add_symbol_block(doc: Any, lines: list[str], size_pt: float = 12.0) -> Any:
    """Add hanging-indent symbol definition block separated by soft breaks."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    p = add_para(
        doc, "", size=size_pt, align=WD_ALIGN_PARAGRAPH.LEFT,
        indent_chars=0, before=0.0, after=2.0, line=1.1, no_autospace=True,
    )
    p.paragraph_format.left_indent = Pt(60)
    p.paragraph_format.first_line_indent = Pt(-36)
    for idx, ln in enumerate(lines):
        if idx > 0:
            brk = p.add_run()
            set_run_font(brk, size_pt)
            brk.add_break()
        add_formatted_runs(p, ln, size_pt)
    return p


def build_three_line_table(
    doc: Any,
    headers: list[str],
    rows: list[list[str]],
    widths_cm: list[float],
    note: str | None = None,
    font_size: float = 9.0,
    repeat_header: bool = True,
) -> Any:
    """Build centered three-line academic table with cantSplit and optional repeating header."""
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt

    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    all_rows = [headers] + rows

    for r_i, row in enumerate(tbl.rows):
        for c_i, cell in enumerate(row.cells):
            cell.width = Cm(widths_cm[c_i])
            cp = cell.paragraphs[0]
            cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cp.paragraph_format.line_spacing = 1.08
            cp.paragraph_format.space_before = Pt(1.0)
            cp.paragraph_format.space_after = Pt(1.0)
            for ln_i, ln in enumerate(str(all_rows[r_i][c_i]).split("\n")):
                if ln_i > 0:
                    brk = cp.add_run()
                    set_run_font(brk, font_size)
                    brk.add_break()
                add_formatted_runs(cp, ln, font_size, bold=(r_i == 0))
            tc_pr = cell._tc.get_or_add_tcPr()
            va = OxmlElement("w:vAlign")
            va.set(qn("w:val"), "center")
            tc_pr.append(va)
            if r_i < len(all_rows) - 1:
                cp.paragraph_format.keep_with_next = True
        tr_pr = row._tr.get_or_add_trPr()
        tr_pr.append(OxmlElement("w:cantSplit"))
        if r_i == 0 and repeat_header:
            tr_pr.append(OxmlElement("w:tblHeader"))

    tbl_pr = tbl._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for tag, sz in (("top", 12), ("bottom", 12)):
        e = OxmlElement(f"w:{tag}")
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), str(sz))
        e.set(qn("w:color"), "000000")
        borders.append(e)
    for tag in ("left", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{tag}")
        e.set(qn("w:val"), "none")
        borders.append(e)
    tbl_pr.append(borders)

    for cell in tbl.rows[0].cells:
        tc_pr = cell._tc.get_or_add_tcPr()
        tb = OxmlElement("w:tcBorders")
        e = OxmlElement("w:bottom")
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), "6")
        e.set(qn("w:color"), "000000")
        tb.append(e)
        tc_pr.append(tb)

    if note:
        add_para(
            doc, note, size=font_size, align=WD_ALIGN_PARAGRAPH.LEFT,
            indent_chars=0, before=1.0, after=3.0, line=1.1,
        )
    return tbl


def add_figure(
    doc: Any,
    img_png: str | Path,
    caption: str,
    width_cm: float = 14.0,
    svg_key: str | None = None,
    svg_path: str | Path | None = None,
    svg_map: dict[str, dict[str, Any]] | None = None,
) -> Any:
    """Insert picture + caption in one keep_together paragraph; register SVG replacement if supplied."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt

    p = doc.add_paragraph()
    disable_autospace(p)
    pf = p.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf.space_before = Pt(2.0)
    pf.space_after = Pt(3.0)
    pf.line_spacing = 1.05
    pf.keep_together = True

    run_img = p.add_run()
    set_run_font(run_img, 10.5)
    inline_shp = run_img.add_picture(str(img_png), width=Cm(width_cm))
    if svg_key and svg_path and svg_map is not None:
        tag = f"SVG:{svg_key}"
        inline_shp._inline.docPr.set("descr", tag)
        svg_map[tag] = {
            "svg_path": str(Path(svg_path).resolve()),
            "width_cm": width_cm,
            "alt": re.sub(r"[§⟦⟧_{}^]", "", caption),
        }

    run_brk = p.add_run()
    set_run_font(run_brk, 10.5)
    run_brk.add_break()
    add_formatted_runs(p, caption, 10.5, SONG, False, TIMES)
    return p


def add_page_number_footer(sec: Any) -> None:
    """Insert centered clean PAGE field in footer."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    p = sec.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for fld_type in ("begin", "instr", "separate", "end"):
        r = p.add_run()
        set_run_font(r, 10.5)
        if fld_type == "instr":
            instr = OxmlElement("w:instrText")
            instr.set(qn("xml:space"), "preserve")
            instr.text = " PAGE "
            r._r.append(instr)
        else:
            fc = OxmlElement("w:fldChar")
            fc.set(qn("w:fldCharType"), fld_type)
            r._r.append(fc)


def _winword_pids() -> set[int]:
    if os.name != "nt":
        return set()
    res = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq WINWORD.EXE", "/FO", "CSV", "/NH"],
        capture_output=True, text=True, errors="replace",
    )
    pids: set[int] = set()
    for line in res.stdout.splitlines():
        parts = [p.strip().strip('"') for p in line.split(",")]
        if len(parts) >= 2 and "WINWORD.EXE" in parts[0].upper() and parts[1].isdigit():
            pids.add(int(parts[1]))
    return pids


def _com_svg_worker(docx_path: str, spec_json: str, pid_file: str) -> None:
    import pythoncom  # type: ignore
    import win32com.client  # type: ignore

    spec = json.loads(Path(spec_json).read_text(encoding="utf-8"))
    svg_map = spec["svg_map"]

    pythoncom.CoInitialize()
    word = None
    doc = None
    before_pids = _winword_pids()
    try:
        word = win32com.client.DispatchEx("Word.Application")
        new_pids = sorted(_winword_pids() - before_pids)
        if pid_file:
            Path(pid_file).write_text(",".join(str(p) for p in new_pids), encoding="utf-8")
        word.Visible = False
        word.DisplayAlerts = 0
        try:
            word.AutomationSecurity = 3
        except Exception:
            pass
        doc = word.Documents.Open(
            str(Path(docx_path).resolve()),
            ReadOnly=False, AddToRecentFiles=False, ConfirmConversions=False, Visible=False,
        )
        replaced = 0
        for idx in range(doc.InlineShapes.Count, 0, -1):
            shp = doc.InlineShapes(idx)
            descr = getattr(shp, "AlternativeText", "") or ""
            if descr in svg_map:
                info = svg_map[descr]
                width_pt = float(info["width_cm"]) * 72.0 / 2.54
                rng = shp.Range.Duplicate
                rng.Collapse(1)
                shp.Delete()
                new_shp = doc.InlineShapes.AddPicture(
                    FileName=str(Path(info["svg_path"]).resolve()),
                    LinkToFile=False, SaveWithDocument=True, Range=rng,
                )
                new_shp.LockAspectRatio = -1
                new_shp.Width = width_pt
                new_shp.AlternativeText = info.get("alt", descr)
                replaced += 1
        doc.Save()
        print(f"[SVG-EMBED] replaced={replaced}")
    finally:
        if doc is not None:
            try:
                doc.Close(0)
            except Exception:
                pass
        if word is not None:
            try:
                word.Quit(0)
            except Exception:
                pass
        pythoncom.CoUninitialize()


def embed_svgs_via_word_com(
    docx_path: str | Path,
    svg_map: dict[str, dict[str, Any]],
    title: str = "",
    author: str | None = None,
    blind: bool = False,
    timeout: int = 60,
) -> None:
    """Replace placeholder PNGs tagged SVG:<key> with native vector SVGs via Word COM."""
    if not svg_map:
        return
    docx_abs = Path(docx_path).resolve()
    fd1, spec_name = tempfile.mkstemp(prefix="svg_spec_", suffix=".json")
    os.close(fd1)
    fd2, pid_name = tempfile.mkstemp(prefix="wcom_svg_", suffix=".txt")
    os.close(fd2)
    spec_path, pid_file = Path(spec_name), Path(pid_name)
    try:
        spec_path.write_text(json.dumps({"svg_map": svg_map}, ensure_ascii=False), encoding="utf-8")
        cmd = [
            sys.executable, "-B", str(Path(__file__).resolve()),
            "--_svg-worker", str(docx_abs), str(spec_path), str(pid_file),
        ]
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace"
        )
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            proc.kill()
            proc.communicate()
            if pid_file.is_file() and os.name == "nt":
                raw = pid_file.read_text(encoding="utf-8").strip()
                for pid in [int(x) for x in raw.split(",") if x.strip().isdigit()]:
                    subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
            raise TimeoutError(f"Word COM SVG embed exceeded {timeout}s") from exc
        if proc.returncode != 0:
            raise RuntimeError(f"Word COM SVG embed failed: {err.strip() or out.strip()}")
        clean_docx_metadata(docx_abs, title=title, author=author, blind=blind)
    finally:
        spec_path.unlink(missing_ok=True)
        pid_file.unlink(missing_ok=True)


def finalize_docx(
    doc: Any,
    out_docx: str | Path,
    title: str = "",
    author: str | None = None,
    blind: bool = False,
    svg_map: dict[str, dict[str, Any]] | None = None,
) -> Path:
    """Save DOCX, embed vector SVGs if mapped, and scrub all generator metadata."""
    out_path = Path(out_docx).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    effective_author = "" if blind else (default_author() if author is None else author)
    cp = doc.core_properties
    cp.title = "" if blind else title
    cp.author = effective_author
    cp.last_modified_by = effective_author
    cp.subject = ""
    cp.comments = ""
    cp.keywords = ""
    cp.category = ""
    cp.revision = 1
    now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
    cp.created = now_dt
    cp.modified = now_dt
    doc.save(str(out_path))
    clean_docx_metadata(out_path, title=title, author=effective_author, blind=blind)
    if svg_map:
        embed_svgs_via_word_com(out_path, svg_map, title=title, author=effective_author, blind=blind)
    return out_path


def _check_omml_delimiters(dxml: str) -> list[str]:
    """Detect unbalanced parentheses inside <m:sSub>/<m:sSup>/<m:sSubSup> bases or broken <m:d> nodes."""
    from lxml import etree

    issues: list[str] = []
    try:
        root = etree.fromstring(dxml.encode("utf-8"))
    except Exception:
        return ["failed to parse word/document.xml for OMML check"]

    for d_el in root.findall(f".//{{{OMML_NS}}}d"):
        if d_el.find(f"{{{OMML_NS}}}e") is None:
            issues.append("OMML <m:d> missing <m:e> content element")

    script_tags = (f"{{{OMML_NS}}}sSub", f"{{{OMML_NS}}}sSup", f"{{{OMML_NS}}}sSubSup")
    for s_tag in script_tags:
        for s_el in root.findall(f".//{s_tag}"):
            base = s_el.find(f"{{{OMML_NS}}}e")
            if base is None:
                continue
            b_txt = "".join(mt.text or "" for mt in base.findall(f".//{{{OMML_NS}}}t"))
            if b_txt.count("(") != b_txt.count(")") or b_txt.count("[") != b_txt.count("]"):
                issues.append(f"OMML unbalanced delimiter in script base: {b_txt[:40]!r}")
    return issues


def audit_docx(
    docx_path: str | Path,
    blind: bool = False,
    forbidden_terms: list[str] | None = None,
) -> dict[str, Any]:
    """Audit DOCX for special Unicode spaces (<w:t>/<m:t>), OMML delimiters, auto-numbering, and traces."""
    from docx import Document
    from lxml import etree

    abs_path = Path(docx_path).resolve()
    trace = scan_file_traces(abs_path)
    doc = Document(str(abs_path))
    all_text = "\n".join(
        [p.text for p in doc.paragraphs] + [c.text for t in doc.tables for r in t.rows for c in r.cells]
    )
    u3000 = all_text.count("\u3000")
    box = all_text.count("\u25a1")

    wt_special: dict[str, int] = {}
    mt_special: dict[str, int] = {}
    omml_delim_issues: list[str] = []
    dxml = ""
    sxml = ""
    svgs: list[str] = []
    with zipfile.ZipFile(abs_path, "r") as zf:
        xml_parts = [
            n
            for n in zf.namelist()
            if n == "word/document.xml"
            or (n.startswith("word/header") and n.endswith(".xml"))
            or (n.startswith("word/footer") and n.endswith(".xml"))
            or n in ("word/comments.xml", "word/footnotes.xml", "word/endnotes.xml")
        ]
        for part in xml_parts:
            pxml = zf.read(part).decode("utf-8", "replace")
            if part == "word/document.xml":
                dxml = pxml
                omml_delim_issues = _check_omml_delimiters(pxml)
            try:
                proot = etree.fromstring(pxml.encode("utf-8"))
                for wt in proot.findall(f".//{{{W_NS}}}t"):
                    if wt.text:
                        for ch in SPECIAL_SPACE_RE.findall(wt.text):
                            cp = f"U+{ord(ch):04X}"
                            wt_special[cp] = wt_special.get(cp, 0) + 1
                for mt in proot.findall(f".//{{{OMML_NS}}}t"):
                    if mt.text:
                        for ch in SPECIAL_SPACE_RE.findall(mt.text):
                            cp = f"U+{ord(ch):04X}"
                            mt_special[cp] = mt_special.get(cp, 0) + 1
            except Exception:
                pass
        sxml = zf.read("word/settings.xml").decode("utf-8", "replace") if "word/settings.xml" in zf.namelist() else ""
        svgs = [n for n in zf.namelist() if n.startswith("word/media/") and n.endswith(".svg")]

    has_numpr = "<w:numPr" in dxml
    has_rev = bool(re.search(r"<w:(?:ins|del)\b", dxml)) or ("trackRevisions" in sxml)
    omath_count = dxml.count("<m:oMath")

    issues: list[str] = []
    if not trace["ok"]:
        issues.append(f"metadata trace hits: {trace['hits']}")
    if u3000 > 0:
        issues.append(f"full-width space (U+3000) count={u3000}")
    if wt_special:
        issues.append(f"special Unicode spaces in <w:t>: {wt_special}")
    if mt_special:
        issues.append(f"special Unicode spaces in <m:t>: {mt_special}")
    if omml_delim_issues:
        issues.extend(omml_delim_issues[:10])
    if box > 0:
        issues.append(f"box glyph (U+25A1) count={box}")
    if has_numpr:
        issues.append("Word auto-numbering <w:numPr> detected")
    if has_rev:
        issues.append("Tracked changes/revisions detected")
    if blind:
        core_xml = trace.get("core_xml", "")
        check_terms = list(forbidden_terms or [])
        env_author = default_author()
        if env_author:
            check_terms.append(env_author)
        leaked = [t for t in check_terms if t and t.lower() in core_xml.lower()]
        if leaked:
            issues.append(f"Blind DOCX core.xml leaks author identity token(s): {leaked}")

    return {
        "ok": len(issues) == 0,
        "file": str(abs_path),
        "paragraphs": len(doc.paragraphs),
        "tables": len(doc.tables),
        "inline_shapes": len(doc.inline_shapes),
        "embedded_svgs": len(svgs),
        "omath_count": omath_count,
        "u3000_count": u3000,
        "wt_special_spaces": wt_special,
        "mt_special_spaces": mt_special,
        "omml_delimiter_issues": omml_delim_issues,
        "box_count": box,
        "has_numpr": has_numpr,
        "has_revisions": has_rev,
        "trace_hits": trace["hits"],
        "issues": issues,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="DOCX engine helper & auditor.")
    parser.add_argument("--_svg-worker", nargs=3, metavar=("DOCX", "SPECJSON", "PIDFILE"))
    parser.add_argument("audit_target", nargs="?", help="DOCX file to audit.")
    parser.add_argument("--blind", action="store_true")
    parser.add_argument("--forbidden-term", action="append", default=[], help="Extra blind-review leak term to check.")
    args = parser.parse_args()

    if args._svg_worker:
        _com_svg_worker(args._svg_worker[0], args._svg_worker[1], args._svg_worker[2])
        return 0
    if args.audit_target:
        rep = audit_docx(args.audit_target, blind=args.blind, forbidden_terms=args.forbidden_term)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep["ok"] else 1
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
