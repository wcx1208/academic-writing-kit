#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Automated test suite for academic-writing-kit (core CLI, modules, and privacy/hygiene gates)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = REPO_ROOT / "tools"
EXAMPLES_DIR = REPO_ROOT / "examples"
PIPELINE = TOOLS_DIR / "writing_pipeline.py"

if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))


def _run_cli(*args: str, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.pop("ACADEMIC_AUTHOR", None)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, "-B", str(PIPELINE), *args],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )


class TestPipelineCLI(unittest.TestCase):
    def test_version_and_help(self) -> None:
        ver = _run_cli("--version")
        self.assertEqual(ver.returncode, 0, ver.stderr)
        self.assertIn("academic-writing-kit", ver.stdout)

        hlp = _run_cli("--help")
        self.assertEqual(hlp.returncode, 0, hlp.stderr)
        for cmd in (
            "search",
            "numbers",
            "prose-lint",
            "cite-verify",
            "compile",
            "scrub",
            "export-pdf",
            "audit",
            "contact-sheet",
            "fig-audit",
            "replot",
            "ref-sync",
            "diagram",
            "init",
            "doctor",
        ):
            self.assertIn(cmd, hlp.stdout)

    def test_examples_numbers_strict(self) -> None:
        res = _run_cli(
            "numbers",
            str(EXAMPLES_DIR / "sample_draft.md"),
            "--table",
            str(EXAMPLES_DIR / "results.csv"),
            "--source",
            str(EXAMPLES_DIR / "calculation.json"),
            "--strict",
            "--json",
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = json.loads(res.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual(data["defined"], 4)
        self.assertEqual(data["checked"], 4)
        self.assertEqual(data["source_checks"], 4)
        self.assertEqual(data["errors"], [])

    def test_examples_prose_lint(self) -> None:
        res = _run_cli(
            "prose-lint",
            str(EXAMPLES_DIR / "sample_draft.md"),
            "--data",
            str(EXAMPLES_DIR / "results.csv"),
            "--strict-style",
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = json.loads(res.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual(data["errors"], [])
        self.assertEqual(data["advisories"], [])

    def test_doctor_command(self) -> None:
        res = _run_cli("doctor", "--print-json")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        rep = json.loads(res.stdout)
        self.assertTrue(rep["ok"])
        self.assertIn("python_env", rep)
        self.assertIn("core_scripts", rep)


class TestResultCheck(unittest.TestCase):
    def test_mismatch_and_unit_conversion(self) -> None:
        from result_check import check_numbers

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            tbl = tmp / "results.csv"
            tbl.write_text("result_id,value,unit,status\nR01,0.5,s,verified\nR02,10.0,%,verified\n", encoding="utf-8")

            good = tmp / "good.md"
            good.write_text("Delay was 500 ms. <!-- R01 -->\nGain reached 10.0%. <!-- R02 -->\n", encoding="utf-8")
            rep_ok = check_numbers(tbl, [good])
            self.assertTrue(rep_ok["ok"], rep_ok)
            self.assertEqual(rep_ok["checked"], 2)

            bad = tmp / "bad.md"
            bad.write_text("Delay was 650 ms. <!-- R01 -->\nUnknown id 5%. <!-- R99 -->\n", encoding="utf-8")
            rep_bad = check_numbers(tbl, [bad])
            self.assertFalse(rep_bad["ok"])
            self.assertGreaterEqual(len(rep_bad["errors"]), 2)


class TestProseLinter(unittest.TestCase):
    def test_hard_errors_and_strict_style(self) -> None:
        from prose_linter import lint_text

        bad_fmt = "Range 10~15 mm, rate 20-40%, unit kg/m/s, space\u3000here."
        rep = lint_text(bad_fmt)
        self.assertFalse(rep["ok"])
        rules = {e["rule"] for e in rep["errors"]}
        self.assertIn("no_halfwidth_tilde_range", rules)
        self.assertIn("pct_range_missing_symbol", rules)
        self.assertIn("double_slash_unit", rules)
        self.assertIn("no_special_unicode_spaces", rules)

        style_text = "It is worth noting that this plays a pivotal role."
        rep_adv = lint_text(style_text, strict_style=False)
        self.assertTrue(rep_adv["ok"])
        self.assertGreaterEqual(len(rep_adv["advisories"]), 2)

        rep_strict = lint_text(style_text, strict_style=True)
        self.assertFalse(rep_strict["ok"])


class TestCiteVerifier(unittest.TestCase):
    def test_normalize_bib_and_ris_and_offline_verify(self) -> None:
        from cite_verifier import normalize_bib_or_ris, verify_bib

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            out_bib = tmp / "normalized.bib"
            normalize_bib_or_ris(EXAMPLES_DIR / "sample_bib.bib", out_bib)
            txt = out_bib.read_text(encoding="utf-8")
            self.assertIn("langid = {zh}", txt)
            self.assertIn("smith2024", txt)

            ris = tmp / "export.ris"
            ris.write_text(
                "TY  - JOUR\nTI  - Test Paper\nAU  - Doe, Jane\nPY  - 2024\nJO  - Test J\nSP  - 1\nEP  - 9\nER  -\n",
                encoding="utf-8",
            )
            ris_out = tmp / "from_ris.bib"
            normalize_bib_or_ris(ris, ris_out)
            self.assertIn("doe2024", ris_out.read_text(encoding="utf-8"))

            rep = verify_bib(out_bib, cache_path=tmp / "empty_cache.json", online=False)
            self.assertEqual(rep["total"], 2)
            self.assertEqual(rep["summary"]["UNVERIFIED_OFFLINE"], 2)
            self.assertTrue(rep["ok"])


class TestMetaScrubber(unittest.TestCase):
    def test_svg_scrub_and_scan(self) -> None:
        from meta_scrubber import clean_svg_metadata, scan_file_traces

        with tempfile.TemporaryDirectory() as td:
            svg = Path(td) / "fig.svg"
            svg.write_text(
                '<!-- Created with matplotlib 3.9 --><svg><metadata><x>test</x></metadata><g id="matplotlib.axes_1"/></svg>',
                encoding="utf-8",
            )
            self.assertFalse(scan_file_traces(svg)["ok"])
            clean_svg_metadata(svg)
            self.assertTrue(scan_file_traces(svg)["ok"])
            self.assertNotIn("matplotlib", svg.read_text(encoding="utf-8").lower())

    def test_docx_scrub_minimal_zip(self) -> None:
        try:
            import lxml  # noqa: F401
        except ImportError:
            self.skipTest("lxml not installed")

        from meta_scrubber import clean_docx_metadata, scan_file_traces

        with tempfile.TemporaryDirectory() as td:
            docx = Path(td) / "sample.docx"
            core_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
                'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                "<dc:creator>python-docx</dc:creator>"
                "<dc:description>generated by python-docx</dc:description>"
                '<dcterms:created xsi:type="dcterms:W3CDTF">2013-12-23T23:15:00Z</dcterms:created>'
                "</cp:coreProperties>"
            )
            app_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
                "<Application>LibreOffice</Application><AppVersion>7.0</AppVersion></Properties>"
            )
            with zipfile.ZipFile(docx, "w") as zf:
                zf.writestr("docProps/core.xml", core_xml)
                zf.writestr("docProps/app.xml", app_xml)
                zf.writestr("word/document.xml", "<w:document/>")

            self.assertFalse(scan_file_traces(docx)["ok"])
            clean_docx_metadata(docx, title="Clean Title", blind=True)
            rep = scan_file_traces(docx)
            self.assertTrue(rep["ok"], rep)
            self.assertIn("<AppVersion>16.0000</AppVersion>", rep["app_xml"])
            self.assertNotIn("2013-12-23", rep["core_xml"])
            self.assertNotIn("Clean Title", rep["core_xml"])


class TestPaperIndexAndSearch(unittest.TestCase):
    def test_index_and_search_temp_docs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            docs = tmp / "docs"
            docs.mkdir()
            (docs / "battery_study.md").write_text(
                "1 Introduction\nLithium-ion battery thermal management reduces capacity fade under fast charging.\n",
                encoding="utf-8",
            )
            (docs / "gripper_note.txt").write_text(
                "Robotic gripper tactile feedback stabilizes grasping of delicate payloads.\n",
                encoding="utf-8",
            )
            cache_db = tmp / "index.sqlite3"
            res = _run_cli(
                "search",
                "battery",
                "--library",
                "custom",
                "--folder",
                str(docs),
                "--include-text",
                "--no-ocr",
                "--cache-db",
                str(cache_db),
                "--json",
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            payload = json.loads(res.stdout)
            self.assertEqual(payload["documents"], 2)
            self.assertGreaterEqual(payload["matched_pages"], 1)
            self.assertIn("battery_study.md", payload["hits"][0]["path"])

            # Verify bilingual concept expansion finds English doc from Chinese query
            res_zh = _run_cli(
                "search",
                "机器人抓取",
                "--semantic",
                "--library",
                "custom",
                "--folder",
                str(docs),
                "--include-text",
                "--no-ocr",
                "--cache-db",
                str(cache_db),
                "--json",
            )
            self.assertEqual(res_zh.returncode, 0, res_zh.stdout + res_zh.stderr)
            payload_zh = json.loads(res_zh.stdout)
            self.assertGreaterEqual(payload_zh["matched_pages"], 1)
            self.assertIn("gripper_note.txt", payload_zh["hits"][0]["path"])


class TestPrivacyAndRepoHygiene(unittest.TestCase):
    FORBIDDEN_PATTERNS = [
        (r"[A-Za-z]:\\Users\\(?!Public\b|Default\b|<)[A-Za-z0-9._-]+", "hardcoded Windows user path"),
        (r"/Users/(?!Shared\b|<)[A-Za-z0-9._-]+", "hardcoded macOS user path"),
        (r"[D-Z]:\\(?:Academic|tools\\|matlab|noteexpress)", "hardcoded non-portable drive path"),
        (r"Desktop\\[\u4e00-\u9fff]+", "hardcoded private Desktop folder"),
        (r"\b(?:LAPTOP|DESKTOP)-[A-Z0-9]{4,}\b", "hardcoded machine hostname"),
        (r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b", "private RFC 6598 / VPN IP"),
        (r"[A-Za-z0-9._-]+@local\b", "hardcoded local email address"),
        (r"""\bdefault_author\s*=\s*["'][^"']+["']""", "hardcoded non-empty default author"),
        (r"""["']/Author["']\s*:\s*["'][^"']+["']""", "hardcoded non-empty PDF /Author"),
    ]
    FORBIDDEN_EXTS = {".pdf", ".exe", ".dll", ".traineddata", ".sqlite3", ".npz", ".pyc"}
    SPECIAL_SPACES_RE = re.compile(r"[\u3000\u2000-\u200f\u202f\u205f\u00a0\ufeff]")

    def test_no_private_data_or_forbidden_artifacts(self) -> None:
        leaks: list[str] = []
        bad_files: list[str] = []
        bad_spaces: list[str] = []
        extra_terms = [t.strip() for t in os.getenv("PRIVACY_CHECK_TERMS", "").split(",") if t.strip()]

        tracked_files: set[str] = set()
        git_res = subprocess.run(
            ["git", "ls-files"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if git_res.returncode == 0:
            tracked_files = {line.strip() for line in git_res.stdout.splitlines() if line.strip()}

        for p in REPO_ROOT.rglob("*"):
            if ".git" in p.parts:
                continue
            if p.is_dir() and p.name == "__pycache__":
                continue
            if p.is_file():
                rel = p.relative_to(REPO_ROOT).as_posix()
                if "__pycache__/" in rel or p.suffix.lower() == ".pyc":
                    if rel in tracked_files:
                        bad_files.append(rel)
                    continue
                if "node_modules/" in rel:
                    bad_files.append(rel)
                if p.suffix.lower() in self.FORBIDDEN_EXTS:
                    bad_files.append(rel)
                if p.suffix.lower() in {
                    ".py",
                    ".mjs",
                    ".js",
                    ".md",
                    ".json",
                    ".yaml",
                    ".yml",
                    ".toml",
                    ".txt",
                    ".csv",
                    ".bib",
                    ".cmd",
                }:
                    text = p.read_text(encoding="utf-8", errors="replace")
                    for pat, label in self.FORBIDDEN_PATTERNS:
                        if re.search(pat, text, re.IGNORECASE):
                            leaks.append(f"{rel}: {label}")
                    for term in extra_terms:
                        if term.lower() in text.lower():
                            leaks.append(f"{rel}: matched PRIVACY_CHECK_TERMS entry")
                    # Exclude regex literal definitions in linter/engine/test files describing forbidden chars
                    if p.name not in {"prose_linter.py", "docx_engine.py", "pdf_exporter.py", "test_academic_kit.py"}:
                        if self.SPECIAL_SPACES_RE.search(text):
                            bad_spaces.append(rel)

        self.assertEqual(bad_files, [], f"Forbidden artifacts found: {bad_files}")
        self.assertEqual(leaks, [], f"Privacy/hardcoded leaks found: {leaks}")
        self.assertEqual(bad_spaces, [], f"Special Unicode spaces found: {bad_spaces}")


if __name__ == "__main__":
    unittest.main()
