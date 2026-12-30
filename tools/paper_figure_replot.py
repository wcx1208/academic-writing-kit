#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""顶刊论文插图风格提取、防造假规范解析与双轨一键复刻引擎。

整合以下工作区资产：
1. PyMuPDF (fitz) + Pillow + NumPy：PDF 含图页自动定位与 300 DPI 提取、真实像素色彩聚类、WCAG 与色盲安全审计；
2. editaplot-ref (hang-jin/editaplot)：内置 10 套中文科研绘图参考色板与 ReferenceFigureSpec 反造假规范；
3. originplot-skill (deliuou/originplot-skill)：生成兼容 FIGURESPEC_PROTOCOL.md 的声明式 FigureSpec YAML；
4. mpl_academic_style.py：按 Nature/Science/Cell/IEEE/ASME/Elsevier/中文机械规范导出 4 件套并执行元数据去痕与物理审计。
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import sys
from typing import Any

import fitz  # PyMuPDF
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image
import yaml

TOOLS_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = TOOLS_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import mpl_academic_style as mas  # noqa: E402

DEFAULT_PALETTE_CATALOG = Path(os.getenv("ACADEMIC_PALETTE_CATALOG", "")) if os.getenv("ACADEMIC_PALETTE_CATALOG") else None

BUILTIN_PALETTES: list[dict[str, Any]] = [
    {
        "palette_id": "okabe_ito",
        "name_zh": "Okabe-Ito 色盲安全高对比",
        "name_en": "Okabe-Ito High Contrast",
        "foreground_colors": ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#000000"],
        "all_colors": ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#000000"],
        "background": "#FFFFFF",
        "neutral_text": "#1E293B",
        "allowed_modes": ["light"],
        "recommended_charts": ["line", "scatter", "bar"],
        "max_qualitative_categories": 6,
        "cvd_risk": "low",
        "grayscale_risk": "low",
    },
    {
        "palette_id": "nature_editorial",
        "name_zh": "Nature 蓝红青紫经典",
        "name_en": "Nature Editorial Classic",
        "foreground_colors": ["#0F4D92", "#B64342", "#42949E", "#9A4D8E", "#4D4D4D"],
        "all_colors": ["#0F4D92", "#B64342", "#42949E", "#9A4D8E", "#4D4D4D", "#3775BA"],
        "background": "#FFFFFF",
        "neutral_text": "#272727",
        "allowed_modes": ["light"],
        "recommended_charts": ["line", "scatter", "bar"],
        "max_qualitative_categories": 5,
        "cvd_risk": "low",
        "grayscale_risk": "low",
    },
    {
        "palette_id": "mech_semantic",
        "name_zh": "工程语义蓝橙绿红",
        "name_en": "Engineering Semantic",
        "foreground_colors": ["#0E6BA8", "#D97706", "#059669", "#C83E37", "#64748B"],
        "all_colors": ["#0E6BA8", "#D97706", "#059669", "#C83E37", "#64748B", "#1E293B"],
        "background": "#FFFFFF",
        "neutral_text": "#1E293B",
        "allowed_modes": ["light"],
        "recommended_charts": ["line", "bar", "grouped_bar"],
        "max_qualitative_categories": 5,
        "cvd_risk": "medium",
        "grayscale_risk": "low",
    },
]

LINE_STYLES_CYCLE = ["-", "--", "-.", ":"]
MARKERS_CYCLE = ["o", "s", "^", "D", "v", "P"]


