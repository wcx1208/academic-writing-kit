#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Portable dual-track publication figure reproduction template.

Usage:
    python reproduce_template.py --output ./outputs [--backend python|origin|both] [--journal nature]
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

# Locate tools/mpl_academic_style.py relative to repo or via ACADEMIC_WRITING_ROOT
_ENV_ROOT = os.getenv("ACADEMIC_WRITING_ROOT")
if _ENV_ROOT and (Path(_ENV_ROOT) / "tools" / "mpl_academic_style.py").is_file():
    sys.path.insert(0, str(Path(_ENV_ROOT) / "tools"))
else:
    for _parent in Path(__file__).resolve().parents:
        _cand = _parent / "tools" / "mpl_academic_style.py"
        if _cand.is_file():
            sys.path.insert(0, str(_cand.parent))
            break

import mpl_academic_style as mas  # noqa: E402


def load_or_simulate_data() -> dict[str, np.ndarray]:
    """Replace with real experimental/simulation CSV/XLSX loading."""
    x = np.linspace(0.0, 10.0, 120)
    y_sim = np.exp(-0.25 * x) * np.cos(2.0 * x)
    return {"x": x, "y_sim": y_sim}


def render_python(data: dict[str, np.ndarray], out_dir: Path, journal: str, width_mm: float) -> dict[str, str]:
    """Render publication-ready figure via Matplotlib."""
    spec = mas.apply_journal_style(journal=journal, chinese=False, usetex=False, palette="okabe_ito")
    fig, ax = plt.subplots(
        figsize=(mas.mm_to_inch(width_mm), mas.mm_to_inch(width_mm * 0.72)),
        layout="constrained",
    )
    ax.plot(data["x"], data["y_sim"], color=mas.OKABE_ITO_ON_WHITE[0], label="Model response")
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Normalized amplitude (-)")
    mas.clean_axes(ax)
    ax.legend(loc="upper right")
    ax.text(-0.15, 1.03, "a", transform=ax.transAxes, fontsize=spec["panel_tag_size_pt"], fontweight="bold")

    saved = mas.save_publication_figure(
        fig,
        out_dir / "figure_python",
        journal=journal,
        target_width_mm=width_mm,
        formats=("png", "svg", "pdf"),
        word_svg_outlined=False,
        dpi=int(spec["preferred_dpi"]),
        clean_metadata=True,
        author=os.getenv("ACADEMIC_AUTHOR", ""),
    )
    plt.close(fig)
    return saved


def render_origin(data: dict[str, np.ndarray], out_dir: Path) -> str:
    """Optional OriginPro .opju hook (requires OriginPro + originpro package)."""
    if importlib.util.find_spec("originpro") is None:
        raise RuntimeError(
            "OriginPro / originpro package not available. Use --backend python for vector SVG/PDF and high-DPI PNG."
        )
    import originpro as op  # type: ignore

    op.set_show(False)
    op.new()
    try:
        wks = op.new_sheet("w", "SimulatedData")
        wks.from_list(0, data["x"].tolist(), lname="Time", units="s")
        wks.from_list(1, data["y_sim"].tolist(), lname="Amplitude", units="-")
        gp = op.new_graph(template="line")
        gl = gp[0]
        gl.add_plot(wks, coly=1, colx=0, type="line")
        gl.rescale()
        opju_path = str((out_dir / "figure_origin.opju").resolve())
        op.save(opju_path)
        return opju_path
    finally:
        if getattr(op, "oext", False):
            op.exit()


def main() -> int:
    parser = argparse.ArgumentParser(description="Portable dual-track publication figure template.")
    parser.add_argument("--output", required=True, help="Output directory.")
    parser.add_argument("--backend", default="python", choices=["python", "origin", "both"])
    parser.add_argument("--journal", default="nature", choices=sorted(mas.JOURNAL_SPECS.keys()))
    parser.add_argument("--width-mm", type=float, default=89.0, dest="width_mm")
    args = parser.parse_args()

    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    data = load_or_simulate_data()

    metrics: dict[str, object] = {"journal": args.journal, "width_mm": args.width_mm}
    if args.backend in ("python", "both"):
        saved = render_python(data, out_dir, args.journal, args.width_mm)
        audit = {k: mas.audit_figure(v, target_width_mm=args.width_mm, journal=args.journal) for k, v in saved.items()}
        metrics["python_outputs"] = saved
        metrics["python_audit"] = audit
    if args.backend in ("origin", "both"):
        metrics["origin_opju"] = render_origin(data, out_dir)

    mas.write_validation_json(
        out_dir / "validation.json",
        metrics=metrics,
        backend=args.backend,
        notes=["Document data provenance (measured/simulated/synthetic), uncertainty definitions, and style tweaks."],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
