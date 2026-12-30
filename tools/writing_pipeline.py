#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unified academic writing automation CLI (academic-writing-kit)."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

__version__ = "0.1.0"

TOOLS_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = Path(os.getenv("ACADEMIC_WRITING_ROOT") or TOOLS_DIR.parent).resolve()
BIN_DIR = TOOLS_DIR / "bin"
EXE_SUFFIX = ".exe" if os.name == "nt" else ""
PANDOC_BIN = BIN_DIR / f"pandoc{EXE_SUFFIX}"
TYPST_BIN = BIN_DIR / f"typst{EXE_SUFFIX}"
MMDC_CLI_JS = TOOLS_DIR / "node_modules" / "@mermaid-js" / "mermaid-cli" / "src" / "cli.js"
PUPPETEER_CONFIG = TOOLS_DIR / "puppeteer-config.json"

if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _default_author() -> str:
    return os.getenv("ACADEMIC_AUTHOR", "")


def _build_tex_env() -> dict[str, str]:
    """Inject optional local templates/bst directories into TEXINPUTS/BSTINPUTS."""
    env = os.environ.copy()
    tex_dirs: list[str] = []
    bst_dirs: list[str] = []
    for cand in (WORKSPACE_ROOT / "templates" / "latex", WORKSPACE_ROOT / "templates" / "bst"):
        if cand.is_dir():
            tex_dirs.append(f"{cand}//")
            bst_dirs.append(f"{cand}//")
    if tex_dirs:
        prev = env.get("TEXINPUTS", "")
        env["TEXINPUTS"] = os.pathsep.join([*tex_dirs, prev]) if prev else os.pathsep.join(tex_dirs) + os.pathsep
    if bst_dirs:
        prev = env.get("BSTINPUTS", "")
        env["BSTINPUTS"] = os.pathsep.join([*bst_dirs, prev]) if prev else os.pathsep.join(bst_dirs) + os.pathsep
    return env


def _summarize_tex_log(log_path: Path) -> list[str]:
    if not log_path.is_file():
        return []
    txt = log_path.read_text("utf-8", errors="replace")
    notes: list[str] = []
    for m in re.finditer(r"File `([^']+)' not found", txt):
        msg = f"Missing package/file: {m.group(1)}"
        if msg not in notes:
            notes.append(msg)
    for m in re.finditer(r"^! (.+)$", txt, flags=re.MULTILINE):
        msg = f"TeX error: {m.group(1).strip()}"
        if msg not in notes:
            notes.append(msg)
        if len(notes) >= 8:
            break
    for m in re.finditer(r"^[^:\n]+\.tex:\d+:\s*.+$", txt, flags=re.MULTILINE):
        line = m.group(0).strip()
        if line not in notes:
            notes.append(line)
        if len(notes) >= 12:
            break
    return notes


def cmd_init(args: argparse.Namespace) -> int:
    node = shutil.which("node")
    if not node:
        print("Error: node is required for 'init' subcommand.", file=sys.stderr)
        return 1
    script = TOOLS_DIR / "init_paper_project.mjs"
    cmd = [node, str(script), args.target, "--venue", args.venue, "--lang", args.lang, "--format", args.format]
    if args.no_git:
        cmd.append("--no-git")
    if args.no_link:
        cmd.append("--no-link")
    return subprocess.run(cmd).returncode


def cmd_doctor(args: argparse.Namespace) -> int:
    from writing_doctor import collect_report, print_report

    rep = collect_report()
    if args.print_json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print_report(rep)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if rep["ok"] else 1


