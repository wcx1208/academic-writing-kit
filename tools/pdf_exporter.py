#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cross-platform PDF exporter, page renderer, contact-sheet builder, and layout auditor."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from meta_scrubber import clean_pdf_metadata, default_author, scan_file_traces

SOFFICE_CANDIDATES = (
    os.getenv("ACADEMIC_SOFFICE", ""),
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    "/usr/bin/soffice",
    "/usr/bin/libreoffice",
)

LINE_START_BANNED_RE = re.compile(r"^[，。；：、！？）》」』”’\.…—]")
SPECIAL_SPACE_RE = re.compile(r"[\u3000\u2000-\u200f\u202f\u205f\u00a0\ufeff]")


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _winword_pids() -> set[int]:
    if os.name != "nt":
        return set()
    res = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq WINWORD.EXE", "/FO", "CSV", "/NH"],
        capture_output=True, text=True, errors="replace",
    )
    pids: set[int] = set()
    for line in res.stdout.splitlines():
        line = line.strip()
        if not line or "WINWORD.EXE" not in line.upper():
            continue
        parts = [p.strip().strip('"') for p in line.split(",")]
        if len(parts) >= 2 and parts[1].isdigit():
            pids.add(int(parts[1]))
    return pids


def _kill_pids(pids: set[int] | list[int]) -> None:
    if os.name != "nt":
        return
    for pid in pids:
        subprocess.run(
            ["taskkill", "/F", "/PID", str(pid)],
            capture_output=True, text=True, errors="replace",
        )


def _check_target_writable(pdf_path: Path) -> None:
    if pdf_path.exists():
        try:
            with open(pdf_path, "r+b"):
                pass
        except PermissionError as exc:
            raise PermissionError(f"Target PDF is locked by another program: {pdf_path}") from exc


def _read_docx_core_meta(docx_path: Path) -> dict[str, str]:
    import zipfile
    from xml.etree import ElementTree as ET

    meta = {"title": "", "author": ""}
    try:
        with zipfile.ZipFile(docx_path, "r") as zf:
            if "docProps/core.xml" not in zf.namelist():
                return meta
            root = ET.fromstring(zf.read("docProps/core.xml"))
        ns = {"dc": "http://purl.org/dc/elements/1.1/"}
        t_el = root.find("dc:title", ns)
        a_el = root.find("dc:creator", ns)
        meta["title"] = (t_el.text or "").strip() if t_el is not None else ""
        meta["author"] = (a_el.text or "").strip() if a_el is not None else ""
    except Exception:
        pass
    return meta


def _apply_word_builtin_props(doc: Any, meta: dict[str, str], clear_all: bool = False) -> None:
    prop_map = {
        "Title": "" if clear_all else meta.get("title", ""),
        "Author": "" if clear_all else meta.get("author", ""),
        "Last Author": "",
        "Subject": "",
        "Keywords": "",
        "Comments": "",
        "Category": "",
        "Company": "",
        "Manager": "",
    }
    for key, val in prop_map.items():
        try:
            doc.BuiltInDocumentProperties(key).Value = val
        except Exception:
            pass


def _com_worker(docx_path: str, tmp_pdf: str, pid_file: str, include_doc_props: bool = True) -> None:
    import pythoncom  # type: ignore
    import win32com.client  # type: ignore

    meta = _read_docx_core_meta(Path(docx_path))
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
            ReadOnly=True, AddToRecentFiles=False, ConfirmConversions=False, Visible=False,
        )
        _apply_word_builtin_props(doc, meta, clear_all=not include_doc_props)
        doc.ExportAsFixedFormat(
            OutputFileName=str(Path(tmp_pdf).resolve()),
            ExportFormat=17,
            OpenAfterExport=False,
            OptimizeFor=0,
            CreateBookmarks=1,
            DocStructureTags=True,
            BitmapMissingFonts=False,
            UseISO19005_1=False,
            IncludeDocProps=bool(include_doc_props),
        )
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