def _configure_utf8_stdio() -> None:
    """确保 Windows 控制台标准输出正常显示中文。"""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _sha256_file(path: Path) -> str:
    """计算文件 SHA-256 摘要。"""
    h = hashlib.sha256()
    with open(path, "rb") as fp:
        for chunk in iter(lambda: fp.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    """将 #RRGGBB 转为 (R, G, B) 元组。"""
    s = hex_color.strip().lstrip("#")
    if len(s) != 6:
        return (0, 0, 0)
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def _rgb_to_hex(rgb: tuple[int, int, int] | np.ndarray) -> str:
    """将 RGB 数值转为标准大写 #RRGGBB。"""
    r, g, b = (max(0, min(255, int(round(v)))) for v in rgb[:3])
    return f"#{r:02X}{g:02X}{b:02X}"


def _srgb_channel_to_linear(c: float) -> float:
    """WCAG 2.1 sRGB 单通道线性化。"""
    c_norm = c / 255.0
    if c_norm <= 0.03928:
        return c_norm / 12.92
    return ((c_norm + 0.055) / 1.055) ** 2.4


def relative_luminance(rgb: tuple[int, int, int]) -> float:
    """计算 RGB 颜色的 WCAG 相对亮度 [0, 1]。"""
    r, g, b = (_srgb_channel_to_linear(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio_on_white(rgb: tuple[int, int, int]) -> float:
    """计算颜色在纯白背景 (#FFFFFF) 下的 WCAG 对比度。"""
    lum = relative_luminance(rgb)
    return round((1.0 + 0.05) / (lum + 0.05), 2)


def _simulate_cvd_rgb(rgb: tuple[int, int, int], mode: str = "deutan") -> np.ndarray:
    """基于 Machado 近似线性变换评估红/绿色盲视角下的 RGB。"""
    lin = np.array([_srgb_channel_to_linear(v) for v in rgb], dtype=float)
    if mode == "protan":
        mat = np.array([
            [0.152286, 1.052583, -0.204868],
            [0.114503, 0.786281, 0.099216],
            [-0.003882, -0.048116, 1.051998],
        ])
    else:  # deutan
        mat = np.array([
            [0.367322, 0.860646, -0.227968],
            [0.280085, 0.672501, 0.047413],
            [-0.011820, 0.042940, 0.968881],
        ])
    sim_lin = np.clip(mat @ lin, 0.0, 1.0)
    # 近似还原至 sRGB 0-255 以便计算直观色差
    sim_srgb = np.where(
        sim_lin <= 0.0031308,
        sim_lin * 12.92,
        1.055 * (sim_lin ** (1.0 / 2.4)) - 0.055,
    )
    return np.clip(sim_srgb * 255.0, 0.0, 255.0)


def _perceptual_rgb_dist(rgb1: tuple[int, int, int] | np.ndarray, rgb2: tuple[int, int, int] | np.ndarray) -> float:
    """计算加权感知 RGB 色距（redmean 近似，0-765 量纲）。"""
    r1, g1, b1 = float(rgb1[0]), float(rgb1[1]), float(rgb1[2])
    r2, g2, b2 = float(rgb2[0]), float(rgb2[1]), float(rgb2[2])
    rmean = 0.5 * (r1 + r2)
    dr, dg, db = r1 - r2, g1 - g2, b1 - b2
    return math.sqrt((2.0 + rmean / 256.0) * dr * dr + 4.0 * dg * dg + (2.0 + (255.0 - rmean) / 256.0) * db * db)


def _darken_for_white_contrast(rgb: tuple[int, int, int], min_contrast: float = 3.0) -> tuple[int, int, int]:
    """若颜色在白底上过浅，按比例加深亮度直至满足最小对比度。"""
    cur = np.array(rgb, dtype=float)
    for _ in range(25):
        if contrast_ratio_on_white((int(cur[0]), int(cur[1]), int(cur[2]))) >= min_contrast:
            break
        cur = cur * 0.88
    return (int(round(cur[0])), int(round(cur[1])), int(round(cur[2])))


def load_editaplot_palettes(catalog_path: Path | None = None) -> list[dict[str, Any]]:
    """读取可选外部色板库 JSON；未配置时回退至内置色盲安全科研色板。"""
    path = catalog_path or DEFAULT_PALETTE_CATALOG
    if not path or not path.is_file():
        return list(BUILTIN_PALETTES)
    raw = json.loads(path.read_text(encoding="utf-8"))
    palettes: list[dict[str, Any]] = []
    for item in raw.get("palettes", []):
        bg_hex = str(item.get("background", "#FFFFFF")).upper()
        # 过滤背景色和极浅辅助底色，保留可用于前景曲线/柱状的主色序列
        fg_colors: list[str] = []
        for hx in item.get("colors", []):
            hx_u = str(hx).upper()
            if hx_u == bg_hex:
                continue
            rgb = _hex_to_rgb(hx_u)
            if relative_luminance(rgb) > 0.86:
                continue
            fg_colors.append(hx_u)
        palettes.append({
            "palette_id": item.get("palette_id", ""),
            "name_zh": item.get("name_zh", ""),
            "name_en": item.get("name_en", ""),
            "foreground_colors": fg_colors or [str(c).upper() for c in item.get("colors", [])[:5]],
            "all_colors": [str(c).upper() for c in item.get("colors", [])],
            "background": bg_hex,
            "neutral_text": str(item.get("neutral_text", "#1E293B")).upper(),
            "allowed_modes": item.get("allowed_modes", []),
            "recommended_charts": item.get("recommended_charts", []),
            "max_qualitative_categories": int(item.get("max_qualitative_categories", 5)),
            "cvd_risk": item.get("cvd_risk", "medium"),
            "grayscale_risk": item.get("grayscale_risk", "medium"),
        })
    return palettes


def _kmeans_weighted(pixels: np.ndarray, weights: np.ndarray, k: int, max_iter: int = 30, seed: int = 2026) -> tuple[np.ndarray, np.ndarray]:
    """纯 NumPy 实现确定性加权 k-means++ 色彩聚类。"""
    n = pixels.shape[0]
    if n <= k:
        return pixels.copy(), np.arange(n)

    rng = np.random.default_rng(seed)
    centers = np.zeros((k, 3), dtype=float)
    # 首个质心选权重最大者，保证结果高度确定性
    first_idx = int(np.argmax(weights))
    centers[0] = pixels[first_idx]

    dist_sq = np.sum((pixels - centers[0]) ** 2, axis=1)
    for c_idx in range(1, k):
        weighted_d = dist_sq * weights
        total = float(np.sum(weighted_d))
        if total <= 1e-12:
            pick = int(rng.integers(0, n))
        else:
            probs = weighted_d / total
            pick = int(rng.choice(n, p=probs))
        centers[c_idx] = pixels[pick]
        new_d = np.sum((pixels - centers[c_idx]) ** 2, axis=1)
        dist_sq = np.minimum(dist_sq, new_d)

    labels = np.zeros(n, dtype=int)
    for _ in range(max_iter):
        dists = np.sum((pixels[:, None, :] - centers[None, :, :]) ** 2, axis=2)
        new_labels = np.argmin(dists, axis=1)
        if np.array_equal(new_labels, labels) and _ > 0:
            break
        labels = new_labels
        for c_idx in range(k):
            mask = labels == c_idx
            if np.any(mask):
                w_sub = weights[mask][:, None]
                centers[c_idx] = np.sum(pixels[mask] * w_sub, axis=0) / np.sum(w_sub)
    return centers, labels


def extract_dominant_palette(img_path: Path, n_colors: int = 5) -> dict[str, Any]:
    """从参考图像中剔除白底、浅色网格及中性灰黑文字后，聚类提取主曲线/主色阶色板。"""
    with Image.open(img_path) as im:
        orig_w, orig_h = im.size
        rgb_im = im.convert("RGB")
        max_side = max(orig_w, orig_h)
        # 保留足够分辨率（960 px），防止顶刊细曲线和散点在降采样时失真
        if max_side > 960:
            scale = 960.0 / float(max_side)
            rgb_im = rgb_im.resize((max(1, int(orig_w * scale)), max(1, int(orig_h * scale))), Image.Resampling.BILINEAR)
        arr = np.asarray(rgb_im, dtype=float)

    flat = arr.reshape(-1, 3)
    total_px = float(flat.shape[0])
    max_c = np.max(flat, axis=1)
    min_c = np.min(flat, axis=1)
    chroma = max_c - min_c
    mean_c = np.mean(flat, axis=1)

    white_mask = (min_c > 228.0) | ((mean_c > 222.0) & (chroma < 26.0))
    gray_grid_mask = (~white_mask) & (chroma < 26.0) & (mean_c >= 110.0)
    dark_ink_mask = (~white_mask) & (chroma < 28.0) & (mean_c < 110.0)

    white_ratio = round(float(np.sum(white_mask)) / total_px, 4)
    grid_gray_ratio = round(float(np.sum(gray_grid_mask)) / total_px, 4)

    if np.any(dark_ink_mask):
        ink_rgb = np.median(flat[dark_ink_mask], axis=0)
        neutral_ink_hex = _rgb_to_hex(ink_rgb)
    else:
        neutral_ink_hex = "#1E293B"

    # 仅保留高饱和且具有足够白底对比度的实体数据前景像素（剔除极浅粉/浅灰参考虚线）
    color_mask = (~white_mask) & (chroma >= 34.0) & (mean_c <= 212.0)
    color_px = flat[color_mask]
    color_chroma = chroma[color_mask]

    extracted_hexes: list[str] = []
    cluster_details: list[dict[str, Any]] = []

    if color_px.shape[0] >= 20:
        # 采样上限控制在 40000 像素以内兼顾速度与精度
        if color_px.shape[0] > 40000:
            step = max(1, color_px.shape[0] // 40000)
            color_px = color_px[::step]
            color_chroma = color_chroma[::step]

        k_init = min(12, max(n_colors + 5, 8), color_px.shape[0])
        weights = np.power(np.clip(color_chroma, 1.0, 255.0), 1.4)
        centers, labels = _kmeans_weighted(color_px, weights, k=k_init)

        raw_clusters: list[dict[str, Any]] = []
        for idx in range(k_init):
            mask = labels == idx
            cnt = int(np.sum(mask))
            if cnt == 0:
                continue
            c_rgb = centers[idx]
            c_chroma = float(np.max(c_rgb) - np.min(c_rgb))
            c_tuple = (int(round(c_rgb[0])), int(round(c_rgb[1])), int(round(c_rgb[2])))
            if c_chroma < 28.0 or contrast_ratio_on_white(c_tuple) < 2.0:
                continue
            raw_clusters.append({
                "rgb": c_rgb,
                "count": cnt,
                "score": float(cnt) * (0.5 + 0.5 * (c_chroma / 255.0)),
            })

        raw_clusters.sort(key=lambda x: x["score"], reverse=True)
        merged: list[dict[str, Any]] = []
        for cand in raw_clusters:
            if cand["count"] < max(8, int(color_px.shape[0] * 0.01)) and len(merged) >= 3:
                continue
            too_close = False
            for existing in merged:
                if _perceptual_rgb_dist(cand["rgb"], existing["rgb"]) < 105.0:
                    too_close = True
                    break
            if not too_close:
                merged.append(cand)
            if len(merged) >= n_colors:
                break

        for item in merged:
            rgb_tuple = (int(round(item["rgb"][0])), int(round(item["rgb"][1])), int(round(item["rgb"][2])))
            hx = _rgb_to_hex(rgb_tuple)
            adj_rgb = _darken_for_white_contrast(rgb_tuple, min_contrast=3.0)
            adj_hx = _rgb_to_hex(adj_rgb)
            extracted_hexes.append(adj_hx)
            cluster_details.append({
                "raw_hex": hx,
                "contrast_adjusted_hex": adj_hx,
                "pixel_count": item["count"],
                "share_of_colored_pixels": round(item["count"] / float(color_px.shape[0]), 4),
                "contrast_on_white_raw": contrast_ratio_on_white(rgb_tuple),
                "contrast_on_white_adjusted": contrast_ratio_on_white(adj_rgb),
            })

    # 若原图为纯黑白灰单色出版图，回退至深黑+高对比安全色提示
    if not extracted_hexes:
        extracted_hexes = list(mas.OKABE_ITO_ON_WHITE[:n_colors])
        for hx in extracted_hexes:
            rgb_t = _hex_to_rgb(hx)
            cluster_details.append({
                "raw_hex": hx,
                "contrast_adjusted_hex": hx,
                "pixel_count": 0,
                "share_of_colored_pixels": 0.0,
                "contrast_on_white_raw": contrast_ratio_on_white(rgb_t),
                "contrast_on_white_adjusted": contrast_ratio_on_white(rgb_t),
                "note": "原图未检出高饱和彩色系列，回退至 Okabe-Ito 白底高对比安全色板",
            })

    return {
        "orig_size_px": [orig_w, orig_h],
        "aspect_ratio": round(orig_w / float(orig_h), 3) if orig_h > 0 else 1.33,
        "white_bg_ratio": white_ratio,
        "gray_grid_ratio": grid_gray_ratio,
        "neutral_ink_hex": neutral_ink_hex,
        "extracted_hex_palette": extracted_hexes,
        "cluster_details": cluster_details,
    }


def audit_palette_accessibility(hex_list: list[str]) -> dict[str, Any]:
    """审计色板的白底对比度与红/绿色盲视角最小色差。"""
    rgbs = [_hex_to_rgb(hx) for hx in hex_list]
    contrasts = {hx: contrast_ratio_on_white(rgb) for hx, rgb in zip(hex_list, rgbs)}
    min_contrast = min(contrasts.values()) if contrasts else 0.0

    min_deutan_dist = 999.0
    min_protan_dist = 999.0
    if len(rgbs) >= 2:
        deutan_rgbs = [_simulate_cvd_rgb(rgb, "deutan") for rgb in rgbs]
        protan_rgbs = [_simulate_cvd_rgb(rgb, "protan") for rgb in rgbs]
        for i in range(len(rgbs)):
            for j in range(i + 1, len(rgbs)):
                d_dist = _perceptual_rgb_dist(deutan_rgbs[i], deutan_rgbs[j])
                p_dist = _perceptual_rgb_dist(protan_rgbs[i], protan_rgbs[j])
                min_deutan_dist = min(min_deutan_dist, d_dist)
                min_protan_dist = min(min_protan_dist, p_dist)
    else:
        min_deutan_dist = 255.0
        min_protan_dist = 255.0

    min_cvd = round(min(min_deutan_dist, min_protan_dist), 1)
    if min_cvd >= 95.0:
        cvd_risk = "low"
    elif min_cvd >= 55.0:
        cvd_risk = "medium"
    else:
        cvd_risk = "high"

    return {
        "contrast_on_white": contrasts,
        "min_contrast_on_white": round(min_contrast, 2),
        "contrast_ok": min_contrast >= 3.0,
        "min_cvd_pair_distance": min_cvd,
        "cvd_risk": cvd_risk,
        "requires_redundant_encoding": True,
    }


def match_editaplot_palettes(
    extracted_hexes: list[str],
    catalog_palettes: list[dict[str, Any]],
    top_k: int = 2,
) -> list[dict[str, Any]]:
    """计算提取主色板与 editaplot-ref 中文顶刊色板库的双向感知色距，返回最接近的推荐。"""
    if not extracted_hexes or not catalog_palettes:
        return []
    src_rgbs = [_hex_to_rgb(hx) for hx in extracted_hexes]
    scored: list[dict[str, Any]] = []
    for pal in catalog_palettes:
        tgt_hexes = pal.get("foreground_colors", [])
        if not tgt_hexes:
            continue
        tgt_rgbs = [_hex_to_rgb(hx) for hx in tgt_hexes]
        d_src_to_tgt = [min(_perceptual_rgb_dist(s, t) for t in tgt_rgbs) for s in src_rgbs]
        d_tgt_to_src = [min(_perceptual_rgb_dist(t, s) for s in src_rgbs) for t in tgt_rgbs[:len(src_rgbs)]]
        sym_dist = 0.65 * (sum(d_src_to_tgt) / len(d_src_to_tgt)) + 0.35 * (sum(d_tgt_to_src) / len(d_tgt_to_src))
        scored.append({
            "palette_id": pal["palette_id"],
            "name_zh": pal["name_zh"],
            "name_en": pal["name_en"],
            "colors": pal["foreground_colors"],
            "neutral_text": pal["neutral_text"],
            "cvd_risk": pal["cvd_risk"],
            "grayscale_risk": pal["grayscale_risk"],
            "distance_score": round(sym_dist, 2),
        })
    scored.sort(key=lambda x: x["distance_score"])
    return scored[:top_k]


# ---------------------------------------------------------------------------
# 子命令 1: extract
# ---------------------------------------------------------------------------

def _score_pdf_page(page: fitz.Page) -> dict[str, Any]:
    """评估 PDF 单页含图密度与主图边界框。"""
    rect = page.rect
    page_area = max(1.0, rect.width * rect.height)
    drawings = page.get_drawings()
    images = page.get_image_info(xrefs=True)
    text = page.get_text("text")

    cap_matches = re.findall(r"(Extended Data Fig\.?\s*\d+|Fig\.?\s*\d+|Figure\s+\d+|图\s*\d+)", text)
    graphic_boxes: list[fitz.Rect] = []
    img_area = 0.0
    for im in images:
        bbox = fitz.Rect(im["bbox"])
        area = bbox.width * bbox.height
        # 过滤微小 logo/icon 图标
        if area / page_area > 0.008 and bbox.y0 > rect.height * 0.04 and bbox.y1 < rect.height * 0.96:
            img_area += area
            graphic_boxes.append(bbox)

    draw_boxes: list[fitz.Rect] = []
    for d in drawings:
        r = d.get("rect")
        if r is None:
            continue
        dr = fitz.Rect(r)
        # 排除整页页眉横线或页框线
        if dr.width > rect.width * 0.96 and dr.height < 4.0:
            continue
        if dr.y0 < rect.height * 0.05 or dr.y1 > rect.height * 0.95:
            continue
        if dr.width * dr.height > 4.0:
            draw_boxes.append(dr)

    # 聚合图像区域供可选裁剪使用
    union_rect: fitz.Rect | None = None
    all_boxes = graphic_boxes + (draw_boxes if len(draw_boxes) >= 12 else [])
    if all_boxes:
        union_rect = fitz.Rect(all_boxes[0])
        for b in all_boxes[1:]:
            union_rect.include_rect(b)
        pad = 12.0
        union_rect = fitz.Rect(
            max(rect.x0, union_rect.x0 - pad),
            max(rect.y0, union_rect.y0 - pad),
            min(rect.x1, union_rect.x1 + pad),
            min(rect.y1, union_rect.y1 + pad),
        )

    union_ratio = (union_rect.width * union_rect.height / page_area) if union_rect else 0.0
    score = len(drawings) * 0.35 + len(images) * 18.0 + (img_area / page_area) * 120.0 + len(cap_matches) * 15.0
    return {
        "page_num": page.number + 1,
        "drawings_count": len(drawings),
        "images_count": len(images),
        "caption_hits": cap_matches[:6],
        "score": round(score, 2),
        "union_ratio": round(union_ratio, 3),
        "union_rect": [round(v, 2) for v in (union_rect.x0, union_rect.y0, union_rect.x1, union_rect.y1)] if union_rect else None,
    }


def cmd_extract(args: argparse.Namespace) -> int:
    """从顶刊 PDF 自动定位含图页并导出 300 DPI 纯白底参考图与可选裁剪图。"""
    pdf_path = Path(args.paper_pdf).resolve()
    if not pdf_path.is_file():
        print(json.dumps({"ok": False, "error": f"PDF 文件不存在: {pdf_path}"}, ensure_ascii=False))
        return 1

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    dpi = int(args.dpi)

    doc = fitz.open(str(pdf_path))
    try:
        total_pages = len(doc)
        page_stats = [_score_pdf_page(doc[i]) for i in range(total_pages)]

        if args.pages:
            selected_nums = [int(p.strip()) for p in args.pages.split(",") if p.strip()]
            selected_nums = [p for p in selected_nums if 1 <= p <= total_pages]
        else:
            candidates = [s for s in page_stats if s["drawings_count"] >= 20 or s["images_count"] >= 1 or s["caption_hits"]]
            candidates.sort(key=lambda x: x["score"], reverse=True)
            selected_nums = [c["page_num"] for c in candidates[: int(args.max_pages)]]
            selected_nums.sort()

        extracted_items: list[dict[str, Any]] = []
        for pno in selected_nums:
            page = doc[pno - 1]
            stat = page_stats[pno - 1]
            full_png = out_dir / f"{pdf_path.stem}_p{pno:02d}_{dpi}dpi.png"
            pix = page.get_pixmap(dpi=dpi, alpha=False)
            pix.save(str(full_png))
            mas.scrub_png_metadata(full_png, force_rgb=True)

            item: dict[str, Any] = {
                "page_num": pno,
                "full_page_png": str(full_png),
                "width_px": pix.width,
                "height_px": pix.height,
                "dpi": dpi,
                "sha256": _sha256_file(full_png),
                "drawings_count": stat["drawings_count"],
                "images_count": stat["images_count"],
                "caption_hits": stat["caption_hits"],
                "score": stat["score"],
            }

            if args.crop and stat["union_rect"] is not None and 0.12 <= stat["union_ratio"] <= 0.90:
                clip = fitz.Rect(*stat["union_rect"])
                crop_png = out_dir / f"{pdf_path.stem}_p{pno:02d}_figcrop_{dpi}dpi.png"
                cpix = page.get_pixmap(dpi=dpi, clip=clip, alpha=False)
                cpix.save(str(crop_png))
                mas.scrub_png_metadata(crop_png, force_rgb=True)
                item["figcrop_png"] = str(crop_png)
                item["figcrop_size_px"] = [cpix.width, cpix.height]
                item["figcrop_sha256"] = _sha256_file(crop_png)

            extracted_items.append(item)
    finally:
        doc.close()

    manifest = {
        "schema_version": "1.0",
        "source_pdf_name": pdf_path.name,
        "total_pages": total_pages,
        "dpi": dpi,
        "extracted_count": len(extracted_items),
        "extracted_pages": extracted_items,
        "note": "参考图仅用于视觉风格对齐与版式解构，严禁逆向提取或复制原图实验数据与文字。",
    }
    manifest_path = out_dir / "extract_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "manifest": str(manifest_path), **manifest}, ensure_ascii=False, indent=2))
    return 0


# ---------------------------------------------------------------------------
# 子命令 2: analyze-style
# ---------------------------------------------------------------------------

def cmd_analyze_style(args: argparse.Namespace) -> int:
    """解析参考图像素主色调、色盲审计、推荐 editaplot 色板并输出防造假 ReferenceFigureSpec JSON。"""
    ref_path = Path(args.ref_image).resolve()
    if not ref_path.is_file():
        print(json.dumps({"ok": False, "error": f"参考图不存在: {ref_path}"}, ensure_ascii=False))
        return 1

    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    color_info = extract_dominant_palette(ref_path, n_colors=int(args.n_colors))
    access_audit = audit_palette_accessibility(color_info["extracted_hex_palette"])
    catalog_path = Path(args.palette_catalog).resolve() if args.palette_catalog else None
    catalog_palettes = load_editaplot_palettes(catalog_path)
    recommended_palettes = match_editaplot_palettes(color_info["extracted_hex_palette"], catalog_palettes, top_k=2)

    aspect = float(color_info["aspect_ratio"])
    recommended_column = "double_col" if aspect >= 1.55 else "single_col"
    has_light_grid = color_info["gray_grid_ratio"] > 0.025

    spec: dict[str, Any] = {
        "schema_version": "1.0",
        "spec_type": "ReferenceFigureSpec",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "reference_meta": {
            "filename": ref_path.name,
            "media_type": f"image/{ref_path.suffix.lstrip('.').lower()}",
            "dimensions_px": color_info["orig_size_px"],
            "byte_size": ref_path.stat().st_size,
            "sha256": _sha256_file(ref_path),
        },
        "panel_layout": {
            "aspect_ratio": aspect,
            "recommended_column_tier": recommended_column,
            "estimated_white_bg_ratio": color_info["white_bg_ratio"],
            "panel_count_hint": 2 if aspect >= 1.75 else 1,
        },
        "mark_and_encoding_grammar": {
            "supports_line_and_marker": True,
            "redundant_encoding_required": True,
            "recommended_linestyles": LINE_STYLES_CYCLE,
            "recommended_markers": MARKERS_CYCLE,
        },
        "style_tokens": {
            "extracted_hex_palette": color_info["extracted_hex_palette"],
            "neutral_ink_hex": color_info["neutral_ink_hex"],
            "cluster_details": color_info["cluster_details"],
            "cvd_and_luminance_audit": access_audit,
            "recommended_editaplot_palettes": recommended_palettes,
            "axes_style_suggestion": {
                "spines_top_right": False,
                "tick_direction": "out",
                "subtle_grid": has_light_grid,
                "legend_frame": False,
            },
        },
        "text_roles": {
            "roles_only": ["axis_title", "tick_label", "legend", "panel_tag"],
            "source_text_copied": False,
        },
        "anti_fabrication_guard": {
            "compliance_standard": "editaplot/references/reference-figures.md",
            "reverse_engineer_data": False,
            "copy_reference_values": False,
            "copy_reference_labels": False,
            "embed_reference_bitmap": False,
            "note": "仅提取配色、画幅纵横比与坐标轴视觉语法，所有曲线与数值均严格来源于用户自有数据文件。",
        },
    }

    out_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "style_spec_path": str(out_path), **spec}, ensure_ascii=False, indent=2))
    return 0


# ---------------------------------------------------------------------------
# 子命令 3: replot
# ---------------------------------------------------------------------------

def _load_tabular_data(data_path: Path) -> pd.DataFrame:
    """只读加载 CSV 或 XLSX 实验数据表。"""
    ext = data_path.suffix.lower()
    if ext == ".csv":
        for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
            try:
                return pd.read_csv(data_path, encoding=enc)
            except UnicodeDecodeError:
                continue
        raise ValueError(f"无法识别 CSV 编码: {data_path}")
    if ext in (".xlsx", ".xls"):
        return pd.read_excel(data_path)
    raise ValueError(f"不支持的数据文件格式: {ext}，仅支持 .csv / .xlsx")


def _infer_schema(
    df: pd.DataFrame,
    x_col: str | None,
    y_col: str | None,
    group_col: str | None,
    err_col: str | None,
    panel_col: str | None,
) -> dict[str, Any]:
    """只读推断长表/宽表/多面板字段映射，绝不凭空编造误差或分组列。"""
    cols = list(df.columns)
    lower_map = {str(c).strip().lower(): str(c) for c in cols}

    p_col = panel_col
    if not p_col:
        for cand in ("panel", "subplot", "panel_id"):
            if cand in lower_map:
                p_col = lower_map[cand]
                break

    g_col = group_col
    if not g_col:
        for cand in ("group", "series", "method", "condition", "controller", "treatment", "category"):
            if cand in lower_map:
                g_col = lower_map[cand]
                break

    e_col = err_col
    if not e_col:
        for cand in ("err", "sd", "std", "se", "sem", "ci95", "y_err", "error"):
            if cand in lower_map:
                e_col = lower_map[cand]
                break

    # 识别可能的辅助元数据列（图表类型/坐标轴标签/样本量），避免误作数值 Y
    meta_cands = {c for c in (p_col, g_col, e_col) if c}
    for hint in ("chart_type", "plot_type", "x_label", "y_label", "unit", "n", "sample_n", "panel_title"):
        if hint in lower_map:
            meta_cands.add(lower_map[hint])

    remaining = [str(c) for c in cols if str(c) not in meta_cands]
    if not remaining:
        raise ValueError(f"数据表中未找到可用的坐标列: {cols}")

    x_c = x_col or remaining[0]
    if y_col:
        y_cols = [y_col]
    else:
        y_cols = [c for c in remaining if c != x_c and pd.api.types.is_numeric_dtype(df[c])]
        if not y_cols and len(remaining) >= 2:
            y_cols = [remaining[1]]

    if not y_cols:
        raise ValueError(f"数据表中未找到可用数值因变量列: {cols}")

    return {
        "panel_col": p_col,
        "x_col": x_c,
        "y_cols": y_cols,
        "group_col": g_col,
        "err_col": e_col,
        "chart_type_col": lower_map.get("chart_type") or lower_map.get("plot_type"),
        "xlabel_col": lower_map.get("x_label"),
        "ylabel_col": lower_map.get("y_label"),
        "n_col": lower_map.get("n") or lower_map.get("sample_n"),
    }


def _has_cjk(text: str) -> bool:
    """检测字符串是否包含中文字符。"""
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def _choose_palette(
    style_spec: dict[str, Any],
    palette_source: str,
    palette_id: str | None,
) -> tuple[list[str], str]:
    """根据优先级确定绘图色板及来源说明。"""
    tokens = style_spec.get("style_tokens", {})
    if palette_id:
        for pal in load_editaplot_palettes():
            if pal["palette_id"] == palette_id:
                return pal["foreground_colors"], f"editaplot:{palette_id}"
        raise ValueError(f"未在 editaplot 色板库中找到 palette_id={palette_id}")

    extracted = list(tokens.get("extracted_hex_palette") or [])
    recs = list(tokens.get("recommended_editaplot_palettes") or [])

    if palette_source == "editaplot" and recs:
        best = recs[0]
        return list(best["colors"]), f"editaplot:{best['palette_id']}"
    if palette_source == "extracted" and extracted:
        return extracted, "reference_extracted"

    # auto 模式：优先沿用参考图提取且已过白底高对比校正的主色板（至少 2 色且对比度合格）
    audit = tokens.get("cvd_and_luminance_audit", {})
    if len(extracted) >= 2 and audit.get("contrast_ok", True):
        return extracted, "reference_extracted"
    if recs:
        best = recs[0]
        return list(best["colors"]), f"editaplot:{best['palette_id']}"
    return list(mas.OKABE_ITO_ON_WHITE), "okabe_ito_fallback"


def _draw_single_panel(
    ax: matplotlib.axes.Axes,
    sub_df: pd.DataFrame,
    schema: dict[str, Any],
    colors: list[str],
    chart_type: str,
    default_xlabel: str,
    default_ylabel: str,
    journal_spec: dict[str, Any],
    show_top_right: bool,
) -> dict[str, Any]:
    """在指定子图上绘制单面板数据，遵循顶刊线宽、去上右边框与冗余编码规范。"""
    x_c = schema["x_col"]
    y_cols = schema["y_cols"]
    g_c = schema["group_col"]
    e_c = schema["err_col"]
    ct_col = schema["chart_type_col"]
    xl_col = schema["xlabel_col"]
    yl_col = schema["ylabel_col"]
    n_col = schema["n_col"]

    effective_ct = chart_type
    x_numeric_series = pd.to_numeric(sub_df[x_c], errors="coerce")
    x_is_num_panel = bool(x_numeric_series.notna().all()) and not sub_df.empty
    if effective_ct == "auto":
        if ct_col and sub_df[ct_col].dropna().shape[0] > 0:
            effective_ct = str(sub_df[ct_col].dropna().iloc[0]).strip().lower()
        else:
            effective_ct = "line" if (x_is_num_panel and x_numeric_series.nunique() >= 5) else "bar"

    xlabel = default_xlabel
    if xl_col and sub_df[xl_col].dropna().shape[0] > 0:
        xlabel = str(sub_df[xl_col].dropna().iloc[0])
    elif not xlabel:
        xlabel = str(x_c)

    ylabel = default_ylabel
    if yl_col and sub_df[yl_col].dropna().shape[0] > 0:
        ylabel = str(sub_df[yl_col].dropna().iloc[0])
    elif not ylabel:
        ylabel = str(y_cols[0])

    lw = float(journal_spec["line_linewidth"])
    plotted_series = 0

    if effective_ct in ("bar", "grouped_bar"):
        # 分组柱状图 + 误差棒（若表内显式提供）+ 样本量标注（若提供）
        y_c = y_cols[0]
        if g_c and sub_df[g_c].nunique() > 1:
            cats = list(dict.fromkeys(sub_df[x_c].astype(str).tolist()))
            groups = list(dict.fromkeys(sub_df[g_c].astype(str).tolist()))
            x_idx = np.arange(len(cats), dtype=float)
            bar_w = min(0.75 / max(1, len(groups)), 0.34)
            for gi, grp in enumerate(groups):
                gdf = sub_df[sub_df[g_c].astype(str) == grp]
                vals = [float(pd.to_numeric(gdf[gdf[x_c].astype(str) == c][y_c], errors="coerce").mean()) if not gdf[gdf[x_c].astype(str) == c].empty else 0.0 for c in cats]
                errs = [float(pd.to_numeric(gdf[gdf[x_c].astype(str) == c][e_c], errors="coerce").mean()) if (e_c and not gdf[gdf[x_c].astype(str) == c].empty) else None for c in cats]
                offset = (gi - (len(groups) - 1) / 2.0) * bar_w
                col = colors[gi % len(colors)]
                ax.bar(x_idx + offset, vals, width=bar_w * 0.9, color=col, edgecolor="#111111", linewidth=0.5, label=grp, zorder=2)
                if e_c and all(v is not None and not math.isnan(v) for v in errs):
                    ax.errorbar(x_idx + offset, vals, yerr=errs, fmt="none", ecolor="#111111", elinewidth=0.75, capsize=2.0, zorder=3)
            ax.set_xticks(x_idx)
            ax.set_xticklabels(cats)
            plotted_series = len(groups)
        else:
            cats = sub_df[x_c].astype(str).tolist()
            vals = pd.to_numeric(sub_df[y_c], errors="coerce").astype(float).tolist()
            x_idx = np.arange(len(cats), dtype=float)
            bar_cols = [colors[i % len(colors)] for i in range(len(cats))]
            ax.bar(x_idx, vals, width=0.55, color=bar_cols, edgecolor="#111111", linewidth=0.55, zorder=2)
            if e_c and sub_df[e_c].notna().all():
                errs = pd.to_numeric(sub_df[e_c], errors="coerce").astype(float).tolist()
                ax.errorbar(x_idx, vals, yerr=errs, fmt="none", ecolor="#111111", elinewidth=0.8, capsize=2.2, zorder=3)
            if n_col and sub_df[n_col].notna().all():
                for i, (v, nv) in enumerate(zip(vals, sub_df[n_col].tolist())):
                    y_txt = max(0.06 * (max(vals) if vals else 1.0), v * 0.08)
                    ax.text(i, y_txt, f"n={int(nv)}", ha="center", va="bottom", fontsize=max(5.5, journal_spec["tick_size_pt"] - 0.5), color="#FFFFFF", fontweight="bold", zorder=4)
            ax.set_xticks(x_idx)
            ax.set_xticklabels(cats)
            plotted_series = 1
        y_num = pd.to_numeric(sub_df[y_c], errors="coerce")
        ymax = float(y_num.max()) if not y_num.dropna().empty else 1.0
        e_num = pd.to_numeric(sub_df[e_c], errors="coerce") if e_c else pd.Series(dtype=float)
        emax = float(e_num.max()) if (e_c and not e_num.dropna().empty) else 0.0
        ax.set_ylim(0.0, (ymax + emax) * 1.18 if ymax > 0 else 1.0)
        mas.clean_axes(ax, grid_axis="y", show_top_right=show_top_right)
    else:
        # 连续曲线或散点+误差棒（按数值型 X 排序，杜绝字符串字典序乱序）
        work_df = sub_df.copy()
        work_df["_x_num"] = pd.to_numeric(work_df[x_c], errors="coerce")
        if g_c:
            groups = list(dict.fromkeys(work_df[g_c].astype(str).tolist()))
            y_c = y_cols[0]
            work_df["_y_num"] = pd.to_numeric(work_df[y_c], errors="coerce")
            for idx, grp in enumerate(groups):
                gdf = work_df[work_df[g_c].astype(str) == grp].dropna(subset=["_x_num", "_y_num"]).sort_values(by="_x_num")
                col = colors[idx % len(colors)]
                ls = LINE_STYLES_CYCLE[idx % len(LINE_STYLES_CYCLE)]
                mk = MARKERS_CYCLE[idx % len(MARKERS_CYCLE)]
                xv = gdf["_x_num"].to_numpy(dtype=float)
                yv = gdf["_y_num"].to_numpy(dtype=float)
                if effective_ct == "scatter" or xv.size <= 16:
                    if e_c and gdf[e_c].notna().all():
                        ev = pd.to_numeric(gdf[e_c], errors="coerce").to_numpy(dtype=float)
                        ax.errorbar(
                            xv, yv, yerr=ev, fmt=f"{mk}{ls if effective_ct != 'scatter' else ''}",
                            color=col, markersize=3.2, linewidth=lw, elinewidth=0.7, capsize=1.8, label=grp,
                        )
                    else:
                        ax.plot(xv, yv, linestyle="none" if effective_ct == "scatter" else ls, marker=mk, markersize=3.2, color=col, linewidth=lw, label=grp)
                else:
                    ax.plot(xv, yv, linestyle=ls, color=col, linewidth=lw, label=grp)
                    if e_c and gdf[e_c].notna().all():
                        ev = pd.to_numeric(gdf[e_c], errors="coerce").to_numpy(dtype=float)
                        ax.fill_between(xv, yv - ev, yv + ev, color=col, alpha=0.16, linewidth=0)
            plotted_series = len(groups)
        else:
            for idx, y_c in enumerate(y_cols):
                col = colors[idx % len(colors)]
                ls = LINE_STYLES_CYCLE[idx % len(LINE_STYLES_CYCLE)]
                mk = MARKERS_CYCLE[idx % len(MARKERS_CYCLE)]
                work_df["_y_num"] = pd.to_numeric(work_df[y_c], errors="coerce")
                sdf = work_df.dropna(subset=["_x_num", "_y_num"]).sort_values(by="_x_num")
                xv = sdf["_x_num"].to_numpy(dtype=float)
                yv = sdf["_y_num"].to_numpy(dtype=float)
                if effective_ct == "scatter" or xv.size <= 16:
                    ax.plot(xv, yv, linestyle="none" if effective_ct == "scatter" else ls, marker=mk, markersize=3.2, color=col, linewidth=lw, label=str(y_c))
                else:
                    ax.plot(xv, yv, linestyle=ls, color=col, linewidth=lw, label=str(y_c))
                if e_c and idx == 0 and sdf[e_c].notna().all():
                    ev = pd.to_numeric(sdf[e_c], errors="coerce").to_numpy(dtype=float)
                    ax.fill_between(xv, yv - ev, yv + ev, color=col, alpha=0.16, linewidth=0)
            plotted_series = len(y_cols)
        mas.clean_axes(ax, grid_axis=None, show_top_right=show_top_right)

    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    handles, _ = ax.get_legend_handles_labels()
    if handles and ((g_c and plotted_series > 1) or (not g_c and len(y_cols) > 1)):
        ax.legend(loc="best", frameon=False, handlelength=1.8)

    return {"chart_type": effective_ct, "xlabel": xlabel, "ylabel": ylabel, "series_count": plotted_series}


def _format_panel_tag(idx: int, style_mode: str) -> str:
    """按期刊预设格式生成子图角标。"""
    letter = chr(ord("a") + idx)
    if style_mode == "uppercase_bold":
        return letter.upper()
    if style_mode == "lowercase_paren":
        return f"({letter})"
    return letter


def _build_figurespec_yaml(
    fig_id: str,
    data_rel: str,
    schema: dict[str, Any],
    panel_meta: list[dict[str, Any]],
    colors: list[str],
    journal: str,
    width_mm: float,
    height_mm: float,
) -> dict[str, Any]:
    """生成严格兼容 originplot-skill FIGURESPEC_PROTOCOL.md 的声明式 FigureSpec YAML。"""
    layers = []
    plots = []
    for idx, pm in enumerate(panel_meta):
        lid = f"panel_{chr(ord('a') + idx)}"
        layers.append({
            "id": lid,
            "page": "page_main",
            "position_mode": "grid",
            "grid_cell": [0, idx],
            "grid_span": [1, 1],
            "panel_tag": pm["panel_tag"],
            "data_ref": "ds_main",
            "x": {"title": pm["xlabel"], "scale": "linear", "limits": "auto"},
            "y": {"title": pm["ylabel"], "scale": "linear", "limits": "auto"},
            "frame": {"top": False, "right": False, "left": True, "bottom": True},
        })
        plots.append({
            "id": f"plot_{lid}",
            "layer": lid,
            "type": pm["chart_type"],
            "data_ref": "ds_main",
            "map": {
                "x": schema["x_col"],
                "y": schema["y_cols"][0],
                "group": schema["group_col"],
            },
            "group_style": {"mode": "color_and_linestyle", "palette_hex": colors},
        })

    return {
        "figure": {"id": fig_id, "title": fig_id},
        "runtime": {
            "show_origin": False,
            "new_project": True,
            "save_project": True,
            "project_path": "figure_origin.opju",
        },
        "data": [{
            "id": "ds_main",
            "source": data_rel,
            "format": Path(data_rel).suffix.lstrip("."),
            "object": "worksheet",
            "roles": {
                "x": schema["x_col"],
                "y": schema["y_cols"][0] if len(schema["y_cols"]) == 1 else schema["y_cols"],
                "group": schema["group_col"],
                "err": schema["err_col"],
                "panel": schema["panel_col"],
            },
        }],
        "page": {
            "id": "page_main",
            "layout": "single" if len(panel_meta) == 1 else "grid",
            "size_mm": [round(width_mm, 1), round(height_mm, 1)],
        },
        "layers": layers,
        "plots": plots,
        "style": {
            "theme": journal,
            "palette_hex": colors,
            "redundant_encoding": True,
        },
        "export": {
            "png": {"enabled": True, "dpi": int(mas.get_journal_spec(journal)["preferred_dpi"])},
            "svg": {"enabled": True, "editable_text": True, "word_outlined": True},
            "pdf": {"enabled": True, "fonttype": 42},
        },
    }


def _generate_reproduce_script(
    out_dir: Path,
    data_filename: str,
    style_spec_filename: str,
    journal: str,
    width_mm: float,
    aspect_ratio: float,
    colors: list[str],
    palette_source: str,
    schema: dict[str, Any],
    provenance: str,
    chinese: bool,
    xlabel: str,
    ylabel: str,
    chart_type: str,
) -> Path:
    """写出零绝对路径硬编码、可独立运行的双轨 reproduce.py 脚本。"""
    script_path = out_dir / "reproduce.py"
    code = f'''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""顶刊风格复刻可独立复现脚本（双轨后端：Python 主轨 + OriginPro .opju 预留轨）。

数据源声明（data_provenance）: {provenance}
用法:
    python reproduce.py --output . [--backend python|origin|both] [--journal {journal}]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

_CUR = Path(__file__).resolve()
_ENV_ROOT = os.getenv("ACADEMIC_WRITING_ROOT")
if _ENV_ROOT and (Path(_ENV_ROOT) / "tools" / "mpl_academic_style.py").exists():
    sys.path.insert(0, str(Path(_ENV_ROOT) / "tools"))
else:
    for _parent in _CUR.parents:
        _cand = _parent / "tools" / "mpl_academic_style.py"
        if _cand.exists():
            if str(_cand.parent) not in sys.path:
                sys.path.insert(0, str(_cand.parent))
            break

import mpl_academic_style as mas  # noqa: E402
import paper_figure_replot as pfr  # noqa: E402

DEFAULT_JOURNAL = {journal!r}
DEFAULT_WIDTH_MM = {round(width_mm, 2)}
DEFAULT_ASPECT_RATIO = {round(aspect_ratio, 3)}
FROZEN_PALETTE = {colors!r}
PALETTE_SOURCE = {palette_source!r}
DATA_PROVENANCE = {provenance!r}
USE_CHINESE = {bool(chinese)!r}
SCHEMA = {schema!r}
DEFAULT_XLABEL = {xlabel!r}
DEFAULT_YLABEL = {ylabel!r}
DEFAULT_CHART_TYPE = {chart_type!r}


def load_data(base_dir: Path) -> pd.DataFrame:
    """从同目录相对路径加载数据表。"""
    data_file = base_dir / {data_filename!r}
    return pfr._load_tabular_data(data_file)


def render_python(df: pd.DataFrame, out_dir: Path, journal: str, width_mm: float) -> dict[str, str]:
    """Python/Matplotlib 顶刊等效复刻主渲染器。"""
    spec = mas.apply_journal_style(journal=journal, chinese=USE_CHINESE, usetex=False, palette="okabe_ito")
    p_col = SCHEMA["panel_col"]
    panels = list(dict.fromkeys(df[p_col].astype(str).tolist())) if p_col else ["__single__"]
    n_panels = len(panels)
    height_mm = width_mm / max(0.55, DEFAULT_ASPECT_RATIO)
    if n_panels > 1 and height_mm > width_mm * 0.65:
        height_mm = width_mm * 0.44

    fig, axes_arr = plt.subplots(
        1,
        n_panels,
        figsize=(mas.mm_to_inch(width_mm), mas.mm_to_inch(height_mm)),
        layout="constrained",
        squeeze=False,
    )
    axes = axes_arr[0]
    show_tr = bool(spec["spines_top_right"])

    for idx, pname in enumerate(panels):
        ax = axes[idx]
        sub = df if pname == "__single__" else df[df[p_col].astype(str) == pname]
        pfr._draw_single_panel(
            ax=ax,
            sub_df=sub,
            schema=SCHEMA,
            colors=FROZEN_PALETTE,
            chart_type=DEFAULT_CHART_TYPE,
            default_xlabel=DEFAULT_XLABEL,
            default_ylabel=DEFAULT_YLABEL,
            journal_spec=spec,
            show_top_right=show_tr,
        )
        if n_panels > 1:
            tag = pfr._format_panel_tag(idx, spec["panel_tag_style"])
            ax.text(-0.15, 1.04, tag, transform=ax.transAxes, fontsize=spec["panel_tag_size_pt"], fontweight="bold")

    saved_main = mas.save_publication_figure(
        fig,
        out_dir / "figure_python",
        journal=journal,
        target_width_mm=width_mm,
        formats=("png", "svg", "pdf"),
        word_svg_outlined=False,
        dpi=int(spec["preferred_dpi"]),
        clean_metadata=True,
    )
    saved_word = mas.save_publication_figure(
        fig,
        out_dir / "figure_word",
        journal=journal,
        target_width_mm=width_mm,
        formats=("svg",),
        word_svg_outlined=True,
        dpi=int(spec["preferred_dpi"]),
        clean_metadata=True,
    )
    plt.close(fig)
    saved_main["word_svg"] = saved_word["svg"]
    return saved_main


def render_origin(df: pd.DataFrame, out_dir: Path) -> str:
    """OriginPro 原生 .opju 后端钩子（装有 OriginPro 2021b+ 与 originpro 时启用）。"""
    if importlib.util.find_spec("originpro") is None:
        raise RuntimeError(
            "本机未安装 OriginPro 或 originpro Python 包，请改用 --backend python（已输出可编辑 SVG/Type 42 PDF/450+ DPI PNG）。"
        )
    import originpro as op  # type: ignore

    op.set_show(False)
    op.new()
    try:
        wks = op.new_sheet("w", "ReplotData")
        for col_idx, col_name in enumerate(df.columns):
            wks.from_list(col_idx, df[col_name].tolist(), lname=str(col_name))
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
    parser = argparse.ArgumentParser(description="独立可复现双轨顶刊绘图脚本")
    parser.add_argument("--output", default=".", help="输出目录（默认当前目录）")
    parser.add_argument("--backend", default="python", choices=["python", "origin", "both"])
    parser.add_argument("--journal", default=DEFAULT_JOURNAL, choices=sorted(mas.JOURNAL_SPECS.keys()))
    parser.add_argument("--width-mm", type=float, default=DEFAULT_WIDTH_MM, dest="width_mm")
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parent
    out_dir = Path(args.output).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    df = load_data(base_dir)

    metrics: dict[str, object] = {{
        "journal": args.journal,
        "width_mm": args.width_mm,
        "palette_source": PALETTE_SOURCE,
        "palette_hex": FROZEN_PALETTE,
        "data_provenance": DATA_PROVENANCE,
        "style_spec_file": {style_spec_filename!r},
    }}
    if args.backend in ("python", "both"):
        saved = render_python(df, out_dir, args.journal, args.width_mm)
        audit = {{
            k: mas.audit_figure(v, target_width_mm=args.width_mm, journal=args.journal)
            for k, v in saved.items()
        }}
        metrics["python_outputs"] = saved
        metrics["python_audit"] = audit
        metrics["all_passed"] = all(r.get("ok", False) for r in audit.values())
    if args.backend in ("origin", "both"):
        metrics["origin_opju"] = render_origin(df, out_dir)

    mas.write_validation_json(
        out_dir / "validation.json",
        metrics=metrics,
        backend=args.backend,
        notes=[
            f"data_provenance={{DATA_PROVENANCE}}",
            "四件套均已执行元数据去痕（author 由 ACADEMIC_AUTHOR 控制）与白底无 Alpha 检查。",
        ],
    )
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''
    script_path.write_text(code, encoding="utf-8")
    return script_path


def cmd_replot(args: argparse.Namespace) -> int:
    """结合 ReferenceFigureSpec 视觉风格与用户实验表，一键输出顶刊 4 件套、reproduce.py、FigureSpec YAML 与 validation.json。"""
    style_path = Path(args.style).resolve()
    data_path = Path(args.data).resolve()
    out_dir = Path(args.out_dir).resolve()
    if not style_path.is_file():
        print(json.dumps({"ok": False, "error": f"style_spec.json 不存在: {style_path}"}, ensure_ascii=False))
        return 1
    if not data_path.is_file():
        print(json.dumps({"ok": False, "error": f"数据文件不存在: {data_path}"}, ensure_ascii=False))
        return 1

    out_dir.mkdir(parents=True, exist_ok=True)
    style_spec = json.loads(style_path.read_text(encoding="utf-8"))
    df = _load_tabular_data(data_path)
    schema = _infer_schema(df, args.x_col, args.y_col, args.group_col, args.err_col, args.panel_col)

    colors, palette_source = _choose_palette(style_spec, args.palette_source, args.palette_id)

    # 复制数据与 style_spec 副本进输出目录，保证 reproduce.py 在任意新目录独立复现
    local_data_copy = out_dir / data_path.name
    if data_path != local_data_copy:
        shutil.copy2(data_path, local_data_copy)
    local_style_copy = out_dir / "style_spec.json"
    if style_path != local_style_copy:
        shutil.copy2(style_path, local_style_copy)

    p_col = schema["panel_col"]
    panels = list(dict.fromkeys(df[p_col].astype(str).tolist())) if p_col else ["__single__"]
    n_panels = len(panels)

    j_spec = mas.get_journal_spec(args.journal)
    if args.width_mm:
        width_mm = float(args.width_mm)
    elif n_panels > 1 or style_spec.get("panel_layout", {}).get("recommended_column_tier") == "double_col":
        width_mm = float(j_spec["double_col_mm"])
    else:
        width_mm = float(j_spec["one_half_col_mm"] if args.journal == "chinese_mech" else j_spec["single_col_mm"])

    ref_aspect = float(style_spec.get("panel_layout", {}).get("aspect_ratio", 1.35))
    if n_panels > 1:
        aspect_ratio = max(1.85, min(2.45, ref_aspect * 1.45))
    else:
        aspect_ratio = max(1.05, min(1.75, ref_aspect))

    # 检测是否含中文文本
    sample_texts = [args.xlabel or "", args.ylabel or ""] + [str(c) for c in df.columns]
    if schema["xlabel_col"]:
        sample_texts.extend(df[schema["xlabel_col"]].dropna().astype(str).tolist()[:5])
    if schema["ylabel_col"]:
        sample_texts.extend(df[schema["ylabel_col"]].dropna().astype(str).tolist()[:5])
    if schema["group_col"]:
        sample_texts.extend(df[schema["group_col"]].dropna().astype(str).tolist()[:5])
    use_chinese = bool(args.chinese or args.journal == "chinese_mech" or any(_has_cjk(t) for t in sample_texts))

    spec = mas.apply_journal_style(journal=args.journal, chinese=use_chinese, usetex=False, palette="okabe_ito")
    height_mm = width_mm / aspect_ratio
    fig, axes_arr = plt.subplots(
        1,
        n_panels,
        figsize=(mas.mm_to_inch(width_mm), mas.mm_to_inch(height_mm)),
        layout="constrained",
        squeeze=False,
    )
    axes = axes_arr[0]
    axes_suggest = style_spec.get("style_tokens", {}).get("axes_style_suggestion", {})
    show_tr = bool(spec["spines_top_right"]) if args.journal in ("ieee", "asme") else bool(axes_suggest.get("spines_top_right", spec["spines_top_right"]))

    panel_meta: list[dict[str, Any]] = []
    for idx, pname in enumerate(panels):
        ax = axes[idx]
        sub = df if pname == "__single__" else df[df[p_col].astype(str) == pname]
        p_info = _draw_single_panel(
            ax=ax,
            sub_df=sub,
            schema=schema,
            colors=colors,
            chart_type=args.chart_type,
            default_xlabel=args.xlabel or "",
            default_ylabel=args.ylabel or "",
            journal_spec=spec,
            show_top_right=show_tr,
        )
        tag = _format_panel_tag(idx, spec["panel_tag_style"])
        p_info["panel_tag"] = tag
        if n_panels > 1:
            ax.text(-0.15, 1.04, tag, transform=ax.transAxes, fontsize=spec["panel_tag_size_pt"], fontweight="bold")
        elif args.title:
            ax.set_title(args.title, pad=6)
        panel_meta.append(p_info)

    saved_outputs: dict[str, str] = {}
    audit_results: dict[str, Any] = {}

    if args.backend in ("python", "both"):
        saved_main = mas.save_publication_figure(
            fig,
            out_dir / "figure_python",
            journal=args.journal,
            target_width_mm=width_mm,
            formats=("png", "svg", "pdf"),
            word_svg_outlined=False,
            dpi=int(spec["preferred_dpi"]),
            clean_metadata=True,
        )
        saved_word = mas.save_publication_figure(
            fig,
            out_dir / "figure_word",
            journal=args.journal,
            target_width_mm=width_mm,
            formats=("svg",),
            word_svg_outlined=True,
            dpi=int(spec["preferred_dpi"]),
            clean_metadata=True,
        )
        saved_outputs = {**saved_main, "word_svg": saved_word["svg"]}
        audit_results = {
            k: mas.audit_figure(v, target_width_mm=width_mm, journal=args.journal)
            for k, v in saved_outputs.items()
        }
    plt.close(fig)

    reproduce_py = _generate_reproduce_script(
        out_dir=out_dir,
        data_filename=local_data_copy.name,
        style_spec_filename=local_style_copy.name,
        journal=args.journal,
        width_mm=width_mm,
        aspect_ratio=aspect_ratio,
        colors=colors,
        palette_source=palette_source,
        schema=schema,
        provenance=args.provenance,
        chinese=use_chinese,
        xlabel=args.xlabel or "",
        ylabel=args.ylabel or "",
        chart_type=args.chart_type,
    )

    fspec = _build_figurespec_yaml(
        fig_id=out_dir.name,
        data_rel=local_data_copy.name,
        schema=schema,
        panel_meta=panel_meta,
        colors=colors,
        journal=args.journal,
        width_mm=width_mm,
        height_mm=height_mm,
    )
    fspec_path = out_dir / "figurespec.yaml"
    fspec_path.write_text(yaml.safe_dump(fspec, allow_unicode=True, sort_keys=False), encoding="utf-8")

    origin_opju = None
    origin_error = None
    if args.backend in ("origin", "both"):
        if importlib.util.find_spec("originpro") is None:
            origin_error = "本机未安装 OriginPro 或 originpro Python 包，未生成 .opju（已严格拒绝伪造空工程）。"
        else:
            import originpro as op  # type: ignore
            op.set_show(False)
            op.new()
            try:
                wks = op.new_sheet("w", "ReplotData")
                for col_idx, col_name in enumerate(df.columns):
                    wks.from_list(col_idx, df[col_name].tolist(), lname=str(col_name))
                gp = op.new_graph(template="line")
                gl = gp[0]
                gl.add_plot(wks, coly=1, colx=0, type="line")
                gl.rescale()
                opju_path = str((out_dir / "figure_origin.opju").resolve())
                op.save(opju_path)
                origin_opju = opju_path
            finally:
                if getattr(op, "oext", False):
                    op.exit()

    all_passed = bool(audit_results) and all(r.get("ok", False) for r in audit_results.values())
    if args.backend in ("origin", "both") and origin_opju is None:
        all_passed = False

    val_metrics: dict[str, Any] = {
        "journal": args.journal,
        "width_mm": width_mm,
        "height_mm": round(height_mm, 2),
        "data_file": local_data_copy.name,
        "data_provenance": args.provenance,
        "reference_style_sha256": style_spec.get("reference_meta", {}).get("sha256", ""),
        "palette_source": palette_source,
        "palette_hex": colors,
        "outputs": {
            **saved_outputs,
            "reproduce_py": str(reproduce_py),
            "figurespec_yaml": str(fspec_path),
            **({"origin_opju": origin_opju} if origin_opju else {}),
        },
        "audit": audit_results,
        "all_passed": all_passed,
    }
    if origin_error:
        val_metrics["origin_error"] = origin_error

    val_path = mas.write_validation_json(
        out_dir / "validation.json",
        metrics=val_metrics,
        backend=args.backend,
        notes=[
            f"data_provenance={args.provenance}（绝不盗取参考图实验数值，全部曲线与统计均来自用户自有数据文件）",
            "已完成 PNG/SVG/Word-SVG/PDF 导出与元数据去痕（author 由 ACADEMIC_AUTHOR 控制），并生成独立 reproduce.py 与 Origin FigureSpec YAML。",
        ],
    )
    print(json.dumps({"ok": all_passed, "validation_json": val_path, **val_metrics}, ensure_ascii=False, indent=2))
    return 0 if all_passed else 1


# ---------------------------------------------------------------------------
# CLI 入口
# ---------------------------------------------------------------------------

def _build_cli() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="paper_figure_replot.py",
        description="顶刊论文插图风格提取、色板聚类与双轨一键复刻引擎",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_ext = sub.add_parser("extract", help="从任意顶刊 PDF 提取含图页高清 300 DPI 参考图")
    p_ext.add_argument("paper_pdf", help="顶刊 PDF 文件路径")
    p_ext.add_argument("--out-dir", required=True, dest="out_dir", help="参考图输出目录")
    p_ext.add_argument("--dpi", type=int, default=300, help="导出分辨率（默认 300 DPI）")
    p_ext.add_argument("--pages", default="", help="显式指定页码（逗号分隔，1-based），留空自动筛选含图页")
    p_ext.add_argument("--max-pages", type=int, default=6, dest="max_pages", help="自动模式下最多导出页数")
    p_ext.add_argument("--no-crop", action="store_false", dest="crop", help="禁用基于图文外接框的主图区域裁剪")
    p_ext.set_defaults(func=cmd_extract, crop=True)

    p_ana = sub.add_parser("analyze-style", help="对参考图执行像素色彩聚类与风格解析，输出 ReferenceFigureSpec JSON")
    p_ana.add_argument("ref_image", help="参考图 PNG/JPG/TIF 路径")
    p_ana.add_argument("--out", required=True, help="输出的 style_spec.json 路径")
    p_ana.add_argument("--n-colors", type=int, default=5, dest="n_colors", help="提取主色数目（默认 5）")
    p_ana.add_argument("--palette-catalog", default=None, dest="palette_catalog", help="可选外部色板目录 JSON 路径（或设置 ACADEMIC_PALETTE_CATALOG）")
    p_ana.set_defaults(func=cmd_analyze_style)

    p_rep = sub.add_parser("replot", help="结合参考图风格与自有 CSV/XLSX 数据一键交付顶刊 4 件套与 Origin 规格")
    p_rep.add_argument("--style", required=True, help="analyze-style 输出的 style_spec.json 路径")
    p_rep.add_argument("--data", required=True, help="用户自有实验数据 CSV 或 XLSX 路径")
    p_rep.add_argument("--out-dir", required=True, dest="out_dir", help="成品交付目录")
    p_rep.add_argument("--journal", default="nature", choices=sorted(mas.JOURNAL_SPECS.keys()))
    p_rep.add_argument("--backend", default="python", choices=["python", "origin", "both"])
    p_rep.add_argument("--width-mm", type=float, default=None, dest="width_mm")
    p_rep.add_argument("--palette-source", default="auto", choices=["auto", "extracted", "editaplot"], dest="palette_source")
    p_rep.add_argument("--palette-id", default=None, dest="palette_id", help="显式指定 editaplot palette_id")
    p_rep.add_argument("--provenance", default="measured", choices=["measured", "simulated_ode", "synthetic_demo"])
    p_rep.add_argument("--chart-type", default="auto", choices=["auto", "line", "scatter", "bar", "grouped_bar"], dest="chart_type")
    p_rep.add_argument("--x-col", default=None, dest="x_col")
    p_rep.add_argument("--y-col", default=None, dest="y_col")
    p_rep.add_argument("--group-col", default=None, dest="group_col")
    p_rep.add_argument("--err-col", default=None, dest="err_col")
    p_rep.add_argument("--panel-col", default=None, dest="panel_col")
    p_rep.add_argument("--xlabel", default=None)
    p_rep.add_argument("--ylabel", default=None)
    p_rep.add_argument("--title", default=None)
    p_rep.add_argument("--chinese", action="store_true")
    p_rep.set_defaults(func=cmd_replot)

    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdio()
    args = _build_cli().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
