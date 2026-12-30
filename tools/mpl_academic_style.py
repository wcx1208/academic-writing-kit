# -*- coding: utf-8 -*-
"""双轨顶刊科研绘图、元数据清洗与视觉/合规审计引擎。

整合以下规范与实战经验：
1.《力学微文》figstyle.py 色盲友好语义配色、Word 矢量 SVG 轮廓化与全链路去痕；
2.scientific-visualization 的 Nature/Science/Cell/ACS/IEEE/Elsevier 期刊规格快照；
3.B站 origin-style-replot 四件套契约（PNG/SVG/PDF + reproduce.py + validation.json + Origin 后端预留）。
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
from typing import Any, Iterable

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


# 1. 色盲友好与顶刊语义色板
OKABE_ITO: list[str] = [
    "#E69F00",  # 橙
    "#56B4E9",  # 天蓝
    "#009E73",  # 蓝绿
    "#F0E442",  # 明黄
    "#0072B2",  # 深蓝
    "#D55E00",  # 朱红
    "#CC79A7",  # 紫红
    "#000000",  # 纯黑
]

OKABE_ITO_ON_WHITE: list[str] = [
    "#0072B2",  # 蓝（WCAG 白底高对比子集）
    "#D55E00",  # 朱红
    "#009E73",  # 蓝绿
    "#CC79A7",  # 紫红
    "#000000",  # 黑
]

NATURE_PALETTE: dict[str, str] = {
    "blue_main": "#0F4D92",
    "blue_secondary": "#3775BA",
    "green_1": "#DDF3DE",
    "green_2": "#AADCA9",
    "green_3": "#8BCF8B",
    "red_1": "#F6CFCB",
    "red_2": "#E9A6A1",
    "red_strong": "#B64342",
    "neutral_light": "#CFCECE",
    "neutral_mid": "#767676",
    "neutral_dark": "#4D4D4D",
    "neutral_black": "#272727",
    "gold": "#FFD700",
    "teal": "#42949E",
    "violet": "#9A4D8E",
    "magenta": "#EA84DD",
}

NATURE_CYCLE: list[str] = [
    NATURE_PALETTE["blue_main"],
    NATURE_PALETTE["red_strong"],
    NATURE_PALETTE["teal"],
    NATURE_PALETTE["violet"],
    NATURE_PALETTE["neutral_dark"],
    NATURE_PALETTE["blue_secondary"],
]

MECH_SEMANTIC: dict[str, str] = {
    "BLUE": "#0E6BA8",    # 对照/基准/刚体
    "ORANGE": "#D97706",  # 优化/试验主组
    "GREEN": "#059669",   # 理论推演/可行域
    "RED": "#C83E37",     # 峰值冲击/警戒阈值
    "GRAY": "#64748B",    # 辅助参照/次要误差
    "INK": "#1E293B",     # 深青墨文字与主边框
    "LIGHT": "#D8E8F8",   # 浅蓝填充
    "BG": "#FFFFFF",      # 洁净白底
}

MECH_CYCLE: list[str] = [
    MECH_SEMANTIC["BLUE"],
    MECH_SEMANTIC["ORANGE"],
    MECH_SEMANTIC["GREEN"],
    MECH_SEMANTIC["RED"],
    MECH_SEMANTIC["GRAY"],
    MECH_SEMANTIC["INK"],
]


# 2. 顶刊与中文期刊物理规格表
JOURNAL_SPECS: dict[str, dict[str, Any]] = {
    "nature": {
        "display_name": "Nature (Flagship)",
        "single_col_mm": 89.0,
        "one_half_col_mm": 120.0,
        "double_col_mm": 183.0,
        "max_height_mm": 247.0,
        "fonts": ["Arial", "Helvetica", "DejaVu Sans"],
        "label_size_pt": 7.0,
        "tick_size_pt": 6.0,
        "legend_size_pt": 6.0,
        "title_size_pt": 7.0,
        "panel_tag_size_pt": 8.0,
        "panel_tag_style": "lowercase_bold",
        "min_font_pt": 5.0,
        "axes_linewidth": 0.5,
        "line_linewidth": 1.0,
        "min_dpi": 300,
        "preferred_dpi": 450,
        "spines_top_right": False,
        "tick_direction": "out",
    },
    "science": {
        "display_name": "Science (AAAS)",
        "single_col_mm": 57.0,
        "one_half_col_mm": 121.0,
        "double_col_mm": 184.0,
        "max_height_mm": 240.0,
        "fonts": ["Helvetica", "Arial", "DejaVu Sans"],
        "label_size_pt": 7.0,
        "tick_size_pt": 6.0,
        "legend_size_pt": 6.0,
        "title_size_pt": 7.5,
        "panel_tag_size_pt": 8.0,
        "panel_tag_style": "uppercase_bold",
        "min_font_pt": 5.0,
        "axes_linewidth": 0.6,
        "line_linewidth": 1.0,
        "min_dpi": 300,
        "preferred_dpi": 450,
        "spines_top_right": False,
        "tick_direction": "out",
    },
    "cell": {
        "display_name": "Cell Press",
        "single_col_mm": 85.0,
        "one_half_col_mm": 114.0,
        "double_col_mm": 174.0,
        "max_height_mm": 200.0,
        "fonts": ["Arial", "Helvetica", "DejaVu Sans"],
        "label_size_pt": 7.5,
        "tick_size_pt": 6.5,
        "legend_size_pt": 6.5,
        "title_size_pt": 8.0,
        "panel_tag_size_pt": 9.0,
        "panel_tag_style": "uppercase_bold",
        "min_font_pt": 6.0,
        "axes_linewidth": 0.75,
        "line_linewidth": 1.1,
        "min_dpi": 300,
        "preferred_dpi": 500,
        "spines_top_right": False,
        "tick_direction": "out",
    },
    "ieee": {
        "display_name": "IEEE Transactions",
        "single_col_mm": 88.9,
        "one_half_col_mm": 135.0,
        "double_col_mm": 182.0,
        "max_height_mm": 235.0,
        "fonts": ["Times New Roman", "Arial", "DejaVu Sans"],
        "label_size_pt": 8.0,
        "tick_size_pt": 7.0,
        "legend_size_pt": 7.0,
        "title_size_pt": 8.5,
        "panel_tag_size_pt": 8.0,
        "panel_tag_style": "lowercase_paren",
        "min_font_pt": 6.0,
        "axes_linewidth": 0.7,
        "line_linewidth": 1.1,
        "min_dpi": 300,
        "preferred_dpi": 600,
        "spines_top_right": True,
        "tick_direction": "in",
    },
    "asme": {
        "display_name": "ASME Journals",
        "single_col_mm": 83.0,
        "one_half_col_mm": 130.0,
        "double_col_mm": 175.0,
        "max_height_mm": 230.0,
        "fonts": ["Arial", "Helvetica", "Times New Roman", "DejaVu Sans"],
        "label_size_pt": 8.0,
        "tick_size_pt": 7.0,
        "legend_size_pt": 7.0,
        "title_size_pt": 8.5,
        "panel_tag_size_pt": 8.5,
        "panel_tag_style": "lowercase_paren",
        "min_font_pt": 6.0,
        "axes_linewidth": 0.75,
        "line_linewidth": 1.15,
        "min_dpi": 300,
        "preferred_dpi": 600,
        "spines_top_right": True,
        "tick_direction": "in",
    },
    "elsevier": {
        "display_name": "Elsevier (MMT/IJMS/MSSP)",
        "single_col_mm": 90.0,
        "one_half_col_mm": 140.0,
        "double_col_mm": 190.0,
        "max_height_mm": 240.0,
        "fonts": ["Arial", "Helvetica", "DejaVu Sans"],
        "label_size_pt": 7.5,
        "tick_size_pt": 6.5,
        "legend_size_pt": 6.5,
        "title_size_pt": 8.0,
        "panel_tag_size_pt": 8.5,
        "panel_tag_style": "lowercase_paren",
        "min_font_pt": 6.0,
        "axes_linewidth": 0.7,
        "line_linewidth": 1.1,
        "min_dpi": 300,
        "preferred_dpi": 500,
        "spines_top_right": False,
        "tick_direction": "out",
    },
    "chinese_mech": {
        "display_name": "中文机械工程/核心期刊双栏",
        "single_col_mm": 78.0,
        "one_half_col_mm": 115.0,
        "double_col_mm": 160.0,
        "max_height_mm": 225.0,
        "fonts": ["Microsoft YaHei", "SimSun", "SimHei", "Arial", "DejaVu Sans"],
        "label_size_pt": 8.0,
        "tick_size_pt": 7.5,
        "legend_size_pt": 7.5,
        "title_size_pt": 8.5,
        "panel_tag_size_pt": 8.5,
        "panel_tag_style": "lowercase_paren",
        "min_font_pt": 6.5,
        "axes_linewidth": 0.85,
        "line_linewidth": 1.2,
        "min_dpi": 300,
        "preferred_dpi": 600,
        "spines_top_right": False,
        "tick_direction": "in",
    },
}


def mm_to_inch(mm: float) -> float:
    """将毫米转换为英寸。"""
    return float(mm) / 25.4


def get_journal_spec(journal: str) -> dict[str, Any]:
    """按名称获取期刊规范，未知名称时回退至 nature。"""
    key = (journal or "nature").strip().lower()
    if key not in JOURNAL_SPECS:
        raise ValueError(f"不支持的期刊预设: {journal}，可选: {', '.join(JOURNAL_SPECS)}")
    return JOURNAL_SPECS[key]


def apply_journal_style(
    journal: str = "nature",
    chinese: bool = False,
    usetex: bool = False,
    palette: str = "okabe_ito",
) -> dict[str, Any]:
    """一键应用顶刊或中文工程期刊的 Matplotlib 全局样式参数。

    默认安全禁用 TeX 编译器依赖（usetex=False），避免未安装 MiKTeX/TeXLive 时崩溃；
    当本机存在 SciencePlots 时可选叠加对应基础样式再由本函数精确覆盖参数。
    """
    spec = get_journal_spec(journal)
    plt.rcdefaults()

    # 若安装有 scienceplots 且非强制 TeX，先安全加载免 LaTeX 基底
    if importlib.util.find_spec("scienceplots") is not None:
        try:
            import scienceplots  # noqa: F401
            base_styles = ["science"]
            if spec["display_name"].startswith("Nature"):
                base_styles = ["science", "nature"]
            elif spec["display_name"].startswith("IEEE"):
                base_styles = ["science", "ieee"]
            if not usetex:
                base_styles.append("no-latex")
            plt.style.use(base_styles)
        except Exception:
            pass

    if chinese or journal.lower() == "chinese_mech":
        font_list = ["Microsoft YaHei", "SimHei", "SimSun", "Arial", "DejaVu Sans"]
    else:
        font_list = list(spec["fonts"])

    pal_map = {
        "okabe_ito": OKABE_ITO_ON_WHITE,
        "nature": NATURE_CYCLE,
        "mech": MECH_CYCLE,
    }
    colors = pal_map.get(palette.lower(), OKABE_ITO_ON_WHITE)

    plt.rcParams.update({
        "text.usetex": bool(usetex),
        "font.family": "sans-serif",
        "font.sans-serif": font_list,
        "axes.unicode_minus": False,
        "mathtext.fontset": "stix",
        "figure.dpi": 150,
        "figure.figsize": (mm_to_inch(spec["single_col_mm"]), mm_to_inch(spec["single_col_mm"]) * 0.75),
        "figure.facecolor": "#FFFFFF",
        "savefig.facecolor": "#FFFFFF",
        "savefig.edgecolor": "#FFFFFF",
        "savefig.transparent": False,
        "savefig.dpi": spec["preferred_dpi"],
        "font.size": spec["label_size_pt"],
        "axes.labelsize": spec["label_size_pt"],
        "axes.titlesize": spec["title_size_pt"],
        "axes.labelweight": "normal",
        "axes.linewidth": spec["axes_linewidth"],
        "axes.edgecolor": "#111111",
        "axes.labelcolor": "#111111",
        "axes.spines.top": bool(spec["spines_top_right"]),
        "axes.spines.right": bool(spec["spines_top_right"]),
        "axes.axisbelow": True,
        "axes.grid": False,
        "axes.prop_cycle": matplotlib.cycler(color=colors),
        "xtick.labelsize": spec["tick_size_pt"],
        "ytick.labelsize": spec["tick_size_pt"],
        "xtick.direction": spec["tick_direction"],
        "ytick.direction": spec["tick_direction"],
        "xtick.top": bool(spec["spines_top_right"]),
        "ytick.right": bool(spec["spines_top_right"]),
        "xtick.major.size": 2.8,
        "ytick.major.size": 2.8,
        "xtick.minor.size": 1.6,
        "ytick.minor.size": 1.6,
        "xtick.major.width": spec["axes_linewidth"],
        "ytick.major.width": spec["axes_linewidth"],
        "xtick.minor.width": max(0.35, spec["axes_linewidth"] * 0.8),
        "ytick.minor.width": max(0.35, spec["axes_linewidth"] * 0.8),
        "lines.linewidth": spec["line_linewidth"],
        "lines.markersize": 3.5,
        "lines.markeredgewidth": 0.45,
        "legend.fontsize": spec["legend_size_pt"],
        "legend.frameon": False,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
    })
    return spec


def clean_axes(ax: matplotlib.axes.Axes, grid_axis: str | None = None, show_top_right: bool = False) -> None:
    """规范单子图坐标轴：默认去上右边框及对应浮点刻度，可选极浅背景网格。"""
    ax.spines["top"].set_visible(show_top_right)
    ax.spines["right"].set_visible(show_top_right)
    ax.tick_params(top=show_top_right, right=show_top_right)
    ax.set_axisbelow(True)
    if grid_axis in ("x", "y", "both"):
        ax.grid(True, axis=grid_axis, color="#E2E8F0", linewidth=0.55, linestyle="-", alpha=0.85)
    else:
        ax.grid(False)


def scrub_svg_metadata(svg_path: str | Path) -> None:
    """清除 SVG 中的 matplotlib 注释、<metadata> 块与属性前缀。"""
    p = Path(svg_path)
    txt = p.read_text(encoding="utf-8")
    txt = re.sub(r"<!--\s*Created with matplotlib[^>]*-->\s*", "", txt, flags=re.IGNORECASE)
    txt = re.sub(r"<metadata>.*?</metadata>\s*", "", txt, flags=re.DOTALL | re.IGNORECASE)
    txt = txt.replace("matplotlib.", "ax_")
    p.write_text(txt, encoding="utf-8")


def scrub_png_metadata(png_path: str | Path, force_rgb: bool = True) -> None:
    """剥离 PNG 中的文本元数据块，并可选去除 Alpha 通道转为纯白底 RGB。"""
    from PIL import Image, PngImagePlugin

    p = Path(png_path)
    with Image.open(p) as im:
        im.load()
        dpi = im.info.get("dpi")
        if force_rgb and im.mode in ("RGBA", "LA", "PA"):
            bg = Image.new("RGB", im.size, (255, 255, 255))
            alpha = im.split()[-1]
            bg.paste(im.convert("RGB"), mask=alpha)
            out_im = bg
        elif force_rgb and im.mode == "P":
            out_im = im.convert("RGB")
        else:
            out_im = im.copy()

    empty_info = PngImagePlugin.PngInfo()
    save_kw: dict[str, Any] = {"format": "PNG", "pnginfo": empty_info}
    if dpi:
        save_kw["dpi"] = dpi
    out_im.save(p, **save_kw)


def scrub_pdf_metadata(pdf_path: str | Path, author: str | None = None) -> None:
    """使用 pypdf 清理 PDF Info/XMP 中的生成指纹（避免 fitz.save 注入 MuPDF 标识）。"""
    effective_author = os.getenv("ACADEMIC_AUTHOR", "") if author is None else author
    p = Path(pdf_path)
    now_utc = datetime.now(timezone.utc).strftime("D:%Y%m%d%H%M%SZ")
    if importlib.util.find_spec("pypdf") is not None:
        from pypdf import PdfReader, PdfWriter
        reader = PdfReader(str(p))
        writer = PdfWriter()
        writer.append_pages_from_reader(reader)
        writer.add_metadata({
            "/Title": p.stem,
            "/Author": effective_author,
            "/Subject": "",
            "/Keywords": "",
            "/Creator": "",
            "/Producer": "",
            "/CreationDate": now_utc,
            "/ModDate": now_utc,
        })
        tmp = p.with_suffix(".tmp.pdf")
        with open(tmp, "wb") as fp:
            writer.write(fp)
        tmp.replace(p)


def save_publication_figure(
    fig: matplotlib.figure.Figure,
    out_stem: str | Path,
    journal: str = "nature",
    target_width_mm: float = 89.0,
    formats: Iterable[str] = ("png", "svg", "pdf"),
    word_svg_outlined: bool = False,
    dpi: int = 450,
    clean_metadata: bool = True,
    author: str | None = None,
) -> dict[str, str]:
    """按期刊物理栏宽导出高清无水印 PNG、双模式 SVG 与 Type 42 PDF，并执行元数据去痕。"""
    _ = get_journal_spec(journal)
    stem_path = Path(out_stem)
    if stem_path.suffix.lower() in (".png", ".svg", ".pdf", ".tif", ".tiff", ".eps"):
        stem_path = stem_path.with_suffix("")
    stem_path.parent.mkdir(parents=True, exist_ok=True)

    # 按目标物理宽度等比缩放画布尺寸，保持设计师设定的高宽比
    cur_w, cur_h = fig.get_size_inches()
    aspect = (cur_h / cur_w) if cur_w > 0 else 0.75
    target_w_in = mm_to_inch(target_width_mm)
    fig.set_size_inches(target_w_in, target_w_in * aspect, forward=True)

    saved: dict[str, str] = {}
    prev_svg_fonttype = plt.rcParams.get("svg.fonttype", "none")
    prev_pdf_fonttype = plt.rcParams.get("pdf.fonttype", 42)
    try:
        plt.rcParams["pdf.fonttype"] = 42
        plt.rcParams["ps.fonttype"] = 42
        for raw_fmt in formats:
            fmt = raw_fmt.strip().lower().lstrip(".")
            out_file = stem_path.with_suffix(f".{fmt}")
            if fmt == "png":
                fig.savefig(
                    out_file,
                    format="png",
                    dpi=dpi,
                    facecolor="#FFFFFF",
                    edgecolor="#FFFFFF",
                    transparent=False,
                )
                if clean_metadata:
                    scrub_png_metadata(out_file, force_rgb=True)
            elif fmt == "svg":
                plt.rcParams["svg.fonttype"] = "path" if word_svg_outlined else "none"
                fig.savefig(
                    out_file,
                    format="svg",
                    facecolor="#FFFFFF",
                    edgecolor="#FFFFFF",
                    transparent=False,
                    metadata={"Creator": "", "Date": None} if clean_metadata else None,
                )
                if clean_metadata:
                    scrub_svg_metadata(out_file)
            elif fmt == "pdf":
                effective_author = os.getenv("ACADEMIC_AUTHOR", "") if author is None else author
                pdf_meta = {"Author": effective_author, "Creator": "", "Producer": ""} if clean_metadata else None
                fig.savefig(
                    out_file,
                    format="pdf",
                    dpi=dpi,
                    facecolor="#FFFFFF",
                    edgecolor="#FFFFFF",
                    transparent=False,
                    metadata=pdf_meta,
                )
                if clean_metadata:
                    scrub_pdf_metadata(out_file, author=effective_author)
            elif fmt in ("tif", "tiff"):
                tmp_png = stem_path.with_suffix("._tmp_tiff_src.png")
                fig.savefig(tmp_png, format="png", dpi=dpi, facecolor="#FFFFFF", transparent=False)
                from PIL import Image
                with Image.open(tmp_png) as im:
                    rgb = im.convert("RGB")
                    rgb.save(out_file, format="TIFF", compression="tiff_lzw", dpi=(dpi, dpi))
                tmp_png.unlink(missing_ok=True)
            else:
                fig.savefig(out_file, format=fmt, dpi=dpi, facecolor="#FFFFFF", transparent=False)
            saved[fmt] = str(out_file)
    finally:
        plt.rcParams["svg.fonttype"] = prev_svg_fonttype
        plt.rcParams["pdf.fonttype"] = prev_pdf_fonttype
    return saved


def audit_figure(
    path: str | Path,
    target_width_mm: float = 89.0,
    journal: str = "nature",
) -> dict[str, Any]:
    """审计 PNG/TIFF/SVG/PDF 成品图的 DPI、像素、Alpha 通道、物理宽度与工具指纹残留。"""
    spec = get_journal_spec(journal)
    p = Path(path)
    issues: list[str] = []
    metrics: dict[str, Any] = {
        "file": str(p),
        "journal": journal,
        "target_width_mm": float(target_width_mm),
    }
    if not p.exists():
        return {"ok": False, "issues": [f"文件不存在: {p}"], "metrics": metrics}

    ext = p.suffix.lower()
    metrics["size_bytes"] = p.stat().st_size

    if ext in (".png", ".tif", ".tiff"):
        from PIL import Image
        with Image.open(p) as im:
            w_px, h_px = im.size
            mode = im.mode
            dpi_tuple = im.info.get("dpi")
            info_keys = list(im.info.keys())
            raw_info_str = json.dumps({k: str(v) for k, v in im.info.items()}, ensure_ascii=False).lower()

        dpi_x = float(dpi_tuple[0]) if dpi_tuple else None
        dpi_y = float(dpi_tuple[1]) if dpi_tuple else None
        effective_dpi = round(w_px / mm_to_inch(target_width_mm), 1) if target_width_mm > 0 else None
        min_dpi = float(spec["min_dpi"])

        metrics.update({
            "width_px": w_px,
            "height_px": h_px,
            "mode": mode,
            "declared_dpi": [dpi_x, dpi_y] if dpi_tuple else None,
            "effective_dpi_at_target_width": effective_dpi,
            "info_keys": info_keys,
        })

        if "A" in mode:
            issues.append(f"图像含透明 Alpha 通道 (mode={mode})，投稿前需转为纯白底 RGB")
        if effective_dpi is not None and effective_dpi < min_dpi:
            issues.append(f"按目标宽度 {target_width_mm} mm 计算等效 DPI={effective_dpi}，低于 {journal} 最低要求 {min_dpi}")
        if dpi_x is not None and dpi_x < min_dpi:
            issues.append(f"文件头声明 DPI={dpi_x}，低于 {journal} 最低要求 {min_dpi}")
        if any(k.lower() in ("software", "description", "comment", "author") for k in info_keys):
            issues.append(f"残留图片文本元数据字段: {info_keys}")
        if "matplotlib" in raw_info_str:
            issues.append("图片元数据中检测到 matplotlib 指纹")

    elif ext == ".svg":
        txt = p.read_text(encoding="utf-8", errors="replace")
        has_meta = "<metadata>" in txt.lower()
        has_mpl = "matplotlib" in txt.lower()
        has_text_nodes = bool(re.search(r"<text\b", txt))
        metrics.update({
            "has_metadata_tag": has_meta,
            "has_matplotlib_token": has_mpl,
            "has_editable_text_nodes": has_text_nodes,
        })
        if has_meta or has_mpl:
            issues.append("SVG 仍残留 <metadata> 或 matplotlib 注释/ID 前缀")

    elif ext == ".pdf":
        raw = p.read_bytes()
        tool_hits = [tok.decode("ascii") for tok in (b"Matplotlib", b"matplotlib", b"PyMuPDF", b"MuPDF", b"ReportLab", b"LibreOffice") if tok in raw]
        metrics["raw_tool_hits"] = tool_hits
        if tool_hits:
            issues.append(f"PDF 原始字节残留生成工具指纹: {tool_hits}")
        if importlib.util.find_spec("fitz") is not None:
            import fitz
            doc = fitz.open(p)
            page = doc[0]
            w_mm = round(page.rect.width * 25.4 / 72.0, 2)
            h_mm = round(page.rect.height * 25.4 / 72.0, 2)
            fonts = sorted({f[3] for f in page.get_fonts()})
            meta = doc.metadata or {}
            doc.close()
            metrics.update({
                "pdf_width_mm": w_mm,
                "pdf_height_mm": h_mm,
                "fonts": fonts,
                "pdf_metadata": meta,
            })
            if abs(w_mm - target_width_mm) > 3.0:
                issues.append(f"PDF 页面宽度 {w_mm} mm 与目标宽度 {target_width_mm} mm 偏差超过 3 mm")
            if meta.get("creator") or meta.get("producer"):
                issues.append(f"PDF 元数据 Creator/Producer 未清空: creator={meta.get('creator')}, producer={meta.get('producer')}")
    else:
        issues.append(f"暂不支持审计该文件格式: {ext}")

    # 给出物理缩放与等效字号参考提示
    metrics["font_floor_hint"] = (
        f"当前期刊要求最小印刷字号 >= {spec['min_font_pt']} pt；"
        f"若插图按物理宽度 {target_width_mm} mm 排版且绘图画布宽即设为 {target_width_mm} mm，字号可直接按 1:1 pt 控制。"
    )
    return {"ok": len(issues) == 0, "issues": issues, "metrics": metrics}


def write_validation_json(
    out_path: str | Path,
    metrics: dict[str, Any],
    backend: str = "python",
    notes: list[str] | str | None = None,
) -> str:
    """生成符合双轨复刻契约的 validation.json 验收记录。"""
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    origin_spec = importlib.util.find_spec("originpro") is not None
    payload = {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "backend": backend,
        "originpro_package_available": origin_spec,
        "metrics": metrics,
        "notes": notes if notes is not None else [],
    }
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(p)


def run_demo(out_dir: str | Path, journal: str = "nature") -> dict[str, Any]:
    """生成机械工程仿真与实验对照示例双子图，执行全格式导出、审计并写出 validation.json。"""
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    spec = apply_journal_style(journal=journal, chinese=False, usetex=False, palette="okabe_ito")
    width_mm = float(spec["double_col_mm"])
    height_mm = width_mm * 0.42

    rng = np.random.default_rng(20261128)
    t = np.linspace(0.0, 0.8, 160)
    theta_sim = 120.0 * (1.0 - np.exp(-5.5 * t) * (np.cos(14.0 * t) + 0.35 * np.sin(14.0 * t)))
    t_exp = np.linspace(0.02, 0.78, 14)
    theta_exp_mean = 120.0 * (1.0 - np.exp(-5.5 * t_exp) * (np.cos(14.0 * t_exp) + 0.35 * np.sin(14.0 * t_exp))) + rng.normal(0.0, 2.2, size=t_exp.size)
    theta_exp_sd = np.full_like(t_exp, 3.8) + rng.uniform(0.0, 1.5, size=t_exp.size)

    labels_g = ["Baseline", "PD42S1-Tuned", "Feedforward"]
    err_samples = [
        rng.normal(6.8, 0.9, size=8),
        rng.normal(2.9, 0.5, size=8),
        rng.normal(1.6, 0.35, size=8),
    ]

    fig, axes = plt.subplots(
        1, 2,
        figsize=(mm_to_inch(width_mm), mm_to_inch(height_mm)),
        layout="constrained",
    )

    ax1 = axes[0]
    ax1.plot(t, theta_sim, color=OKABE_ITO_ON_WHITE[0], linestyle="-", label="ODE simulation")
    ax1.errorbar(
        t_exp, theta_exp_mean, yerr=theta_exp_sd,
        fmt="o", color=OKABE_ITO_ON_WHITE[1], markersize=3.2,
        elinewidth=0.7, capsize=1.8, label="Experiment (mean ± SD, n=5)",
    )
    ax1.axhline(120.0, color="#767676", linestyle="--", linewidth=0.65, label="Target 120 deg")
    ax1.set_xlabel("Time (s)")
    ax1.set_ylabel("Joint pitch angle (deg)")
    ax1.set_xlim(0.0, 0.82)
    ax1.set_ylim(0.0, 155.0)
    clean_axes(ax1)
    ax1.legend(loc="lower right")
    ax1.text(-0.14, 1.04, "a", transform=ax1.transAxes, fontsize=spec["panel_tag_size_pt"], fontweight="bold")

    ax2 = axes[1]
    means = [float(np.mean(s)) for s in err_samples]
    sds = [float(np.std(s, ddof=1)) for s in err_samples]
    bar_colors = ["#94A3B8", OKABE_ITO_ON_WHITE[2], OKABE_ITO_ON_WHITE[0]]
    x_pos = np.arange(len(labels_g))
    ax2.bar(x_pos, means, width=0.52, color=bar_colors, edgecolor="#1E293B", linewidth=0.5, zorder=2)
    ax2.errorbar(x_pos, means, yerr=sds, fmt="none", ecolor="#111111", elinewidth=0.75, capsize=2.2, zorder=3)
    for idx, s in enumerate(err_samples):
        jitter = rng.uniform(-0.10, 0.10, size=s.size)
        ax2.scatter(np.full(s.size, idx) + jitter, s, s=10, color="#111111", alpha=0.75, zorder=4)
        ax2.text(idx, 0.25, f"n={s.size}", ha="center", va="bottom", fontsize=5.5, color="#FFFFFF", fontweight="bold", zorder=5)
    ax2.set_xticks(x_pos)
    ax2.set_xticklabels(labels_g)
    ax2.set_ylabel("Tracking RMSE (deg)")
    ax2.set_ylim(0.0, 9.5)
    clean_axes(ax2, grid_axis="y")
    ax2.text(-0.14, 1.04, "b", transform=ax2.transAxes, fontsize=spec["panel_tag_size_pt"], fontweight="bold")

    saved = save_publication_figure(
        fig,
        out_path / "demo_mech_fig",
        journal=journal,
        target_width_mm=width_mm,
        formats=("png", "svg", "pdf"),
        word_svg_outlined=False,
        dpi=int(spec["preferred_dpi"]),
        clean_metadata=True,
    )
    plt.close(fig)

    audit_results = {
        fmt: audit_figure(fpath, target_width_mm=width_mm, journal=journal)
        for fmt, fpath in saved.items()
    }
    all_ok = all(r["ok"] for r in audit_results.values())
    val_path = write_validation_json(
        out_path / "validation.json",
        metrics={
            "demo_mode": "synthetic_validation_sample",
            "journal": journal,
            "target_width_mm": width_mm,
            "outputs": saved,
            "audit": audit_results,
            "all_passed": all_ok,
        },
        backend="python",
        notes=[
            "示例图采用合成仿真与实验误差数据，仅用于工程管线冒烟验证，非实测实验数据。",
            "已启用无水印 RGB PNG、可编辑文本 SVG 与 Type 42 字体 PDF 导出，并执行元数据清洗。",
        ],
    )
    return {"saved": saved, "audit": audit_results, "validation_json": val_path, "all_passed": all_ok}


def _build_cli() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="双轨顶刊科研绘图与审计工具")
    sub = parser.add_subparsers(dest="command", required=True)

    p_audit = sub.add_parser("audit", help="审计单张导出图表是否满足期刊物理规格与去痕要求")
    p_audit.add_argument("file", help="待审计的 PNG/TIFF/SVG/PDF 路径")
    p_audit.add_argument("--journal", default="nature", choices=sorted(JOURNAL_SPECS.keys()))
    p_audit.add_argument("--width-mm", type=float, default=89.0, dest="width_mm")

    p_demo = sub.add_parser("demo", help="生成机械工程仿真与实验对照示例多子图并产出 validation.json")
    p_demo.add_argument("--out-dir", required=True, dest="out_dir")
    p_demo.add_argument("--journal", default="nature", choices=sorted(JOURNAL_SPECS.keys()))
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = _build_cli().parse_args(argv)
    if args.command == "audit":
        res = audit_figure(args.file, target_width_mm=args.width_mm, journal=args.journal)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1
    if args.command == "demo":
        res = run_demo(args.out_dir, journal=args.journal)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["all_passed"] else 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