def _export_via_word_com(
    docx_path: Path, tmp_pdf: Path, timeout: int = 45, include_doc_props: bool = True
) -> None:
    if os.name != "nt":
        raise RuntimeError("Word COM export is only available on Windows.")
    fd, pid_name = tempfile.mkstemp(prefix="wcom_pid_", suffix=".txt")
    os.close(fd)
    pid_file = Path(pid_name)
    try:
        cmd = [
            sys.executable, "-B", str(Path(__file__).resolve()),
            "--_com-worker", str(docx_path.resolve()), str(tmp_pdf.resolve()),
            str(pid_file), "1" if include_doc_props else "0",
        ]
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace"
        )
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            proc.kill()
            proc.communicate()
            if pid_file.is_file():
                raw = pid_file.read_text(encoding="utf-8").strip()
                new_pids = [int(x) for x in raw.split(",") if x.strip().isdigit()]
                if new_pids:
                    _kill_pids(new_pids)
            raise TimeoutError(f"Word COM export exceeded {timeout}s and was terminated") from exc
        if proc.returncode != 0:
            if pid_file.is_file():
                raw = pid_file.read_text(encoding="utf-8").strip()
                new_pids = {int(x) for x in raw.split(",") if x.strip().isdigit()}
                still_alive = new_pids & _winword_pids()
                if still_alive:
                    _kill_pids(still_alive)
            raise RuntimeError(f"Word COM failed ({proc.returncode}): {err.strip() or out.strip()}")
    finally:
        pid_file.unlink(missing_ok=True)


def _find_soffice() -> str:
    for cand in SOFFICE_CANDIDATES:
        if cand and Path(cand).is_file():
            return str(cand)
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    raise FileNotFoundError("LibreOffice soffice binary not found. Set ACADEMIC_SOFFICE or install LibreOffice.")


def _export_via_libreoffice(docx_path: Path, tmp_pdf: Path, timeout: int = 60) -> None:
    soffice = _find_soffice()
    with tempfile.TemporaryDirectory(prefix="lo_pdf_") as tmpdir:
        profile_dir = Path(tmpdir) / "profile"
        out_dir = Path(tmpdir) / "out"
        profile_dir.mkdir(parents=True, exist_ok=True)
        out_dir.mkdir(parents=True, exist_ok=True)
        cmd = [
            soffice, "--headless", "--norestore", "--nolockcheck", "--nodefault",
            f"-env:UserInstallation={profile_dir.as_uri()}",
            "--convert-to", "pdf", "--outdir", str(out_dir), str(docx_path.resolve()),
        ]
        res = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout
        )
        if res.returncode != 0:
            raise RuntimeError(f"LibreOffice export failed: {res.stderr.strip() or res.stdout.strip()}")
        gen_pdf = out_dir / f"{docx_path.stem}.pdf"
        if not gen_pdf.is_file():
            pdfs = list(out_dir.glob("*.pdf"))
            if not pdfs:
                raise FileNotFoundError(f"LibreOffice produced no PDF: {res.stdout}")
            gen_pdf = pdfs[0]
        shutil.copy2(gen_pdf, tmp_pdf)


def _atomic_place(src_tmp_pdf: Path, dst_pdf: Path) -> None:
    dst_pdf.parent.mkdir(parents=True, exist_ok=True)
    fd, stage_name = tempfile.mkstemp(prefix=".tmp_pdf_", suffix=".pdf", dir=str(dst_pdf.parent))
    os.close(fd)
    stage_path = Path(stage_name)
    try:
        shutil.copy2(src_tmp_pdf, stage_path)
        os.replace(stage_path, dst_pdf)
    finally:
        stage_path.unlink(missing_ok=True)