def cmd_compile(args: argparse.Namespace) -> int:
    from meta_scrubber import scrub_path
    from pdf_exporter import export_docx_to_pdf

    src = Path(args.input).resolve()
    if not src.is_file():
        print(f"Error: input file not found: {src}", file=sys.stderr)
        return 1
    out = Path(args.output).resolve() if args.output else src.with_suffix(".pdf")
    if src == out:
        print("Choose a separate output path to preserve the source file.", file=sys.stderr)
        return 2
    out.parent.mkdir(parents=True, exist_ok=True)
    ext = src.suffix.lower()
    author = _default_author() if args.author is None else args.author

    if ext == ".typ":
        typst = str(TYPST_BIN) if TYPST_BIN.is_file() else shutil.which("typst")
        if not typst:
            print("Error: typst not found in PATH or tools/bin/.", file=sys.stderr)
            return 1
        rc = subprocess.run([typst, "compile", str(src), str(out)]).returncode
        if rc == 0 and out.suffix.lower() == ".pdf":
            scrub_path(out, title=args.title, author=author, blind=args.blind)
        return rc

    if ext == ".tex":
        if out.suffix.lower() != ".pdf":
            print("LaTeX target output must be .pdf.", file=sys.stderr)
            return 2
        text = src.read_text("utf-8-sig", errors="replace")
        choice = args.tex_engine
        if choice == "auto":
            magic = re.search(r"(?im)^%\s*!\s*TeX\s+program\s*=\s*(pdf|xe|lua)latex", text)
            if magic:
                choice = magic.group(1).lower() + "latex"
            elif any(x in text for x in ("ctex", "xeCJK", "fontspec", "unicode-math")) or any(
                "\u4e00" <= ch <= "\u9fff" for ch in text
            ):
                choice = "xelatex"
            else:
                choice = "pdflatex"
        exe = shutil.which(choice)
        mk = shutil.which("latexmk")
        if not exe:
            print(f"Error: {choice} not found on PATH. Specify --tex-engine or install TeX.", file=sys.stderr)
            return 1
        tex_env = _build_tex_env()
        with tempfile.TemporaryDirectory(prefix="compile-", dir=out.parent) as folder:
            tmp = Path(folder)
            log = tmp / (src.stem + ".log")
            if mk:
                mode = {"pdflatex": "-pdf", "xelatex": "-xelatex", "lualatex": "-lualatex"}[choice]
                cmd = [
                    mk, mode, "-no-shell-escape", "-interaction=nonstopmode",
                    "-halt-on-error", "-file-line-error", f"-outdir={tmp}", src.name,
                ]
                result = subprocess.run(cmd, cwd=src.parent, env=tex_env)
                if result.returncode:
                    for item in _summarize_tex_log(log):
                        print(f"[DIAG] {item}", file=sys.stderr)
                    return result.returncode
            else:
                cmd = [
                    exe, "-no-shell-escape", "-interaction=nonstopmode",
                    "-halt-on-error", "-file-line-error", f"-output-directory={tmp}", src.name,
                ]
                result = subprocess.run(cmd, cwd=src.parent, env=tex_env)
                if result.returncode:
                    for item in _summarize_tex_log(log):
                        print(f"[DIAG] {item}", file=sys.stderr)
                    return result.returncode
                use_biber = bool(re.search(r"\\addbibresource\b", text))
                use_bibtex = bool(re.search(r"\\bibliography\s*\{", text)) and not use_biber
                if use_biber and shutil.which("biber"):
                    subprocess.run(
                        [shutil.which("biber"), "--input-directory", str(tmp), "--output-directory", str(tmp), src.stem],
                        cwd=src.parent, env=tex_env,
                    )
                    subprocess.run(cmd, cwd=src.parent, env=tex_env)
                elif use_bibtex and shutil.which("bibtex"):
                    aux_path = tmp / f"{src.stem}.aux"
                    if aux_path.is_file():
                        bib_env = tex_env.copy()
                        bib_env["BIBINPUTS"] = os.pathsep.join([str(src.parent), bib_env.get("BIBINPUTS", "")])
                        subprocess.run([shutil.which("bibtex"), src.stem], cwd=tmp, env=bib_env)
                        subprocess.run(cmd, cwd=src.parent, env=tex_env)
                result = subprocess.run(cmd, cwd=src.parent, env=tex_env)
                if result.returncode:
                    for item in _summarize_tex_log(log):
                        print(f"[DIAG] {item}", file=sys.stderr)
                    return result.returncode
            pdf = tmp / (src.stem + ".pdf")
            if not pdf.is_file():
                print("Error: PDF was not generated.", file=sys.stderr)
                return 1
            if log.exists() and any(
                s in log.read_text("utf-8", errors="ignore")
                for s in ("There were undefined references", "There were undefined citations")
            ):
                print("Error: undefined references or citations detected.", file=sys.stderr)
                return 1
            scrub_path(pdf, title=args.title, author=author, blind=args.blind)
            os.replace(pdf, out)
            print(f"[OK] {choice} -> {out}")
        return 0

    if ext in (".md", ".markdown"):
        pandoc = str(PANDOC_BIN) if PANDOC_BIN.is_file() else shutil.which("pandoc")
        if not pandoc:
            print("Error: pandoc not found in PATH or tools/bin/.", file=sys.stderr)
            return 1
        cmd = [pandoc, str(src), "-o", str(out)]
        if args.reference_doc:
            cmd.extend(["--reference-doc", str(Path(args.reference_doc).resolve())])
        if args.bibliography:
            cmd.extend(["--bibliography", str(Path(args.bibliography).resolve()), "--citeproc"])
        if args.csl:
            cmd.extend(["--csl", str(Path(args.csl).resolve())])
        if out.suffix.lower() == ".pdf":
            pdf_eng = args.pdf_engine
            if pdf_eng == "auto":
                pdf_eng = (
                    str(TYPST_BIN)
                    if TYPST_BIN.is_file()
                    else (shutil.which("xelatex") or shutil.which("pdflatex") or "typst")
                )
            elif pdf_eng == "typst" and TYPST_BIN.is_file():
                pdf_eng = str(TYPST_BIN)
            cmd.append(f"--pdf-engine={pdf_eng}")
        rc = subprocess.run(cmd, env=_build_tex_env()).returncode
        if rc == 0 and out.suffix.lower() in (".docx", ".pdf"):
            scrub_path(out, title=args.title, author=author, blind=args.blind)
        return rc

    if ext == ".docx" and out.suffix.lower() == ".pdf":
        pdf_out, eng, pages = export_docx_to_pdf(
            src, pdf_path=out, include_doc_props=not args.blind, author=author
        )
        print(f"[OK] {pdf_out} | engine={eng} | pages={pages}")
        return 0

    print(f"Error: unsupported compile input {ext} -> {out.suffix}", file=sys.stderr)
    return 1


