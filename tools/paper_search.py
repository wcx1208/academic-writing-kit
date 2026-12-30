#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Search local PDF/text research libraries. Zero network, zero modification of source files."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

ROOT = Path(os.getenv("ACADEMIC_WRITING_ROOT") or Path(__file__).resolve().parent.parent).resolve()
DEFAULT_CONFIG = Path(os.getenv("ACADEMIC_CONFIG") or (ROOT / "library_config.json"))
SECTION_HEADING_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\s+[A-Z\u4e00-\u9fff][^\n]{2,64}|[IVX]+\.\s+[A-Z][^\n]{2,64}|(?:Abstract|Introduction|Methods?|Results?|Discussion|Conclusion|References|摘要|引言|前言|结论|参考文献)\b[^\n]{0,40})$"
)

CONCEPTS = [
    ("电池", "电量", "battery", "batteries", "lithium ion"),
    ("续航", "耗尽", "time to empty", "battery life", "depletion", "tte"),
    ("荷电状态", "剩余电量", "state of charge", "soc"),
    ("温升", "温度", "电热", "热约束", "thermal", "temperature", "heat transfer"),
    ("机械臂", "机器人", "robot", "robotics", "robotic"),
    ("夹爪", "抓取", "抓手", "grasping", "gripper", "grasp", "manipulation"),
    ("触觉", "触觉反馈", "tactile", "haptic", "touch sensor"),
    ("灵敏度", "敏感性", "sobol", "sensitivity analysis", "sensitivity"),
    ("稳健", "鲁棒", "robust", "robustness", "uncertainty"),
    ("多目标", "帕累托", "多目标优化", "pareto", "multiobjective", "multi-objective", "nsga"),
    ("韧性", "抗毁性", "resilience", "resilient", "robustness"),
    ("交通", "道路", "路网", "transportation", "traffic", "road network"),
    ("运输", "调度", "物流", "scheduling", "logistics", "capacity allocation"),
    ("整数规划", "混合整数", "milp", "integer programming"),
    ("误差", "验证", "模型验证", "validation", "rmse", "prediction error"),
    ("微分方程", "动力学", "differential equation", "dynamics", "ode"),
    ("参数估计", "参数辨识", "标定", "identification", "calibration", "estimation"),
    ("蒙特卡洛", "随机模拟", "monte carlo", "stochastic simulation"),
    ("超材料", "metamaterial", "metamaterials"),
    ("黏附", "附着", "adhesion", "adhesive"),
    ("应变", "strain"),
    ("损耗", "能耗", "energy consumption", "power consumption"),
    ("假设", "assumptions"),
    ("摘要", "summary", "abstract"),
    ("网络", "network", "networks"),
]

