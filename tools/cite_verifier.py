#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""BibTeX hallucination verifier (Crossref/OpenAlex/Semantic Scholar/arXiv) and RIS/BibTeX normalizer."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

USER_AGENT = os.getenv(
    "ACADEMIC_USER_AGENT",
    "academic-writing-kit/0.1.0 (https://github.com/wcx1208/academic-writing-kit)",
)
ROOT = Path(os.getenv("ACADEMIC_WRITING_ROOT") or Path(__file__).resolve().parent.parent).resolve()
CACHE_DIR = Path(os.getenv("ACADEMIC_CACHE_DIR") or (ROOT / ".cache" / "academic-writing")).resolve()
DEFAULT_CACHE_PATH = CACHE_DIR / "cite_cache.json"
CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _norm_text(s: str) -> str:
    s = re.sub(r"[{}]", "", s or "")
    s = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", s.lower())
    return " ".join(s.split())


def _title_similarity(a: str, b: str) -> float:
    na, nb = _norm_text(a), _norm_text(b)
    if not na or not nb:
        return 0.0
    return SequenceMatcher(None, na, nb).ratio()


def _first_author_surname(author_field: str) -> str:
    if not author_field:
        return ""
    first_chunk = author_field.split(" and ")[0].strip()
    if not first_chunk:
        return ""
    if CJK_RE.search(first_chunk):
        return re.split(r"[,;，；]", first_chunk, maxsplit=1)[0].strip()
    if "," in first_chunk:
        return first_chunk.split(",", 1)[0].strip().lower()
    parts = [p for p in re.split(r"[\s.]+", first_chunk) if p]
    return parts[-1].lower() if parts else ""