def cmd_scrub(args: argparse.Namespace) -> int:
    from meta_scrubber import scrub_path

    author = _default_author() if args.author is None else args.author
    for f in args.files:
        out = scrub_path(f, title=args.title, author=author, blind=args.blind)
        print(f"[OK] scrubbed -> {out}")
    return 0


def cmd_export_pdf(args: argparse.Namespace) -> int:
    from pdf_exporter import export_docx_to_pdf

    author = _default_author() if args.author is None else args.author
    out_pdf, eng, pages = export_docx_to_pdf(
        args.docx, pdf_path=args.out, engine=args.engine,
        timeout=args.timeout, include_doc_props=not args.blind, author=author,
    )
    print(f"[OK] {out_pdf} | engine={eng} | pages={pages}")
    return 0


def cmd_contact_sheet(args: argparse.Namespace) -> int:
    from pdf_exporter import render_pdf_pages

    res = render_pdf_pages(args.pdf, args.out_dir, dpi=args.dpi, make_grid=True, cols=args.cols)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    target = Path(args.file).resolve()
    ext = target.suffix.lower()
    if ext == ".docx":
        from docx_engine import audit_docx

        rep = audit_docx(target, blind=args.blind, forbidden_terms=args.forbidden_term)
    elif ext == ".pdf":
        from pdf_exporter import audit_pdf_layout

        rep = audit_pdf_layout(target, blind=args.blind)
    else:
        print(f"Error: audit supports .docx and .pdf, got {ext}", file=sys.stderr)
        return 1
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0 if rep["ok"] else 1


def cmd_cite_verify(args: argparse.Namespace) -> int:
    from cite_verifier import verify_bib

    rep = verify_bib(args.bib, online=not args.offline)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0 if rep["ok"] else 1


def cmd_fig_audit(args: argparse.Namespace) -> int:
    try:
        import mpl_academic_style
    except ImportError as exc:
        print(f"Error: matplotlib/Pillow extras required for fig-audit: {exc}", file=sys.stderr)
        return 1
    rep = mpl_academic_style.audit_figure(args.file, target_width_mm=args.width_mm, journal=args.journal)
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0 if rep.get("ok", False) else 1


def cmd_prose_lint(args: argparse.Namespace) -> int:
    from prose_linter import lint_file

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