MARKERS = {
    "figure": r"(?:\bfig(?:ure)?s?\.?\s*|图\s*)\d+(?:[.-]\d+)*[a-z]?",
    "table": r"(?:\btable\s*|表\s*)(?:\d+(?:[.-]\d+)*|[IVX]+\b)",
    "equation": r"(?:\beq(?:uation)?s?\.?\s*|公式\s*|式\s*)[\[(]?\d+(?:\.\d+)*[\])]?|(?<=[=+\-0-9a-z) ])\(\d{1,3}\)(?!\d)",
}


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("\u00ad", "")
    text = re.sub(r"(?<=[A-Za-z])-\s*\n(?=[a-z])", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _detect_page_hint(raw_text: str) -> str:
    for ln in raw_text.splitlines()[:12]:
        s = normalize(ln)
        if 3 <= len(s) <= 80 and SECTION_HEADING_RE.match(s):
            return s
    for ln in raw_text.splitlines():
        s = normalize(ln)
        if 3 <= len(s) <= 72 and SECTION_HEADING_RE.match(s):
            return s
    return ""


def load_library_config(config_path: Path | None = None) -> dict:
    """Load optional library_config.json specifying named local PDF folders."""
    cfg_file = config_path or DEFAULT_CONFIG
    if cfg_file and Path(cfg_file).is_file():
        return json.loads(Path(cfg_file).read_text(encoding="utf-8"))
    return {}


def _resolve_folder(raw: str | Path, base_dir: Path) -> Path:
    p = Path(raw).expanduser()
    return p if p.is_absolute() else (base_dir / p).resolve()


def collect_documents(args: argparse.Namespace) -> tuple[list[tuple[str, str, Path]], list[str]]:
    """Collect deduplicated (library, source_group, doc_path) entries without modifying sources."""
    cfg_path = Path(args.config).resolve() if getattr(args, "config", None) else DEFAULT_CONFIG
    cfg = load_library_config(cfg_path)
    cfg_base = cfg_path.parent if cfg_path and cfg_path.is_file() else ROOT
    libraries_cfg = cfg.get("libraries", {}) if isinstance(cfg.get("libraries"), dict) else {}

    lib_name = getattr(args, "library", "all") or "all"
    specs: list[tuple[str, Path]] = []
    notes: list[str] = []

    if getattr(args, "folder", None):
        for folder in args.folder:
            specs.append(("custom", Path(folder).expanduser()))

    env_lib = os.getenv("ACADEMIC_LIBRARY_DIR")
    if lib_name == "custom":
        if not specs:
            notes.append("No --folder provided for --library custom.")
    elif lib_name == "all":
        if libraries_cfg:
            for group, paths in libraries_cfg.items():
                for raw in paths:
                    specs.append((group, _resolve_folder(raw, cfg_base)))
        else:
            default_papers = ROOT / "papers"
            if default_papers.is_dir():
                specs.append(("papers", default_papers))
        if env_lib:
            specs.append(("env", Path(env_lib).expanduser()))
    elif lib_name in libraries_cfg:
        for raw in libraries_cfg[lib_name]:
            specs.append((lib_name, _resolve_folder(raw, cfg_base)))
    else:
        notes.append(f"Library '{lib_name}' not configured in library_config.json.")

    exts = {".pdf"}
    if getattr(args, "include_text", False):
        exts |= {".txt", ".md"}

    entries: list[tuple[str, str, Path]] = []
    seen: set[Path] = set()
    for group, target in specs:
        if target.is_file() and target.suffix.lower() in exts:
            candidates = [target]
        elif target.is_dir():
            candidates = sorted(p for p in target.rglob("*") if p.is_file() and p.suffix.lower() in exts)
        else:
            notes.append(f"Directory not found: {target}")
            continue
        for p in candidates:
            rp = p.resolve()
            if rp in seen:
                continue
            seen.add(rp)
            entries.append((lib_name, group, rp))
    return entries, notes


def collect_pdfs(args: argparse.Namespace) -> tuple[list[tuple[str, str, Path]], list[str]]:
    """Backward-compatible alias for collect_documents."""
    return collect_documents(args)


def expanded(term: str) -> list[str]:
    q = normalize(term).casefold()
    words = [q]
    for group in CONCEPTS:
        if q in group or any(len(x) > 1 and re.search(r"[\u4e00-\u9fff]", x) and x in q for x in group):
            words.extend(group)
    return list(dict.fromkeys(words))


def semantic_scores(texts: list[str], query: str, key: str, cacheable: bool, db_path: Path | None = None):
    """TF-IDF + truncated SVD hybrid scoring. NPZ stores float arrays only (allow_pickle=False)."""
    import numpy as np
    from sklearn.decomposition import TruncatedSVD
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.preprocessing import normalize as unit
    from threadpoolctl import threadpool_limits
    from paper_index import DB

    target_db = db_path or DB
    signature = hashlib.sha256(("lsa3:" + key).encode()).hexdigest()[:24]
    target = target_db.with_name(f"latent-{signature}.npz")

    def readable(text: str) -> str:
        return " ".join(
            re.findall(r"[a-z]{3,}", text.casefold()) + re.findall(r"(?=([\u4e00-\u9fff]{2}))", text)
        )

    params = dict(dtype=np.float32, stop_words="english", sublinear_tf=True)
    if cacheable and target.exists():
        try:
            with np.load(target, allow_pickle=False) as data:
                if "vocab" in data and data["vectors"].shape[0] == len(texts):
                    vocabulary = {term: i for i, term in enumerate(data["vocab"].tolist())}
                    v = TfidfVectorizer(vocabulary=vocabulary, **params)
                    v.idf_ = data["idf"]
                    q = v.transform([readable(query)])
                    if not q.nnz:
                        return np.zeros(len(texts))
                    from scipy.sparse import csr_matrix

                    tf = csr_matrix((data["tf"], data["ix"], data["ptr"]), shape=(len(texts), len(vocabulary)))
                    return 0.65 * (data["vectors"] @ unit(q @ data["basis"].T).ravel()) + 0.35 * (
                        tf @ q.T
                    ).toarray().ravel()
        except (OSError, ValueError, KeyError, AttributeError):
            pass

    v = TfidfVectorizer(max_features=10000, min_df=2 if len(texts) > 5 else 1, **params)
    matrix = v.fit_transform(readable(t) for t in texts)
    q = v.transform([readable(query)])
    if q.nnz == 0:
        return np.zeros(len(texts))
    literal = (matrix @ q.T).toarray().ravel()
    k = min(64, min(matrix.shape) - 1)
    if k < 3:
        return literal
    with threadpool_limits(limits=2):
        svd = TruncatedSVD(n_components=k, n_iter=5, random_state=2027)
        vectors = unit(svd.fit_transform(matrix))
        basis = svd.components_
        if cacheable:
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".npz", delete=False) as f:
                np.savez_compressed(
                    f,
                    vectors=vectors,
                    basis=basis,
                    idf=v.idf_,
                    vocab=np.array(v.get_feature_names_out(), dtype=str),
                    tf=matrix.data,
                    ix=matrix.indices,
                    ptr=matrix.indptr,
                )
            os.replace(f.name, target)
        return 0.65 * (vectors @ unit(q @ basis.T).ravel()) + 0.35 * literal