def _load_cache(cache_path: Path) -> dict[str, Any]:
    if cache_path.is_file():
        try:
            return json.loads(cache_path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save_cache(cache_path: Path, data: dict[str, Any]) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _cached_get_json(
    url: str,
    cache: dict[str, Any],
    timeout: int = 12,
    delay: float = 0.25,
    cache_only: bool = False,
) -> dict[str, Any] | None:
    key = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
    if key in cache:
        return cache[key]
    if cache_only:
        return None
    import requests

    time.sleep(delay)
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            cache[key] = data
            return data
    except Exception:
        return None
    return None


def _query_crossref_doi(doi: str, cache: dict[str, Any], cache_only: bool = False) -> dict[str, Any] | None:
    clean_doi = doi.strip().removeprefix("https://doi.org/").removeprefix("http://doi.org/")
    url = f"https://api.crossref.org/works/{urllib.parse.quote(clean_doi)}"
    data = _cached_get_json(url, cache, cache_only=cache_only)
    if not data or "message" not in data:
        return None
    msg = data["message"]
    titles = msg.get("title") or []
    authors = msg.get("author") or []
    year = None
    for k in ("published-print", "published-online", "issued"):
        parts = (msg.get(k) or {}).get("date-parts") or []
        if parts and parts[0]:
            year = str(parts[0][0])
            break
    retracted = any(
        "retract" in str(upd.get("type", "")).lower() for upd in (msg.get("update-to") or [])
    ) or ("retract" in str(msg.get("type", "")).lower())
    return {
        "source": "crossref-doi",
        "doi": msg.get("DOI", clean_doi),
        "title": titles[0] if titles else "",
        "first_author": (authors[0].get("family") or authors[0].get("name") or "").lower() if authors else "",
        "year": year or "",
        "retracted": retracted,
    }


def _query_crossref_title(title: str, cache: dict[str, Any], cache_only: bool = False) -> dict[str, Any] | None:
    url = f"https://api.crossref.org/works?query.bibliographic={urllib.parse.quote(title)}&rows=2"
    data = _cached_get_json(url, cache, cache_only=cache_only)
    items = ((data or {}).get("message") or {}).get("items") or []
    if not items:
        return None
    msg = items[0]
    titles = msg.get("title") or []
    authors = msg.get("author") or []
    year = None
    for k in ("published-print", "published-online", "issued"):
        parts = (msg.get(k) or {}).get("date-parts") or []
        if parts and parts[0]:
            year = str(parts[0][0])
            break
    return {
        "source": "crossref-title",
        "doi": msg.get("DOI", ""),
        "title": titles[0] if titles else "",
        "first_author": (authors[0].get("family") or authors[0].get("name") or "").lower() if authors else "",
        "year": year or "",
        "retracted": any("retract" in str(u.get("type", "")).lower() for u in (msg.get("update-to") or [])),
    }


def _query_openalex(title: str, doi: str, cache: dict[str, Any], cache_only: bool = False) -> dict[str, Any] | None:
    if doi:
        clean = doi.strip().removeprefix("https://doi.org/")
        url = f"https://api.openalex.org/works/https://doi.org/{urllib.parse.quote(clean)}"
        data = _cached_get_json(url, cache, cache_only=cache_only)
        items = [data] if data and data.get("id") else []
    else:
        url = f"https://api.openalex.org/works?search={urllib.parse.quote(title)}&per-page=2"
        data = _cached_get_json(url, cache, cache_only=cache_only)
        items = (data or {}).get("results") or []
    if not items:
        return None
    w = items[0]
    authorships = w.get("authorships") or []
    fa = ""
    if authorships:
        dn = (authorships[0].get("author") or {}).get("display_name") or ""
        fa = dn.split()[-1].lower() if dn else ""
    return {
        "source": "openalex",
        "doi": (w.get("doi") or "").removeprefix("https://doi.org/"),
        "title": w.get("title") or "",
        "first_author": fa,
        "year": str(w.get("publication_year") or ""),
        "retracted": bool(w.get("is_retracted", False)),
    }


def _query_semantic_scholar(title: str, doi: str, cache: dict[str, Any], cache_only: bool = False) -> dict[str, Any] | None:
    fields = "title,year,authors,externalIds"
    if doi:
        clean = doi.strip().removeprefix("https://doi.org/")
        url = f"https://api.semanticscholar.org/graph/v1/paper/DOI:{urllib.parse.quote(clean)}?fields={fields}"
        data = _cached_get_json(url, cache, delay=0.4, cache_only=cache_only)
        items = [data] if data and data.get("title") else []
    else:
        url = f"https://api.semanticscholar.org/graph/v1/paper/search?query={urllib.parse.quote(title)}&limit=2&fields={fields}"
        data = _cached_get_json(url, cache, delay=0.4, cache_only=cache_only)
        items = (data or {}).get("data") or []
    if not items:
        return None
    p = items[0]
    authors = p.get("authors") or []
    fa = ""
    if authors:
        nm = authors[0].get("name") or ""
        fa = nm.split()[-1].lower() if nm else ""
    return {
        "source": "semantic_scholar",
        "doi": (p.get("externalIds") or {}).get("DOI", ""),
        "title": p.get("title") or "",
        "first_author": fa,
        "year": str(p.get("year") or ""),
        "retracted": False,
    }


def _query_arxiv(eprint_or_title: str, is_id: bool, cache: dict[str, Any], cache_only: bool = False) -> dict[str, Any] | None:
    if is_id:
        url = f"https://export.arxiv.org/api/query?id_list={urllib.parse.quote(eprint_or_title)}"
    else:
        url = f"https://export.arxiv.org/api/query?search_query=ti:{urllib.parse.quote(eprint_or_title)}&max_results=1"
    key = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
    xml_txt = cache.get(key)
    if xml_txt is None:
        if cache_only:
            return None
        import requests

        time.sleep(0.35)
        try:
            r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=12)
            if r.status_code != 200:
                return None
            xml_txt = r.text
            cache[key] = xml_txt
        except Exception:
            return None
    try:
        root = ET.fromstring(xml_txt)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        entry = root.find("a:entry", ns)
        if entry is None:
            return None
        title = (entry.findtext("a:title", default="", namespaces=ns) or "").strip()
        pub = (entry.findtext("a:published", default="", namespaces=ns) or "")[:4]
        author_el = entry.find("a:author/a:name", ns)
        fa = author_el.text.split()[-1].lower() if author_el is not None and author_el.text else ""
        return {
            "source": "arxiv",
            "doi": "",
            "title": " ".join(title.split()),
            "first_author": fa,
            "year": pub,
            "retracted": False,
        }
    except Exception:
        return None