def cmd_diagram(args: argparse.Namespace) -> int:
    node = shutil.which("node")
    if not node:
        print("Error: node is required for Mermaid diagram rendering.", file=sys.stderr)
        return 1
    in_path = Path(args.input).resolve()
    out_path = Path(args.output).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if MMDC_CLI_JS.is_file():
        cmd = [node, str(MMDC_CLI_JS)]
    elif shutil.which("mmdc"):
        cmd = [shutil.which("mmdc") or "mmdc"]
    else:
        print("Error: mermaid-cli (mmdc) not found. Install @mermaid-js/mermaid-cli.", file=sys.stderr)
        return 1
    cmd.extend(["-i", str(in_path), "-o", str(out_path)])
    if PUPPETEER_CONFIG.is_file():
        cmd.extend(["-p", str(PUPPETEER_CONFIG)])
    cmd.extend([
        "-s", str(args.scale),
        "-t", str(args.theme),
        "-b", "transparent" if args.transparent else args.background,
    ])
    env = os.environ.copy()
    env["PUPPETEER_SKIP_DOWNLOAD"] = "true"
    env["PUPPETEER_SKIP_CHROMIUM_DOWNLOAD"] = "true"
    return subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL).returncode


def cmd_ref_sync(args: argparse.Namespace) -> int:
    from cite_verifier import normalize_bib_or_ris

    out = normalize_bib_or_ris(args.input, args.out)
    print(f"[OK] normalized references -> {out}")
    return 0