def search(args: argparse.Namespace) -> int:
    _configure_utf8_stdio()
    if args.interactive:
        print("Local Document Search | Enter query, prefix with '=' for literal match, empty line to exit.")
        print("Tip: pass --folder <dir> or configure library_config.json to register your own PDF folders.")
        ctx: dict = {}
        while True:
            try:
                request = input("\nSearch > ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not request:
                break
            if request.isdecimal() and 1 <= int(request) <= len(ctx.get("hits", [])):
                target = ctx["hits"][int(request) - 1]
                print(f"Open source file at page {target['page']}: {target['path']}")
                try:
                    os.startfile(target["path"])
                except (AttributeError, OSError):
                    print(target["path"])
                continue
            inner = argparse.Namespace(**vars(args))
            inner.interactive = False
            inner.semantic = not request.startswith("=")
            inner.terms = [request.lstrip("=").strip()]
            inner.compare = True
            inner.limit = 5
            inner.compact = True
            inner.session = ctx
            search(inner)
        return 0

    from paper_index import DB as DEFAULT_DB, connect, fingerprint, read_pages, refresh

    start = time.monotonic()
    terms = list(dict.fromkeys(t.strip() for t in args.terms if t.strip()))
    if (not terms and not args.index_only) or args.limit < 0 or args.workers < 1:
        print("Provide search terms or --index-only (--limit 0 returns all hits).", file=sys.stderr)
        return 2
    if args.regex and args.semantic:
        print("Use --regex or --semantic separately.", file=sys.stderr)
        return 2
    try:
        groups = [expanded(t) if args.semantic else [normalize(t)] for t in terms]
        patterns = [
            re.compile(
                t
                if args.regex
                else "|".join(
                    (r"\b" + re.escape(x) + r"\b" if args.semantic and x.isascii() and len(x) <= 4 else re.escape(x))
                    for x in group
                ),
                re.I,
            )
            for t, group in zip(terms, groups)
        ]
    except re.error as exc:
        print(f"Invalid regex: {exc}", file=sys.stderr)
        return 2

    entries, notes = collect_documents(args)
    db_path = Path(args.cache_db).resolve() if getattr(args, "cache_db", None) else DEFAULT_DB
    cx = connect(db_path)
    changed, issues = refresh(
        cx,
        [p for _, _, p in entries],
        use_ocr=not args.no_ocr,
        workers=args.workers,
        force=args.rebuild,
        quiet=args.json,
        ocr_lang=getattr(args, "ocr_lang", "chi_sim+eng"),
    )
    notes += issues
    session = getattr(args, "session", {})
    stamp = [(str(p), fingerprint(p)) for _, _, p in entries]
    warm = not changed and not notes and stamp == session.get("stamp")
    rows = []
    counts: dict[str, int] = {}
    signature: list[str] = []
    if warm:
        rows, counts, signature = session["source"]
    for lib, group, p in ([] if warm else entries):
        signature.append(str(p) + fingerprint(p))
        for page, mode, raw in read_pages(cx, p):
            counts[mode] = counts.get(mode, 0) + 1
            if mode in ("blank", "error", "missing", "unreadable") or args.index_only:
                continue
            if args.no_ocr and mode == "ocr":
                continue
            body = normalize(raw)
            body = re.sub(r"(?<=[\u4e00-\u9fff]) +(?=[\u4e00-\u9fff])", "", body)
            rows.append((lib, group, p, page, mode, _detect_page_hint(raw), body))
    cx.close()
    if not notes:
        session.update(stamp=stamp, source=(rows, counts, signature))

    similarity = None
    if args.semantic and rows:
        try:
            similarity = semantic_scores(
                [row[-1] for row in rows],
                " ".join(" ".join(x) for x in groups),
                "\n".join(signature) + str(args.no_ocr),
                not args.folder and args.library == "all",
                db_path=db_path,
            )
        except (ImportError, ValueError, OSError) as exc:
            notes.append(f"Semantic LSA unavailable; continuing with bilingual phrase matching: {exc}")

    hits = []
    marker = re.compile(MARKERS[args.kind], re.I) if args.kind else None
    for i, (lib, group, p, page, mode, hint, body) in enumerate(rows):
        anchors = list(marker.finditer(body)) if marker else []
        if marker and not anchors:
            continue
        found = []
        freq = 0
        positions: list[int] = []
        for term, rx in zip(terms, patterns):
            matches = list(rx.finditer(body))
            if matches:
                found.append(term)
                freq += len(matches)
                positions.extend(m.start() for m in matches)
        semantic = float(similarity[i]) if similarity is not None else 0.0
        if args.match_all and len(found) != len(terms):
            continue
        if not found and (not args.semantic or semantic < 0.28):
            continue
        if anchors:
            anchor = min(anchors, key=lambda a: min((abs(a.start() - x) for x in positions), default=0))
            spot = anchor.start()
        else:
            spot = min(positions, default=0)
        rank = (len(found) / max(1, len(terms)) + 0.13 * math.log1p(freq) + semantic * (1.35 if args.semantic else 0))
        hits.append(
            dict(
                library=lib,
                source_group=group,
                path=str(p),
                page=page,
                section_hint=hint,
                locator=anchor[0] if anchors else "",
                source=mode,
                terms=found,
                score=[len(found), freq],
                relevance=round(rank, 5),
                url=p.as_uri() + f"#page={page}",
                excerpt=body[max(0, spot - 64) : spot + 158],
            )
        )
    hits.sort(key=lambda h: h["relevance"], reverse=True)
    total = len(hits)
    if args.compare:
        seen_paths: set[str] = set()
        hits = [h for h in hits if h["path"] not in seen_paths and not seen_paths.add(h["path"])]
    shown = hits[: args.limit] if args.limit else hits
    report = dict(
        library=args.library,
        regex=args.regex,
        documents=len(entries),
        pages=sum(counts.values()),
        indexed_documents=changed,
        source_counts=counts,
        no_text_pages=sum(counts.get(k, 0) for k in ("error", "blank", "missing", "unreadable")),
        matched_pages=total,
        hits=shown,
        issues=notes,
        mode="regex"
        if args.regex
        else "concept+lsa"
        if similarity is not None
        else "concept"
        if args.semantic
        else "literal",
        seconds=round(time.monotonic() - start, 3),
    )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"{len(entries)} docs | {report['pages']} pages | OCR {counts.get('ocr', 0)} pages | "
            f"updated {changed} | hits {total}"
        )
        session["hits"] = shown
        for hitno, h in enumerate(shown, 1):
            mark = "OCR (verify original)" if h["source"] == "ocr" else "text layer"
            print(f"\n{hitno}.{Path(h['path']).name}  p.{h['page']}  {mark}  {h['locator'] or h['section_hint']}")
            print(h["excerpt"])
            if not getattr(args, "compact", False):
                print(h["url"])
        for msg in notes:
            print("Note:", msg)
        if not hits and not args.index_only:
            print("No matches. Try English synonyms or add --semantic.")
    return 0 if entries and not issues else 2