def export_docx_to_pdf(
    docx_path: str | Path,
    pdf_path: str | Path | None = None,
    engine: str = "auto",
    timeout: int = 45,
    include_doc_props: bool = True,
    author: str | None = None,
) -> tuple[Path, str, int]:
    """Export DOCX to vector PDF (Word COM on Windows, LibreOffice fallback) and scrub metadata."""
    import fitz

    docx_abs = Path(docx_path).resolve()
    if not docx_abs.is_file():
        raise FileNotFoundError(f"DOCX not found: {docx_abs}")
    pdf_abs = Path(pdf_path).resolve() if pdf_path else docx_abs.with_suffix(".pdf")
    _check_target_writable(pdf_abs)

    core_meta = _read_docx_core_meta(docx_abs)
    effective_author = default_author() if author is None else author

    with tempfile.TemporaryDirectory(prefix="pdf_export_") as tmpdir:
        tmp_pdf = Path(tmpdir) / "out.pdf"
        used_engine = ""
        word_err: Exception | None = None

        if engine in ("auto", "word") and os.name == "nt":
            t0 = time.time()
            try:
                _export_via_word_com(docx_abs, tmp_pdf, timeout=timeout, include_doc_props=include_doc_props)
                used_engine = f"word-com ({time.time() - t0:.1f}s)"
            except Exception as exc:
                word_err = exc
                if engine == "word":
                    raise

        if not used_engine and engine in ("auto", "libreoffice"):
            t0 = time.time()
            try:
                _export_via_libreoffice(docx_abs, tmp_pdf, timeout=max(timeout, 60))
                used_engine = f"libreoffice ({time.time() - t0:.1f}s)"
                if word_err is not None:
                    print(f"[INFO] Word COM fallback to LibreOffice: {word_err}")
            except Exception as lo_exc:
                raise RuntimeError(f"PDF export failed (word={word_err}, libreoffice={lo_exc})") from lo_exc

        if not tmp_pdf.is_file() or tmp_pdf.stat().st_size == 0:
            raise RuntimeError("Exported PDF is empty.")

        trace = scan_file_traces(tmp_pdf)
        if not trace["ok"] or not include_doc_props:
            clean_pdf_metadata(
                tmp_pdf,
                title=core_meta.get("title", ""),
                author=core_meta.get("author", "") or effective_author,
                blind=not include_doc_props,
            )

        with fitz.open(str(tmp_pdf)) as doc:
            pages = doc.page_count
        if pages < 1:
            raise RuntimeError("Exported PDF has 0 pages.")

        _atomic_place(tmp_pdf, pdf_abs)
        return pdf_abs, used_engine, pages


