#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cross-platform read-only environment diagnostic tool for academic-writing-kit."""

from __future__ import annotations

import argparse
import importlib
import importlib.metadata
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = Path(os.getenv("ACADEMIC_WRITING_ROOT") or TOOLS_DIR.parent).resolve()
CACHE_DIR = Path(os.getenv("ACADEMIC_CACHE_DIR") or (WORKSPACE_ROOT / ".cache" / "academic-writing")).resolve()
TESSDATA_DIR = Path(os.getenv("TESSDATA_PREFIX") or (TOOLS_DIR / "tessdata")).resolve()

OPTIONAL_PY_MODULES = [
    ("fitz", "PyMuPDF", "search/docs/plot"),
    ("docx", "python-docx", "docs"),
    ("lxml", "lxml", "docs"),
    ("pypdf", "pypdf", "docs"),
    ("PIL", "Pillow", "docs/plot"),
    ("requests", "requests", "cite"),
    ("bibtexparser", "bibtexparser", "cite"),
    ("matplotlib", "matplotlib", "plot"),
    ("numpy", "numpy", "plot/search"),
    ("pandas", "pandas", "plot"),
    ("yaml", "PyYAML", "plot"),
    ("sklearn", "scikit-learn", "search"),
    ("scipy", "scipy", "search"),
    ("latex2mathml", "latex2mathml", "docs"),
    ("scienceplots", "SciencePlots", "plot"),
    ("pint", "pint", "science"),
    ("uncertainties", "uncertainties", "science"),
    ("sympy", "sympy", "science"),
]

CLI_TOOLS = ("pandoc", "typst", "xelatex", "pdflatex", "lualatex", "latexmk", "bibtex", "biber", "node", "git", "mmdc", "soffice", "libreoffice")

CORE_SCRIPTS = [
    "meta_scrubber.py",
    "docx_engine.py",
    "pdf_exporter.py",
    "cite_verifier.py",
    "prose_linter.py",
    "result_check.py",
    "paper_index.py",
    "paper_search.py",
    "mpl_academic_style.py",
    "paper_figure_replot.py",
    "writing_pipeline.py",
    "writing_doctor.py",
    "init_paper_project.mjs",
    "git-checkpoint.mjs",
]


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _run_ver(cmd: list[str], timeout: int = 8) -> str | None:
    try:
        res = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout
        )
        if res.returncode == 0:
            lines = [ln.strip() for ln in (res.stdout or res.stderr).splitlines() if ln.strip()]
            return lines[0] if lines else "OK"
    except Exception:
        return None
    return None


def _probe_tcp(host: str, port: int, timeout: float = 0.25) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def check_python_env() -> dict[str, Any]:
    pkgs: dict[str, dict[str, Any]] = {}
    for mod_name, dist_name, group in OPTIONAL_PY_MODULES:
        try:
            mod = importlib.import_module(mod_name)
            ver = getattr(mod, "__version__", None)
            if not ver:
                try:
                    ver = importlib.metadata.version(dist_name)
                except Exception:
                    ver = "installed"
            pkgs[mod_name] = {"ok": True, "version": str(ver), "group": group, "package": dist_name}
        except Exception:
            pkgs[mod_name] = {"ok": False, "version": None, "group": group, "package": dist_name}

    if os.name == "nt":
        try:
            importlib.import_module("win32com")
            pkgs["win32com"] = {"ok": True, "version": "installed", "group": "windows", "package": "pywin32"}
        except Exception:
            pkgs["win32com"] = {"ok": False, "version": None, "group": "windows", "package": "pywin32"}

    return {
        "python_executable": sys.executable,
        "python_version": platform.python_version(),
        "platform": f"{platform.system()} {platform.release()}",
        "packages": pkgs,
    }


def check_cli_tools() -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for tool in CLI_TOOLS:
        path = shutil.which(tool)
        if not path and tool in ("pandoc", "typst"):
            ext = ".exe" if os.name == "nt" else ""
            local = TOOLS_DIR / "bin" / f"{tool}{ext}"
            if local.is_file():
                path = str(local)
        found[tool] = {"ok": bool(path), "path": path}
    return found


def check_node_and_diagrams() -> dict[str, Any]:
    node_path = shutil.which("node")
    mmdc_bin = TOOLS_DIR / "node_modules" / ".bin" / ("mmdc.cmd" if os.name == "nt" else "mmdc")
    mmdc_path = str(mmdc_bin) if mmdc_bin.is_file() else shutil.which("mmdc")
    pup_cfg = TOOLS_DIR / "puppeteer-config.json"
    return {
        "node_path": node_path,
        "node_version": _run_ver([node_path, "--version"]) if node_path else None,
        "mmdc_path": mmdc_path,
        "puppeteer_config": pup_cfg.is_file(),
    }