def add_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("terms", nargs="*", help="Keywords, phrases, or regex patterns to locate.")
    p.add_argument("--library", default="all", help="Library key from library_config.json, 'all', or 'custom'.")
    p.add_argument("--config", type=Path, default=None, help="Optional JSON file mapping library names to PDF folders.")
    p.add_argument("--folder", type=Path, action="append", default=[], help="Extra PDF folder or file (repeatable).")
    p.add_argument("--include-text", action="store_true", help="Also index .txt and .md files in target folders.")
    p.add_argument("--cache-db", type=Path, default=None, help="Override SQLite index cache path.")
    p.add_argument("--ocr-lang", default="chi_sim+eng", help="Tesseract OCR language pack (default: chi_sim+eng).")
    p.add_argument("--match-all", action="store_true", help="Require all terms to appear on the same page.")
    p.add_argument("--regex", action="store_true", help="Treat terms as case-insensitive regular expressions.")
    p.add_argument("--limit", type=int, default=8, help="Max results to display (0 = all).")
    p.add_argument("--json", action="store_true", help="Emit JSON output.")
    p.add_argument("--semantic", action="store_true", help="Enable bilingual concept expansion + local LSA.")
    p.add_argument("--compare", action="store_true", help="Return only the top-scoring page per document.")
    p.add_argument("--kind", choices=list(MARKERS), help="Filter pages containing figure/table/equation markers.")
    p.add_argument("--index-only", action="store_true", help="Incrementally refresh index without searching.")
    p.add_argument("--rebuild", action="store_true", help="Force re-indexing of all documents in scope.")
    p.add_argument("--no-ocr", action="store_true", help="Search embedded text layers only.")
    p.add_argument("--workers", type=int, default=4, help="Parallel indexing worker count.")
    p.add_argument("--interactive", action="store_true", help="Interactive search prompt.")
    p.set_defaults(func=search)


if __name__ == "__main__":
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(description=__doc__)
    add_options(parser)
    raise SystemExit(search(parser.parse_args()))