def _load_pil_font(size: int) -> Any:
    from PIL import ImageFont

    for cand in (
        Path(r"C:\Windows\Fonts\msyh.ttc"),
        Path(r"C:\Windows\Fonts\segoeui.ttf"),
        Path(r"C:\Windows\Fonts\arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/System/Library/Fonts/Helvetica.ttc"),
    ):
        if cand.is_file():
            try:
                return ImageFont.truetype(str(cand), size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def build_contact_sheet(image_paths: list[Path], out_path: Path, cols: int = 3) -> Path:
    """Assemble page PNGs into a grid contact sheet with page labels."""
    from PIL import Image, ImageDraw

    if not image_paths:
        raise ValueError("No page images provided for contact sheet.")

    thumb_w = 560
    header_h = 34
    pad = 18
    thumbs: list[tuple[int, Any]] = []
    max_h = 0

    for idx, img_path in enumerate(image_paths, start=1):
        with Image.open(img_path) as im:
            rgb = im.convert("RGB")
            ratio = thumb_w / rgb.width
            th = max(1, int(round(rgb.height * ratio)))
            thumbs.append((idx, rgb.resize((thumb_w, th), Image.Resampling.LANCZOS)))
            max_h = max(max_h, th)

    rows = math.ceil(len(thumbs) / cols)
    canvas_w = pad + cols * (thumb_w + pad)
    canvas_h = pad + rows * (header_h + max_h + pad)
    sheet = Image.new("RGB", (canvas_w, canvas_h), (244, 246, 249))
    draw = ImageDraw.Draw(sheet)
    font = _load_pil_font(18)

    for pos, (pg_num, img) in enumerate(thumbs):
        r = pos // cols
        c = pos % cols
        x = pad + c * (thumb_w + pad)
        y = pad + r * (header_h + max_h + pad)
        draw.rectangle([x, y, x + thumb_w, y + header_h], fill=(24, 51, 104))
        draw.text((x + 10, y + 5), f"Page {pg_num}", fill=(255, 255, 255), font=font)
        sheet.paste(img, (x, y + header_h))
        draw.rectangle([x, y, x + thumb_w, y + header_h + img.height], outline=(190, 200, 212), width=2)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")
    return out_path


def render_pdf_pages(
    pdf_path: str | Path,
    out_dir: str | Path,
    dpi: int = 120,
    make_grid: bool = True,
    cols: int = 3,
) -> dict[str, Any]:
    """Render each PDF page to PNG and optionally generate contact_sheet.png."""
    import fitz

    pdf_abs = Path(pdf_path).resolve()
    out_abs = Path(out_dir).resolve()
    out_abs.mkdir(parents=True, exist_ok=True)

    zoom = dpi / 72.0
    mat = fitz.Matrix(zoom, zoom)
    png_paths: list[Path] = []
    with fitz.open(str(pdf_abs)) as doc:
        for i, page in enumerate(doc, start=1):
            pix = page.get_pixmap(matrix=mat, alpha=False)
            p = out_abs / f"page_{i:03d}.png"
            pix.save(str(p))
            png_paths.append(p)

    grid_path = None
    if make_grid and png_paths:
        grid_path = build_contact_sheet(png_paths, out_abs / "contact_sheet.png", cols=cols)

    return {
        "pdf": str(pdf_abs),
        "out_dir": str(out_abs),
        "pages": len(png_paths),
        "pngs": [str(p) for p in png_paths],
        "contact_sheet": str(grid_path) if grid_path else None,
    }


def audit_pdf_layout(
    pdf_path: str | Path,
    bottom_margin_cm: float = 2.54,
    max_nonlast_gap_cm: float = 2.5,
    max_last_gap_cm: float = 4.5,
    blind: bool = False,
) -> dict[str, Any]:
    """Audit PDF pages for bottom whitespace, line-start punctuation, missing glyph boxes, and metadata traces."""
    import fitz

    pdf_abs = Path(pdf_path).resolve()
    trace_info = scan_file_traces(pdf_abs)

    with fitz.open(str(pdf_abs)) as pdf:
        n_pg = pdf.page_count
        meta = pdf.metadata or {}
        toc = pdf.get_toc()
        xmp = pdf.get_xml_metadata() or ""
        fonts = sorted({f[3] for pg in pdf for f in pg.get_fonts()})

        page_gaps_cm: list[float] = []
        big_gaps: list[dict[str, Any]] = []
        line_start_punct: list[dict[str, Any]] = []
        glyph_boxes: list[dict[str, Any]] = []
        u3000_pages: list[int] = []
        special_space_pages: list[dict[str, Any]] = []

        for pi, pg in enumerate(pdf):
            pg_h_pt = float(pg.rect.height)
            usable_bottom_pt = pg_h_pt - (bottom_margin_cm * 72.0 / 2.54)
            max_y = 0.0
            pg_text = pg.get_text()
            if "\u3000" in pg_text:
                u3000_pages.append(pi + 1)
            sp_hits: dict[str, int] = {}
            for ch in SPECIAL_SPACE_RE.findall(pg_text):
                cp = f"U+{ord(ch):04X}"
                sp_hits[cp] = sp_hits.get(cp, 0) + 1
            if sp_hits:
                special_space_pages.append({"page": pi + 1, "spaces": sp_hits})
            if "\u25a1" in pg_text:
                glyph_boxes.append({"page": pi + 1, "count": pg_text.count("\u25a1")})

            for block in pg.get_text("dict").get("blocks", []):
                if block.get("type") == 0:
                    for ln in block.get("lines", []):
                        txt = "".join(sp.get("text", "") for sp in ln.get("spans", [])).strip()
                        if not txt:
                            continue
                        if ln["bbox"][1] < usable_bottom_pt + 12.0:
                            max_y = max(max_y, float(ln["bbox"][3]))
                        if LINE_START_BANNED_RE.match(txt) and not txt.startswith("——"):
                            line_start_punct.append({"page": pi + 1, "sample": txt[:24]})
                elif block.get("type") == 1:
                    max_y = max(max_y, float(block["bbox"][3]))

            gap_cm = (
                round((usable_bottom_pt - max_y) * 2.54 / 72.0, 2)
                if max_y > 0
                else round(pg_h_pt * 2.54 / 72.0, 2)
            )
            page_gaps_cm.append(gap_cm)
            limit = max_last_gap_cm if pi == n_pg - 1 else max_nonlast_gap_cm
            if gap_cm > limit:
                big_gaps.append({"page": pi + 1, "gap_cm": gap_cm, "limit_cm": limit})

    blind_issues: list[str] = []
    if blind:
        for k in ("title", "author", "subject", "keywords"):
            if meta.get(k):
                blind_issues.append(f"non-empty metadata {k}={meta.get(k)}")
        if xmp.strip():
            blind_issues.append("non-empty XMP stream")

    issues: list[str] = []
    if not trace_info["ok"]:
        issues.append(f"metadata trace hits: {trace_info['hits']}")
    if big_gaps:
        issues.append(f"excessive bottom whitespace: {big_gaps}")
    if line_start_punct:
        issues.append(f"line-start punctuation hits: {len(line_start_punct)}")
    if glyph_boxes:
        issues.append(f"missing glyph boxes (U+25A1): {glyph_boxes}")
    if u3000_pages:
        issues.append(f"full-width space (U+3000) on pages: {u3000_pages}")
    if special_space_pages:
        issues.append(f"special Unicode spaces on pages: {special_space_pages}")
    if blind_issues:
        issues.extend(blind_issues)

    return {
        "ok": len(issues) == 0,
        "file": str(pdf_abs),
        "pages": n_pg,
        "toc_count": len(toc),
        "fonts": fonts,
        "page_gaps_cm": page_gaps_cm,
        "big_gaps": big_gaps,
        "line_start_punct": line_start_punct,
        "glyph_boxes": glyph_boxes,
        "u3000_pages": u3000_pages,
        "special_space_pages": special_space_pages,
        "trace_hits": trace_info["hits"],
        "producer_notices": trace_info.get("producer_notices", []),
        "metadata": meta,
        "issues": issues,
    }


def main() -> int:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(description="PDF export, render, and layout audit CLI.")
    parser.add_argument("--_com-worker", nargs=4, metavar=("DOCX", "PDF", "PIDFILE", "INCPROPS"))
    sub = parser.add_subparsers(dest="command")

    p_exp = sub.add_parser("export", help="Export DOCX to PDF via Word COM / LibreOffice.")
    p_exp.add_argument("docx", help="Input .docx path.")
    p_exp.add_argument("--out", help="Output .pdf path.")
    p_exp.add_argument("--engine", choices=("auto", "word", "libreoffice"), default="auto")
    p_exp.add_argument("--timeout", type=int, default=45)
    p_exp.add_argument("--author", default=None)
    p_exp.add_argument("--blind", action="store_true")

    p_ren = sub.add_parser("render", help="Render PDF pages and contact_sheet.png.")
    p_ren.add_argument("pdf", help="Input .pdf path.")
    p_ren.add_argument("--out-dir", required=True)
    p_ren.add_argument("--dpi", type=int, default=120)
    p_ren.add_argument("--no-grid", action="store_true")

    p_aud = sub.add_parser("audit", help="Audit PDF layout, whitespace, punctuation, traces.")
    p_aud.add_argument("pdf", help="Input .pdf path.")
    p_aud.add_argument("--blind", action="store_true")
    p_aud.add_argument("--json", dest="json_out")

    args = parser.parse_args()
    if args._com_worker:
        _com_worker(
            args._com_worker[0],
            args._com_worker[1],
            args._com_worker[2],
            include_doc_props=(args._com_worker[3] == "1"),
        )
        return 0

    if args.command == "export":
        out_pdf, eng, pages = export_docx_to_pdf(
            args.docx, pdf_path=args.out, engine=args.engine,
            timeout=args.timeout, include_doc_props=not args.blind, author=args.author,
        )
        print(f"[OK] {out_pdf} | engine={eng} | pages={pages}")
        return 0
    if args.command == "render":
        res = render_pdf_pages(args.pdf, args.out_dir, dpi=args.dpi, make_grid=not args.no_grid)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.command == "audit":
        rep = audit_pdf_layout(args.pdf, blind=args.blind)
        if args.json_out:
            Path(args.json_out).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep["ok"] else 1

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