def _score_candidate(entry: dict[str, str], cand: dict[str, Any]) -> float:
    t_sim = _title_similarity(entry.get("title", ""), cand.get("title", ""))
    score = 0.65 * t_sim
    ea = _first_author_surname(entry.get("author", ""))
    ca = (cand.get("first_author") or "").lower()
    if ea and ca and (ea in ca or ca in ea):
        score += 0.20
    ey = re.sub(r"\D", "", entry.get("year", ""))[:4]
    cy = re.sub(r"\D", "", cand.get("year", ""))[:4]
    if ey and cy:
        if ey == cy:
            score += 0.15
        elif abs(int(ey) - int(cy)) <= 1:
            score += 0.08
    return round(score, 4)


def _stdlib_parse_bibtex(text: str) -> list[dict[str, str]]:
    """Minimal stdlib BibTeX parser fallback used when bibtexparser is not installed."""
    entries: list[dict[str, str]] = []
    i = 0
    n = len(text)
    while i < n:
        at = text.find("@", i)
        if at == -1:
            break
        brace = text.find("{", at)
        if brace == -1:
            break
        etype = text[at + 1 : brace].strip().lower()
        if not etype or etype in ("comment", "preamble", "string"):
            i = brace + 1
            continue
        depth = 1
        j = brace + 1
        while j < n and depth > 0:
            if text[j] == "{":
                depth += 1
            elif text[j] == "}":
                depth -= 1
            j += 1
        body = text[brace + 1 : j - 1]
        i = j
        comma = body.find(",")
        if comma == -1:
            continue
        key = body[:comma].strip()
        rest = body[comma + 1 :]
        item: dict[str, str] = {"id": key, "entrytype": etype}
        k = 0
        m = len(rest)
        while k < m:
            eq = rest.find("=", k)
            if eq == -1:
                break
            fname = rest[k:eq].strip().strip(",").strip().lower()
            vpos = eq + 1
            while vpos < m and rest[vpos].isspace():
                vpos += 1
            if vpos >= m:
                break
            if rest[vpos] == "{":
                d = 1
                vend = vpos + 1
                while vend < m and d > 0:
                    if rest[vend] == "{":
                        d += 1
                    elif rest[vend] == "}":
                        d -= 1
                    vend += 1
                val = rest[vpos + 1 : vend - 1]
                k = vend
            elif rest[vpos] == '"':
                vend = vpos + 1
                while vend < m and rest[vend] != '"':
                    vend += 1
                val = rest[vpos + 1 : vend]
                k = vend + 1
            else:
                vend = rest.find(",", vpos)
                if vend == -1:
                    vend = m
                val = rest[vpos:vend]
                k = vend + 1
            if fname and re.fullmatch(r"[a-z0-9_-]+", fname):
                item[fname] = " ".join(val.split())
        if item.get("id"):
            entries.append(item)
    return entries


def parse_bibtex_entries(bib_path: Path) -> list[dict[str, str]]:
    """Parse .bib file via bibtexparser (v1/v2) with zero-dependency stdlib fallback."""
    text = bib_path.read_text(encoding="utf-8", errors="replace")
    try:
        import bibtexparser  # type: ignore

        if hasattr(bibtexparser, "loads"):
            db = bibtexparser.loads(text)
            return [{k.lower(): str(v) for k, v in e.items()} for e in db.entries]
        lib = bibtexparser.parse_string(text)
        entries = []
        for block in lib.entries:
            item = {"id": block.key, "entrytype": block.entry_type}
            for f in block.fields:
                item[f.key.lower()] = str(f.value)
            entries.append(item)
        return entries
    except ImportError:
        return _stdlib_parse_bibtex(text)


