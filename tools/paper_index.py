#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Local, incremental document index (SQLite). Processes never share live PyMuPDF handles."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

os.environ.setdefault("OMP_THREAD_LIMIT", "1")

ROOT = Path(os.getenv("ACADEMIC_WRITING_ROOT") or Path(__file__).resolve().parent.parent).resolve()
CACHE_DIR = Path(os.getenv("ACADEMIC_CACHE_DIR") or (ROOT / ".cache" / "academic-writing")).resolve()
DB = CACHE_DIR / "pages.sqlite3"
LANG = Path(os.getenv("TESSDATA_PREFIX") or (ROOT / "tools" / "tessdata")).resolve()
VERSION = 3
SUPPORTED_EXTS = {".pdf", ".txt", ".md"}


def fingerprint(p: Path) -> str:
    s = p.stat()
    return f"{s.st_size}:{s.st_mtime_ns}:{s.st_ctime_ns}:{VERSION}"


def connect(db: Path = DB) -> sqlite3.Connection:
    db.parent.mkdir(parents=True, exist_ok=True)
    cx = sqlite3.connect(db, timeout=25)
    cx.executescript(
        """
        CREATE TABLE IF NOT EXISTS docs(path TEXT PRIMARY KEY, stamp TEXT, sha TEXT, total INTEGER);
        CREATE TABLE IF NOT EXISTS pages(path TEXT, page INTEGER, source TEXT, body TEXT,
            PRIMARY KEY(path, page)) WITHOUT ROWID;
        """
    )
    return cx


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def extract(path: Path, numbers: list[int], use_ocr: bool, ocr_lang: str = "chi_sim+eng", tessdata: Path | None = None):
    p = Path(path)
    if p.suffix.lower() in {".txt", ".md"}:
        content = p.read_text(encoding="utf-8", errors="replace").strip()
        mode = "text" if content else "blank"
        return [(str(p), 1, mode, content)]

    import fitz  # Optional PyMuPDF

    fitz.TOOLS.mupdf_display_errors(False)
    fitz.TOOLS.mupdf_display_warnings(False)
    rows = []
    tess_dir = tessdata or LANG
    tess_available = tess_dir.is_dir() and any(tess_dir.glob("*.traineddata"))
    with fitz.open(p) as doc:
        for n in numbers:
            try:
                page = doc[n - 1]
                content = page.get_text(sort=True).strip()
                mode = "text" if content else "missing"
                lang = ocr_lang
                if lang == "auto":
                    lang = "chi_sim+eng" if _has_cjk(content) else "eng"
                if use_ocr and tess_available and (not content or (len(content) < 60 and page.get_images())):
                    low = page.get_pixmap(matrix=fitz.Matrix(0.25, 0.25), colorspace=fitz.csGRAY)
                    if low.is_unicolor and not content:
                        mode = "blank"
                    elif not low.is_unicolor:
                        dpi = max(72, min(175, int(2100 * 72 / max(page.rect.width, page.rect.height))))
                        tp = page.get_textpage_ocr(language=lang, dpi=dpi, full=True, tessdata=str(tess_dir))
                        text = page.get_text(textpage=tp, sort=True).strip()
                        if len(text) > len(content):
                            content, mode = text, "ocr"
                        elif not content:
                            mode = "unreadable"
                rows.append((str(p), n, mode, content))
            except Exception as err:
                rows.append((str(p), n, "error", str(err)))
    return rows


def _doc_page_count(p: Path) -> int:
    if p.suffix.lower() in {".txt", ".md"}:
        return 1
    import fitz

    with fitz.open(p) as doc:
        if doc.needs_pass:
            raise ValueError("Encrypted PDF")
        return len(doc)


def refresh(
    cx: sqlite3.Connection,
    paths: list[Path],
    use_ocr: bool = True,
    workers: int = 4,
    force: bool = False,
    quiet: bool = False,
    ocr_lang: str = "chi_sim+eng",
    tessdata: Path | None = None,
) -> tuple[int, list[str]]:
    jobs = []
    notes: list[str] = []
    changed = 0
    for p in paths:
        key = str(p)
        stamp = fingerprint(p)
        saved = cx.execute("SELECT stamp,sha,total FROM docs WHERE path=?", (key,)).fetchone()
        if not saved or saved[0] != stamp or force:
            try:
                count = _doc_page_count(p)
                with p.open("rb") as fp:
                    digest = hashlib.file_digest(fp, "sha256").hexdigest()
                if fingerprint(p) != stamp:
                    raise ValueError("File changed during indexing; retry later")
                with cx:
                    if force or not saved or saved[1] != digest:
                        cx.execute("DELETE FROM pages WHERE path=?", (key,))
                    cx.execute("INSERT OR REPLACE INTO docs VALUES (?,?,?,?)", (key, stamp, digest, count))
            except Exception as exc:
                notes.append(f"{key}: {exc}")
                continue
        else:
            count = saved[2]
        have = {
            n
            for n, kind in cx.execute("SELECT page,source FROM pages WHERE path=?", (key,))
            if kind != "error" and not (use_ocr and kind == "missing")
        }
        todo = [n for n in range(1, count + 1) if n not in have]
        if todo:
            changed += 1
            for i in range(0, len(todo), 6):
                jobs.append((p, todo[i : i + 6], stamp))
    if not jobs:
        return 0, notes

    def save(rows, job):
        if fingerprint(job[0]) != job[2]:
            notes.append(f"{job[0]} changed during indexing")
            return
        with cx:
            cx.executemany("INSERT OR REPLACE INTO pages VALUES(?,?,?,?)", rows)
        for p, n, mode, body in rows:
            if mode == "error":
                notes.append(f"{p} p.{n}: {body}")

    if workers <= 1 or len(jobs) == 1:
        for job in jobs:
            save(extract(job[0], job[1], use_ocr, ocr_lang=ocr_lang, tessdata=tessdata), job)
    else:
        with ProcessPoolExecutor(max_workers=min(workers, len(jobs))) as pool:
            work = {
                pool.submit(extract, p, ns, use_ocr, ocr_lang, tessdata): (p, ns, stamp)
                for p, ns, stamp in jobs
            }
            for j, f in enumerate(as_completed(work), 1):
                job = work[f]
                try:
                    save(f.result(), job)
                except Exception as exc:
                    notes.append(f"{job[0]}: {exc}")
                if not quiet and (j % 10 == 0 or j == len(work)):
                    print(f"Index {j}/{len(work)}", file=sys.stderr, flush=True)
    return changed, notes


def read_pages(cx: sqlite3.Connection, p: Path):
    data = cx.execute("SELECT stamp FROM docs WHERE path=?", (str(p),)).fetchone()
    if data and data[0] == fingerprint(p):
        yield from cx.execute("SELECT page,source,body FROM pages WHERE path=? ORDER BY page", (str(p),))


if __name__ == "__main__":
    from argparse import Namespace
    from paper_search import collect_documents

    entries, notes = collect_documents(Namespace(library="all", folder=[], config=None, include_text=False))
    cx = connect()
    changed, issues = refresh(cx, [p for _, _, p in entries], workers=4)
    print(changed, notes + issues, cx.execute("SELECT source,count(*) FROM pages GROUP BY source").fetchall())
    cx.close()
    raise SystemExit(int(bool(issues or notes)))