def _forward_replot(subcmd: str, extra_args: list[str]) -> int:
    script = TOOLS_DIR / "paper_figure_replot.py"
    if not script.is_file():
        print(f"Error: paper_figure_replot.py not found at {script}", file=sys.stderr)
        return 1
    return subprocess.run([sys.executable, "-B", str(script), subcmd, *extra_args]).returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="writing_pipeline.py",
        description="Portable AI-native academic writing & research automation CLI.",
    )
    parser.add_argument("--version", action="version", version=f"academic-writing-kit {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    from result_check import add_options as add_numbers

    add_numbers(sub.add_parser("numbers", help="Reconcile result_id values across data, tables, and manuscripts."))

    from paper_search import add_options as add_search

    add_search(sub.add_parser("search", help="Search local PDF/text paper collections."))

    p_init = sub.add_parser("init", help="Scaffold a new paper project directory.")
    p_init.add_argument("target", help="Project path or name under projects/.")
    p_init.add_argument("--venue", default="custom")
    p_init.add_argument("--lang", default="en")
    p_init.add_argument("--format", default="docx")
    p_init.add_argument("--no-git", action="store_true")
    p_init.add_argument("--no-link", action="store_true")
    p_init.set_defaults(func=cmd_init)

    p_doc = sub.add_parser("doctor", help="Inspect Python extras, CLI tools, and integrations.")
    p_doc.add_argument("--json", dest="json_out", help="Write JSON report to path.")
    p_doc.add_argument("--print-json", action="store_true", help="Print JSON report to stdout.")
    p_doc.set_defaults(func=cmd_doctor)

    p_cmp = sub.add_parser("compile", help="Compile .md/.typ/.tex/.docx via Pandoc/Typst/LaTeX/Word/LibreOffice.")
    p_cmp.add_argument("input")
    p_cmp.add_argument("-o", "--output")
    p_cmp.add_argument("--tex-engine", choices=["auto", "pdflatex", "xelatex", "lualatex"], default="auto")
    p_cmp.add_argument("--pdf-engine", choices=["auto", "typst", "xelatex", "pdflatex"], default="auto")
    p_cmp.add_argument("--reference-doc")
    p_cmp.add_argument("--bibliography")
    p_cmp.add_argument("--csl")
    p_cmp.add_argument("--title", default="")
    p_cmp.add_argument("--author", default=None, help="Defaults to ACADEMIC_AUTHOR env var or empty string.")
    p_cmp.add_argument("--blind", action="store_true")
    p_cmp.set_defaults(func=cmd_compile)

    p_scb = sub.add_parser("scrub", help="Scrub generator metadata from DOCX/PDF/SVG/PNG.")
    p_scb.add_argument("files", nargs="+")
    p_scb.add_argument("--title", default="")
    p_scb.add_argument("--author", default=None, help="Defaults to ACADEMIC_AUTHOR env var or empty string.")
    p_scb.add_argument("--blind", action="store_true")
    p_scb.set_defaults(func=cmd_scrub)

    p_exp = sub.add_parser("export-pdf", help="Export DOCX to vector PDF via Word COM / LibreOffice.")
    p_exp.add_argument("docx")
    p_exp.add_argument("--out")
    p_exp.add_argument("--engine", choices=("auto", "word", "libreoffice"), default="auto")
    p_exp.add_argument("--timeout", type=int, default=45)
    p_exp.add_argument("--author", default=None)
    p_exp.add_argument("--blind", action="store_true")
    p_exp.set_defaults(func=cmd_export_pdf)

    p_cs = sub.add_parser("contact-sheet", help="Render PDF pages and contact_sheet.png.")
    p_cs.add_argument("pdf")
    p_cs.add_argument("--out-dir", required=True)
    p_cs.add_argument("--dpi", type=int, default=120)
    p_cs.add_argument("--cols", type=int, default=3)
    p_cs.set_defaults(func=cmd_contact_sheet)

    p_aud = sub.add_parser("audit", help="Audit DOCX or PDF layout, traces, and typography.")
    p_aud.add_argument("file")
    p_aud.add_argument("--blind", action="store_true")
    p_aud.add_argument("--forbidden-term", action="append", default=[], help="Extra blind-review leak term.")
    p_aud.add_argument("--json", dest="json_out")
    p_aud.set_defaults(func=cmd_audit)

    p_cv = sub.add_parser("cite-verify", help="Verify .bib references via public academic APIs.")
    p_cv.add_argument("bib")
    p_cv.add_argument("--offline", action="store_true")
    p_cv.add_argument("--json", dest="json_out")
    p_cv.set_defaults(func=cmd_cite_verify)

    p_fa = sub.add_parser("fig-audit", help="Audit figure DPI/size/metadata via mpl_academic_style.")
    p_fa.add_argument("file")
    p_fa.add_argument("--width-mm", type=float, default=89.0)
    p_fa.add_argument("--journal", default="nature")
    p_fa.set_defaults(func=cmd_fig_audit)

    p_pl = sub.add_parser("prose-lint", help="Lint prose for formatting rules, style advisories, and data cross-check.")
    p_pl.add_argument("file")
    p_pl.add_argument("--data")
    p_pl.add_argument("--no-ordinal-check", action="store_true")
    p_pl.add_argument("--strict-style", action="store_true", help="Treat style advisories as blocking errors.")
    p_pl.add_argument("--json", dest="json_out")
    p_pl.set_defaults(func=cmd_prose_lint)

    p_dig = sub.add_parser("diagram", help="Render Mermaid .mmd to .svg/.png via mmdc.")
    p_dig.add_argument("input")
    p_dig.add_argument("output")
    p_dig.add_argument("--scale", type=float, default=3.0)
    p_dig.add_argument("--theme", default="default")
    p_dig.add_argument("--transparent", action="store_true")
    p_dig.add_argument("--background", default="white")
    p_dig.set_defaults(func=cmd_diagram)

    p_rs = sub.add_parser("ref-sync", help="Normalize .bib/.ris export into clean .bib.")
    p_rs.add_argument("input")
    p_rs.add_argument("--out", required=True)
    p_rs.set_defaults(func=cmd_ref_sync)

    for cli_name, target_cmd, help_msg in (
        ("replot-extract", "extract", "Extract 300 DPI reference figures from a PDF."),
        ("replot-style", "analyze-style", "Analyze reference figure colors/layout into style_spec.json."),
        ("replot", "replot", "Replot CSV/XLSX data matching extracted style (+ FigureSpec YAML)."),
    ):
        p_rp = sub.add_parser(cli_name, add_help=False, help=help_msg)
        p_rp.add_argument("replot_args", nargs=argparse.REMAINDER)
        p_rp.set_defaults(func=lambda a, _cmd=target_cmd: _forward_replot(_cmd, a.replot_args))

    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdio()
    args_list = sys.argv[1:] if argv is None else list(argv)
    replot_map = {
        "replot-extract": "extract",
        "replot-style": "analyze-style",
        "replot": "replot",
    }
    if args_list and args_list[0] in replot_map:
        return _forward_replot(replot_map[args_list[0]], args_list[1:])
    parser = build_parser()
    args = parser.parse_args(args_list)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