def check_integrations() -> dict[str, Any]:
    tess_packs = sorted(p.name for p in TESSDATA_DIR.glob("*.traineddata")) if TESSDATA_DIR.is_dir() else []
    cfg_file = Path(os.getenv("ACADEMIC_CONFIG") or (WORKSPACE_ROOT / "library_config.json"))
    xsl_env = os.getenv("ACADEMIC_MML2OMML_XSL", "")
    xsl_default = Path(r"C:\Program Files\Microsoft Office\root\Office16\MML2OMML.XSL")
    xsl_ok = bool((xsl_env and Path(xsl_env).is_file()) or (os.name == "nt" and xsl_default.is_file()))
    return {
        "workspace_root": str(WORKSPACE_ROOT),
        "cache_dir": str(CACHE_DIR),
        "library_config_exists": cfg_file.is_file(),
        "env_academic_library_dir": bool(os.getenv("ACADEMIC_LIBRARY_DIR")),
        "env_academic_author_set": bool(os.getenv("ACADEMIC_AUTHOR")),
        "tessdata_dir": str(TESSDATA_DIR),
        "tessdata_packs": tess_packs,
        "mml2omml_xsl_available": xsl_ok,
        "zotero_api_23119_live": _probe_tcp("127.0.0.1", 23119, timeout=0.25),
    }


def check_scripts() -> list[dict[str, Any]]:
    return [{"name": s, "ok": (TOOLS_DIR / s).is_file()} for s in CORE_SCRIPTS]


def check_assets() -> dict[str, Any]:
    return {
        "guides_dir": (WORKSPACE_ROOT / "guides").is_dir(),
        "templates_dir": (WORKSPACE_ROOT / "templates").is_dir(),
        "examples_dir": (WORKSPACE_ROOT / "examples").is_dir(),
        "tests_dir": (WORKSPACE_ROOT / "tests").is_dir(),
    }


def collect_report() -> dict[str, Any]:
    cli = check_cli_tools()
    scripts = check_scripts()
    return {
        "python_env": check_python_env(),
        "cli_tools": cli,
        "node_toolchain": check_node_and_diagrams(),
        "integrations": check_integrations(),
        "core_scripts": scripts,
        "assets": check_assets(),
        "ok": all(s["ok"] for s in scripts),
    }


def print_report(rep: dict[str, Any]) -> None:
    print(f"=== academic-writing-kit doctor ({WORKSPACE_ROOT}) ===")
    py = rep["python_env"]
    pkgs = py["packages"]
    ok_py = sum(1 for v in pkgs.values() if v["ok"])
    print(f"\n[1] Python: {py['python_version']} ({py['platform']}) | {ok_py}/{len(pkgs)} optional modules installed")
    for name, info in pkgs.items():
        tag = "OK  " if info["ok"] else "OPT "
        detail = info["version"] if info["ok"] else f"pip install {info['package']} ({info['group']})"
        print(f"  [{tag}] {name:<15} {detail}")

    print("\n[2] External CLI Tools (PATH / tools/bin/):")
    for name, info in rep["cli_tools"].items():
        tag = "OK  " if info["ok"] else "OPT "
        print(f"  [{tag}] {name:<12} {info['path'] or 'not found'}")

    nd = rep["node_toolchain"]
    print(f"\n[3] Node / Mermaid: node={nd['node_version'] or 'missing'}, mmdc={nd['mmdc_path'] or 'optional'}")

    integ = rep["integrations"]
    print(
        f"\n[4] Integrations: library_config={integ['library_config_exists']}, "
        f"tessdata_packs={len(integ['tessdata_packs'])}, "
        f"mml2omml_xsl={integ['mml2omml_xsl_available']}, "
        f"zotero_api={integ['zotero_api_23119_live']}"
    )

    sc = rep["core_scripts"]
    print(f"\n[5] Core Scripts: {sum(1 for x in sc if x['ok'])}/{len(sc)} present")
    missing = [x["name"] for x in sc if not x["ok"]]
    if missing:
        print(f"  [MISS] {', '.join(missing)}")

    ast = rep["assets"]
    print(
        f"\n[6] Repo Assets: guides={ast['guides_dir']} templates={ast['templates_dir']} "
        f"examples={ast['examples_dir']} tests={ast['tests_dir']}"
    )


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(description="Read-only diagnostic check for academic-writing-kit.")
    parser.add_argument("--json", dest="json_out", help="Write report JSON to path.")
    parser.add_argument("--print-json", action="store_true", help="Print JSON report to stdout.")
    args = parser.parse_args(argv)
    rep = collect_report()
    if args.print_json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print_report(rep)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