def verify_bib(
    bib_path: str | Path,
    cache_path: str | Path = DEFAULT_CACHE_PATH,
    online: bool = True,
) -> dict[str, Any]:
    """Verify all entries in a .bib file and return structured report."""
    abs_bib = Path(bib_path).resolve()
    entries = parse_bibtex_entries(abs_bib)
    cpath = Path(cache_path)
    cache = _load_cache(cpath)

    results: list[dict[str, Any]] = []
    counts = {
        "VERIFIED": 0,
        "MISMATCH_METADATA": 0,
        "LIKELY_HALLUCINATED": 0,
        "UNVERIFIED_OFFLINE": 0,
        "RETRACTED": 0,
    }
    cache_only = not online

    for entry in entries:
        key = entry.get("id", entry.get("key", "unknown"))
        title = entry.get("title", "")
        doi = (entry.get("doi") or "").strip()
        eprint = (entry.get("eprint") or "").strip()
        cands: list[dict[str, Any]] = []
        explicit_doi_missing = False

        if doi:
            for fn in (
                lambda: _query_crossref_doi(doi, cache, cache_only=cache_only),
                lambda: _query_openalex("", doi, cache, cache_only=cache_only),
                lambda: _query_semantic_scholar("", doi, cache, cache_only=cache_only),
            ):
                c = fn()
                if c:
                    cands.append(c)
            if online and not cands:
                explicit_doi_missing = True
        elif title:
            for fn in (
                lambda: _query_crossref_title(title, cache, cache_only=cache_only),
                lambda: _query_openalex(title, "", cache, cache_only=cache_only),
                lambda: _query_semantic_scholar(title, "", cache, cache_only=cache_only),
            ):
                c = fn()
                if c:
                    cands.append(c)
        if not explicit_doi_missing and (eprint or "arxiv" in entry.get("archiveprefix", "").lower()):
            c_ax = _query_arxiv(eprint or title, bool(eprint), cache, cache_only=cache_only)
            if c_ax:
                cands.append(c_ax)

        best: dict[str, Any] | None = None
        best_score = 0.0
        for c in cands:
            sc = _score_candidate(entry, c)
            if sc > best_score:
                best_score = sc
                best = c

        retracted = any(c.get("retracted") for c in cands)
        if not online and not cands:
            status = "UNVERIFIED_OFFLINE"
        elif explicit_doi_missing or best is None or best_score < 0.50:
            status = "LIKELY_HALLUCINATED"
        elif best_score >= 0.82:
            status = "VERIFIED"
        else:
            status = "MISMATCH_METADATA"

        counts[status] += 1
        if retracted:
            counts["RETRACTED"] += 1

        results.append(
            {
                "key": key,
                "status": status,
                "score": best_score,
                "retracted": retracted,
                "explicit_doi_missing": explicit_doi_missing,
                "source_mode": "online" if online else "offline-cache",
                "local": {"title": title, "author": entry.get("author", ""), "year": entry.get("year", ""), "doi": doi},
                "matched": best,
            }
        )

    if online:
        _save_cache(cpath, cache)
    return {
        "file": str(abs_bib),
        "mode": "online" if online else "offline-cache",
        "total": len(entries),
        "summary": counts,
        "ok": (
            counts["LIKELY_HALLUCINATED"] == 0
            and counts["MISMATCH_METADATA"] == 0
            and counts["RETRACTED"] == 0
        ),
        "entries": results,
    }


def _ris_to_bib_entries(ris_text: str) -> list[dict[str, str]]:
    """Minimal RIS parser converting Zotero/NoteExpress RIS exports to BibTeX dicts."""
    entries: list[dict[str, str]] = []
    cur: dict[str, Any] = {"authors": []}
    ty_map = {"JOUR": "article", "BOOK": "book", "CONF": "inproceedings", "THES": "phdthesis"}
    for line in ris_text.splitlines():
        m = re.match(r"^([A-Z0-9]{2})\s{2}-\s?(.*)$", line.rstrip())
        if not m:
            continue
        tag, val = m.group(1), m.group(2).strip()
        if tag == "TY":
            cur = {"entrytype": ty_map.get(val, "article"), "authors": []}
        elif tag == "ER":
            if cur.get("title"):
                entries.append(
                    {
                        "entrytype": cur.get("entrytype", "article"),
                        "title": cur.get("title", ""),
                        "author": " and ".join(cur.get("authors", [])),
                        "journal": cur.get("journal", ""),
                        "year": cur.get("year", ""),
                        "volume": cur.get("volume", ""),
                        "number": cur.get("number", ""),
                        "pages": cur.get("pages", ""),
                        "doi": cur.get("doi", ""),
                    }
                )
            cur = {"authors": []}
        elif tag in ("TI", "T1"):
            cur["title"] = val
        elif tag in ("AU", "A1"):
            cur["authors"].append(val)
        elif tag in ("JO", "JF", "T2"):
            cur.setdefault("journal", val)
        elif tag in ("PY", "Y1"):
            ym = re.search(r"\d{4}", val)
            if ym:
                cur["year"] = ym.group(0)
        elif tag == "VL":
            cur["volume"] = val
        elif tag == "IS":
            cur["number"] = val
        elif tag == "SP":
            cur["sp"] = val
            cur["pages"] = val
        elif tag == "EP":
            if cur.get("sp"):
                cur["pages"] = f"{cur['sp']}-{val}"
        elif tag == "DO":
            cur["doi"] = val
    return entries


def normalize_bib_or_ris(in_path: str | Path, out_bib: str | Path) -> Path:
    """Normalize .bib or .ris exports into clean BibTeX with langid={zh} and deterministic keys."""
    src = Path(in_path).resolve()
    dst = Path(out_bib).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)

    if src.suffix.lower() == ".ris":
        entries = _ris_to_bib_entries(src.read_text(encoding="utf-8", errors="replace"))
    else:
        entries = parse_bibtex_entries(src)

    used_keys: set[str] = set()
    blocks: list[str] = []
    for idx, e in enumerate(entries, start=1):
        etype = e.get("entrytype", "article").lower()
        title = " ".join((e.get("title") or "").split())
        year = re.sub(r"\D", "", e.get("year", ""))[:4] or "0000"
        surname = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]", "", _first_author_surname(e.get("author", ""))) or f"ref{idx}"
        base_key = f"{surname}{year}"
        key = base_key
        suffix = 97
        while key in used_keys:
            key = f"{base_key}{chr(suffix)}"
            suffix += 1
        used_keys.add(key)

        fields: list[tuple[str, str]] = []
        keep_fields = (
            "author",
            "editor",
            "title",
            "journal",
            "booktitle",
            "year",
            "volume",
            "number",
            "pages",
            "edition",
            "publisher",
            "address",
            "school",
            "institution",
            "organization",
            "doi",
            "isbn",
            "issn",
            "eprint",
            "archiveprefix",
            "primaryclass",
            "url",
            "urldate",
            "note",
            "language",
            "langid",
        )
        for fk in keep_fields:
            val = (e.get(fk) or "").strip()
            if val:
                fields.append((fk, val))
        if CJK_RE.search(title) and not e.get("langid"):
            fields.append(("langid", "zh"))

        lines = [f"@{etype}{{{key},"]
        for fk, val in fields:
            lines.append(f"  {fk} = {{{val}}},")
        lines.append("}")
        blocks.append("\n".join(lines))

    dst.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    return dst


def main() -> int:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(description="BibTeX hallucination verifier & RIS/BibTeX normalizer.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ver = sub.add_parser("verify", help="Verify .bib entries via Crossref/OpenAlex/S2/arXiv.")
    p_ver.add_argument("bib", help="Input .bib file.")
    p_ver.add_argument("--json", dest="json_out", help="Save JSON report.")
    p_ver.add_argument("--offline", action="store_true", help="Use local cache only.")

    p_norm = sub.add_parser("normalize", help="Normalize .bib or .ris exports to standard .bib.")
    p_norm.add_argument("input", help="Input .bib or .ris path.")
    p_norm.add_argument("--out", required=True, help="Output normalized .bib path.")

    args = parser.parse_args()
    if args.command == "verify":
        rep = verify_bib(args.bib, online=not args.offline)
        if args.json_out:
            Path(args.json_out).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep["ok"] else 1
    if args.command == "normalize":
        out = normalize_bib_or_ris(args.input, args.out)
        print(f"[OK] normalized -> {out}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
