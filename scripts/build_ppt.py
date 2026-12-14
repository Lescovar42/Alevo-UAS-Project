"""Build a publication-grade 19-slide widescreen PowerPoint deck for BridgeEvo."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as patches
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml import parse_xml
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parent.parent
ARTIFACTS = ROOT / "artifacts"
SCRATCH = Path(
    r"C:\Users\Farhan\.gemini\antigravity\brain\a32e7d00-9b43-476e-a871-fe6c6dceac5c\scratch"
)
GUI_SCREENSHOT = Path(
    r"C:\Users\Farhan\.gemini\antigravity\brain\a32e7d00-9b43-476e-a871-fe6c6dceac5c\.user_uploaded\media_1797263699486_5a449e8a.jpg"
)
ASSETS_DIR = SCRATCH / "ppt_assets"
GEN_DIR = SCRATCH / "ppt_gen"
OUT_PPTX = ROOT / "Optimasi Evolusioner Jembatan Rangka Baja 320 m (BridgeEvo).pptx"
OUT_PPTX_FALLBACK = ROOT / "Optimasi Evolusioner Jembatan Rangka Baja 320 m (BridgeEvo)_v2.pptx"

SLIDE_W = 20.00
SLIDE_H = 11.25
TOTAL_SLIDES = 19

# Cross-compatible standard fonts aligned with BridgeEvo Studio CSS
FONT_DISPLAY = "Century Gothic"
FONT_BODY = "Arial"
FONT_MONO = "Consolas"

# Exact BridgeEvo Studio dark-slate + cobalt-blue frosted-glass tokens (zero purple)
C_WHITE = RGBColor(0xFF, 0xFF, 0xFF)
C_SOFT = RGBColor(0xC7, 0xCC, 0xD5)
C_MUTED = RGBColor(0xA2, 0xAA, 0xB8)
C_ACCENT = RGBColor(0x05, 0x51, 0xEF)
C_BRAND_BLUE = RGBColor(0x8B, 0xB0, 0xFF)
C_BLUE = RGBColor(0x6D, 0x9D, 0xFF)
C_CYAN = RGBColor(0x56, 0xB4, 0xE9)
C_OK = RGBColor(0x53, 0xFF, 0x59)
C_WARN = RGBColor(0xEE, 0xFF, 0x53)
C_BAD = RGBColor(0xFF, 0x89, 0x6F)

C_GLASS_BG = RGBColor(0x1A, 0x20, 0x2B)
C_WELL_BG = RGBColor(0x14, 0x17, 0x1C)
C_GLASS_BORDER = RGBColor(0xC9, 0xD0, 0xDD)
C_PLOT_CARD_BG = RGBColor(0xF8, 0xFA, 0xFC)
C_PLOT_BORDER = RGBColor(0x33, 0x41, 0x5C)

C_TBL_HEAD = RGBColor(0x20, 0x29, 0x3A)
C_TBL_ROW_A = RGBColor(0x15, 0x1A, 0x22)
C_TBL_ROW_B = RGBColor(0x1B, 0x21, 0x2C)
C_TBL_OK = RGBColor(0x14, 0x2B, 0x22)


@dataclass(frozen=True)
class ImageAsset:
    path: Path
    w_px: int
    h_px: int

    @property
    def aspect(self) -> float:
        return self.w_px / self.h_px


def load_asset(path: Path) -> ImageAsset:
    with Image.open(path) as im:
        return ImageAsset(path=path, w_px=im.width, h_px=im.height)


def load_compressed_figure(path: Path, max_w: int = 1600, quality: int = 78) -> ImageAsset:
    """Convert large white-background plot PNGs to crisp optimized JPEGs under GEN_DIR."""
    GEN_DIR.mkdir(parents=True, exist_ok=True)
    stem = path.parent.name + "_" + path.stem
    out = GEN_DIR / f"{stem}_comp.jpg"
    with Image.open(path) as im:
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            bg = Image.new("RGB", im.size, (255, 255, 255))
            rgba = im.convert("RGBA")
            bg.paste(rgba, mask=rgba.split()[3])
            rgb = bg
        else:
            rgb = im.convert("RGB")
        if rgb.width > max_w:
            nh = int(round(rgb.height * (max_w / rgb.width)))
            rgb = rgb.resize((max_w, nh), Image.Resampling.LANCZOS)
        rgb.save(out, format="JPEG", quality=quality, optimize=True)
    return load_asset(out)


def build_gui_bg() -> Path:
    """Render 1080p dark-slate ambient radial-gradient background matching styles.css."""
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    out = ASSETS_DIR / "bg_gui.jpg"

    w, h = 1920, 1080
    xs = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]

    # Base #131518
    canvas = np.zeros((h, w, 3), dtype=np.float32)
    canvas[:, :, 0] = 0x13
    canvas[:, :, 1] = 0x15
    canvas[:, :, 2] = 0x18

    glows = [
        (0.11, 0.19, 0.44, 0.56, np.array([0x27, 0x35, 0x54], dtype=np.float32)),
        (0.94, 0.03, 0.42, 0.44, np.array([0x34, 0x3F, 0x50], dtype=np.float32)),
        (0.86, 0.76, 0.40, 0.48, np.array([0x24, 0x2E, 0x3B], dtype=np.float32)),
    ]
    for cx, cy, rx, ry, col in glows:
        d = np.sqrt(((xs - cx) / rx) ** 2 + ((ys - cy) / ry) ** 2)
        alpha = np.clip(1.0 - d, 0.0, 1.0) ** 1.65
        canvas = canvas * (1.0 - alpha[:, :, None]) + col[None, None, :] * alpha[:, :, None]

    img = Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8), mode="RGB")
    img.save(out, quality=84, optimize=True)
    return out


def build_gui_mark() -> Path:
    """Render rounded #28364C brand square with two skewed blue bars matching .brand-mark."""
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    out = ASSETS_DIR / "gui_mark.png"

    fig, ax = plt.subplots(figsize=(2.56, 2.56), dpi=100)
    fig.patch.set_alpha(0.0)
    ax.patch.set_alpha(0.0)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.set_aspect("equal")
    ax.axis("off")

    bg = patches.FancyBboxPatch(
        (4, 4),
        92,
        92,
        boxstyle="round,pad=0,rounding_size=26",
        facecolor="#28364C",
        edgecolor="none",
    )
    ax.add_patch(bg)

    # Top bar (#86ACFF) and bottom bar (#427DFF), parallel and skewed upward ~20 deg
    top_bar = patches.Polygon(
        [(26, 52), (74, 69), (74, 59), (26, 42)],
        closed=True,
        facecolor="#86ACFF",
        edgecolor="none",
    )
    bot_bar = patches.Polygon(
        [(26, 37), (74, 54), (74, 44), (26, 27)],
        closed=True,
        facecolor="#427DFF",
        edgecolor="none",
    )
    ax.add_patch(top_bar)
    ax.add_patch(bot_bar)

    fig.savefig(out, dpi=100, transparent=True, pad_inches=0.0)
    plt.close(fig)
    return out


def build_video_thumbnail(src_path: Path) -> ImageAsset:
    """Build 1280x720 16:9 GUI thumbnail with clean play overlay and DEMO VIDEO badge."""
    GEN_DIR.mkdir(parents=True, exist_ok=True)
    out = GEN_DIR / "demo_video_thumb.jpg"

    tw, th = 1280, 720
    with Image.open(src_path) as im:
        src = im.convert("RGB")
        # Fit cleanly inside 16:9 canvas with dark well background
        scale = min(tw / src.width, th / src.height)
        nw, nh = int(round(src.width * scale)), int(round(src.height * scale))
        resized = src.resize((nw, nh), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (tw, th), (0x14, 0x17, 0x1C, 255))
        canvas.paste(resized, ((tw - nw) // 2, (th - nh) // 2))

    # Subtle bottom gradient scrim for visual depth
    scrim_arr = np.zeros((th, tw, 4), dtype=np.uint8)
    y_norm = np.linspace(0.0, 1.0, th, dtype=np.float32)[:, None]
    alpha_grad = np.clip((y_norm - 0.58) / 0.42, 0.0, 1.0) ** 1.3 * 135.0
    scrim_arr[:, :, 0] = 0x0A
    scrim_arr[:, :, 1] = 0x0E
    scrim_arr[:, :, 2] = 0x16
    scrim_arr[:, :, 3] = alpha_grad.astype(np.uint8)
    canvas = Image.alpha_composite(canvas, Image.fromarray(scrim_arr, mode="RGBA"))

    draw = ImageDraw.Draw(canvas, "RGBA")

    # Centered cobalt circular play button (#0551EF) with soft outer ring
    cx, cy = tw // 2, th // 2
    r_outer = 60
    r_inner = 48
    draw.ellipse(
        (cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer),
        fill=(0x05, 0x51, 0xEF, 68),
        outline=(0x8B, 0xB0, 0xFF, 160),
        width=2,
    )
    draw.ellipse(
        (cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner),
        fill=(0x05, 0x51, 0xEF, 240),
        outline=(0xFF, 0xFF, 0xFF, 220),
        width=2,
    )
    # Crisp right-pointing triangle inside play circle
    tri = [(cx - 14, cy - 21), (cx - 14, cy + 21), (cx + 22, cy)]
    draw.polygon(tri, fill=(255, 255, 255, 255))

    # Clean top-left dark glass pill: DEMO VIDEO (YOUTUBE)
    pill_box = (24, 20, 310, 62)
    draw.rounded_rectangle(
        pill_box,
        radius=20,
        fill=(0x14, 0x17, 0x1C, 220),
        outline=(0x6D, 0x9D, 0xFF, 160),
        width=2,
    )
    try:
        font_badge = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 18)
    except OSError:
        font_badge = ImageFont.load_default()
    draw.text((44, 30), "DEMO VIDEO (YOUTUBE)", fill=(255, 255, 255, 255), font=font_badge)

    canvas.convert("RGB").save(out, quality=82, optimize=True)
    return load_asset(out)


def render_latex(
    expr: str,
    filename: str,
    fontsize: int = 24,
    color: str = "#FFFFFF",
    dpi: int = 280,
) -> ImageAsset:
    """Render a matplotlib mathtext expression to a tightly cropped transparent PNG."""
    GEN_DIR.mkdir(parents=True, exist_ok=True)
    out = GEN_DIR / filename

    plt.rcParams["mathtext.fontset"] = "stix"
    plt.rcParams["font.family"] = "STIXGeneral"

    fig = plt.figure(figsize=(12, 2.4), dpi=dpi)
    fig.patch.set_alpha(0.0)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.axis("off")
    ax.patch.set_alpha(0.0)
    ax.text(
        0.5,
        0.5,
        expr,
        fontsize=fontsize,
        color=color,
        ha="center",
        va="center",
    )
    fig.savefig(out, dpi=dpi, transparent=True, pad_inches=0.02)
    plt.close(fig)

    with Image.open(out) as im:
        rgba = im.convert("RGBA")
        bbox = rgba.getbbox()
        if bbox:
            pad = 10
            box = (
                max(0, bbox[0] - pad),
                max(0, bbox[1] - pad),
                min(rgba.width, bbox[2] + pad),
                min(rgba.height, bbox[3] + pad),
            )
            cropped = rgba.crop(box)
            cropped.save(out)
    return load_asset(out)


def build_custom_diagrams() -> dict[str, ImageAsset]:
    """Generate 3 custom dark-mode vector diagrams aligned with the GUI slate/cobalt palette."""
    GEN_DIR.mkdir(parents=True, exist_ok=True)
    out: dict[str, ImageAsset] = {}

    # 1. Chromosome 543-gene proportional bar diagram
    fig, ax = plt.subplots(figsize=(16.5, 2.2), dpi=300)
    fig.patch.set_alpha(0.0)
    ax.patch.set_alpha(0.0)
    ax.set_xlim(0, 543)
    ax.set_ylim(0, 10)
    ax.axis("off")

    blocks = [
        ("chords\n96", 96, "#0551EF"),
        ("verticals\n66", 66, "#2563EB"),
        ("local_braces\n128", 128, "#3B82F6"),
        ("long_braces\n124", 124, "#0284C7"),
        ("upper_h\n31", 31, "#059669"),
        ("lower_d\n31", 31, "#0F766E"),
        ("shifts\n62", 62, "#D97706"),
        ("w\n5", 10, "#DC2626"),  # widened visually from 5->10 with true label 5
    ]
    total_vis = sum(b[1] for b in blocks)
    scale = 543.0 / total_vis
    x = 0.0
    for label, vis_w, col in blocks:
        w = vis_w * scale
        rect = patches.FancyBboxPatch(
            (x + 1.2, 3.0),
            max(w - 2.4, 4.0),
            3.6,
            boxstyle="round,pad=0.0,rounding_size=0.35",
            facecolor=col,
            edgecolor="#C9D0DD",
            linewidth=0.9,
        )
        ax.add_patch(rect)
        fsize = 11 if vis_w >= 30 else 10
        ax.text(
            x + w / 2.0,
            4.8,
            label,
            color="#FFFFFF",
            fontsize=fsize,
            fontweight="bold",
            ha="center",
            va="center",
            family="Arial",
        )
        x += w

    disc_end = sum(b[1] for b in blocks[:4]) * scale
    ax.plot([1.5, 1.5, disc_end - 1.5, disc_end - 1.5], [7.2, 7.8, 7.8, 7.2], color="#8BB0FF", lw=1.8)
    ax.text(
        disc_end / 2.0,
        8.7,
        "4 Array Diskret: 414 Gen (Indeks 0..413), Topologi dan 10 Ukuran Pipa",
        color="#8BB0FF",
        fontsize=12.5,
        fontweight="bold",
        ha="center",
        va="center",
        family="Arial",
    )
    ax.plot([disc_end + 1.5, disc_end + 1.5, 541.5, 541.5], [7.2, 7.8, 7.8, 7.2], color="#53FF59", lw=1.8)
    ax.text(
        (disc_end + 543.0) / 2.0,
        8.7,
        "5 Array Kontinu: 129 Gen (414..542)",
        color="#53FF59",
        fontsize=12.5,
        fontweight="bold",
        ha="center",
        va="center",
        family="Arial",
    )
    ax.text(
        271.5,
        1.3,
        "Total Kromosom = 414 Diskret + 129 Kontinu = 543 Gen per Individu",
        color="#C7CCD5",
        fontsize=12,
        ha="center",
        va="center",
        family="Arial",
    )

    p1 = GEN_DIR / "diag_chromosome_bar.png"
    fig.savefig(p1, dpi=300, transparent=True, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    out["chromosome_bar"] = load_asset(p1)

    # 2. GA generation loop flowchart
    fig, ax = plt.subplots(figsize=(16.5, 2.55), dpi=300)
    fig.patch.set_alpha(0.0)
    ax.patch.set_alpha(0.0)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 18)
    ax.axis("off")

    steps = [
        ("Gen 0\n64 Kotak Acak", "#28364C"),
        ("FEA 2D +\nByte Cache", "#0551EF"),
        ("Ranking Deb\n(3-Tier)", "#1D4ED8"),
        ("Turnamen\nk = 3", "#2563EB"),
        ("Zone Crossover\np = 0,65", "#0284C7"),
        ("Mutasi\nAdaptif", "#0F766E"),
        ("repair()\nBatas Sah", "#D97706"),
        ("Elitisme (μ+λ)\n128 → 64", "#059669"),
    ]
    bw = 10.6
    gap = 1.9
    x0 = 0.8
    centers = []
    for i, (txt, col) in enumerate(steps):
        xi = x0 + i * (bw + gap)
        rect = patches.FancyBboxPatch(
            (xi, 6.2),
            bw,
            8.2,
            boxstyle="round,pad=0.2,rounding_size=1.0",
            facecolor=col,
            edgecolor="#C9D0DD",
            linewidth=1.0,
            alpha=0.94,
        )
        ax.add_patch(rect)
        ax.text(
            xi + bw / 2,
            10.3,
            txt,
            color="#FFFFFF",
            fontsize=10.5,
            fontweight="bold",
            ha="center",
            va="center",
            family="Arial",
        )
        centers.append(xi + bw / 2)
        if i < len(steps) - 1:
            ax.annotate(
                "",
                xy=(xi + bw + gap - 0.15, 10.3),
                xytext=(xi + bw + 0.15, 10.3),
                arrowprops=dict(arrowstyle="-|>,head_width=0.45,head_length=0.55", color="#C7CCD5", lw=1.8),
            )

    # Loop back arrow from step 8 to step 2
    y_loop = 2.6
    ax.plot([centers[7], centers[7], centers[1], centers[1]], [6.0, y_loop, y_loop, 5.7], color="#53FF59", lw=2.0)
    ax.annotate(
        "",
        xy=(centers[1], 6.0),
        xytext=(centers[1], 5.1),
        arrowprops=dict(arrowstyle="-|>,head_width=0.55,head_length=0.7", color="#53FF59", lw=2.0),
    )
    ax.text(
        (centers[1] + centers[7]) / 2,
        y_loop,
        "  Ulangi Siklus Generasi t = 1 .. 250 (16.064 Permintaan Evaluasi)  ",
        color="#53FF59",
        fontsize=11,
        fontweight="bold",
        ha="center",
        va="center",
        family="Arial",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#14171C", edgecolor="#53FF59", lw=1.0),
    )

    p2 = GEN_DIR / "diag_ga_loop.png"
    fig.savefig(p2, dpi=300, transparent=True, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    out["ga_loop"] = load_asset(p2)

    # 3. Zone Crossover color-block diagram
    fig, ax = plt.subplots(figsize=(16.5, 2.75), dpi=300)
    fig.patch.set_alpha(0.0)
    ax.patch.set_alpha(0.0)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 20)
    ax.axis("off")

    def draw_row(y_pos: float, title: str, vals: list[str], cols: list[str], note: str = ""):
        ax.text(1.0, y_pos + 1.8, title, color="#FFFFFF", fontsize=12.5, fontweight="bold", ha="left", va="center", family="Arial")
        for idx, (v, c) in enumerate(zip(vals, cols)):
            bx = 22.0 + idx * 12.2
            rect = patches.FancyBboxPatch(
                (bx, y_pos),
                11.0,
                3.6,
                boxstyle="round,pad=0.1,rounding_size=0.5",
                facecolor=c,
                edgecolor="#C9D0DD",
                linewidth=1.0,
            )
            ax.add_patch(rect)
            ax.text(bx + 5.5, y_pos + 1.8, v, color="#FFFFFF", fontsize=13.5, fontweight="bold", ha="center", va="center", family="Consolas")
        if note:
            ax.text(72.5, y_pos + 1.8, note, color="#C7CCD5", fontsize=11.5, ha="left", va="center", family="Arial")

    for idx in range(4):
        bx = 22.0 + idx * 12.2
        tag = f"Panel {idx}" + (" (Zona)" if idx in (1, 2) else "")
        col = "#EEFF53" if idx in (1, 2) else "#A2AAB8"
        ax.text(bx + 5.5, 18.2, tag, color=col, fontsize=11.5, fontweight="bold", ha="center", va="center", family="Arial")

    c_a = "#0551EF"
    c_b = "#0F766E"
    draw_row(12.6, "Induk A (chords)", ["6", "7", "7", "5"], [c_a] * 4, "local_braces A = [5, 0, 6, 4]")
    draw_row(7.4, "Induk B (chords)", ["4", "5", "6", "8"], [c_b] * 4, "local_braces B = [0, 5, 5, 0]")
    draw_row(1.6, "Anak (Zone 1..2)", ["6", "5", "6", "5"], [c_a, c_b, c_b, c_a], "local_braces Anak = [5, 5, 5, 4]")

    hi = patches.FancyBboxPatch((33.6, 1.0), 24.4, 16.0, boxstyle="round,pad=0.2,rounding_size=0.8", facecolor="none", edgecolor="#EEFF53", linewidth=2.0, linestyle="--")
    ax.add_patch(hi)

    p3 = GEN_DIR / "diag_zone_crossover.png"
    fig.savefig(p3, dpi=300, transparent=True, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    out["zone_crossover"] = load_asset(p3)

    return out


def set_shape_alpha(shape, alpha_pct: int) -> None:
    """Apply true fill transparency (alpha_pct 0..100) to a python-pptx solidFill shape."""
    sp_pr = shape._element.spPr
    solid = sp_pr.find(qn("a:solidFill"))
    if solid is None:
        return
    srgb = solid.find(qn("a:srgbClr"))
    if srgb is None:
        return
    for old in list(srgb.findall(qn("a:alpha"))):
        srgb.remove(old)
    srgb.append(parse_xml(f'<a:alpha xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" val="{alpha_pct * 1000}"/>'))


def set_line_alpha(shape, alpha_pct: int) -> None:
    ln = shape._element.spPr.find(qn("a:ln"))
    if ln is None:
        return
    solid = ln.find(qn("a:solidFill"))
    if solid is None:
        return
    srgb = solid.find(qn("a:srgbClr"))
    if srgb is None:
        return
    for old in list(srgb.findall(qn("a:alpha"))):
        srgb.remove(old)
    srgb.append(parse_xml(f'<a:alpha xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" val="{alpha_pct * 1000}"/>'))


def add_glass_card(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    fill_color: RGBColor = C_GLASS_BG,
    fill_alpha: int = 83,
    border_color: RGBColor = C_GLASS_BORDER,
    border_alpha: int = 12,
    border_pt: float = 0.75,
    radius: float = 0.06,
):
    sh = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(height),
    )
    sh.adjustments[0] = radius
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill_color
    set_shape_alpha(sh, fill_alpha)
    if border_pt > 0 and border_alpha > 0:
        sh.line.color.rgb = border_color
        sh.line.width = Pt(border_pt)
        set_line_alpha(sh, border_alpha)
    else:
        sh.line.fill.background()
    sh.shadow.inherit = False
    return sh


def add_light_frame(slide, left: float, top: float, width: float, height: float):
    sh = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(height),
    )
    sh.adjustments[0] = 0.03
    sh.fill.solid()
    sh.fill.fore_color.rgb = C_PLOT_CARD_BG
    sh.line.color.rgb = C_PLOT_BORDER
    sh.line.width = Pt(1.0)
    set_line_alpha(sh, 45)
    sh.shadow.inherit = False
    return sh


def add_picture_fit(
    slide,
    asset: ImageAsset,
    left: float,
    top: float,
    max_w: float,
    max_h: float,
    with_light_frame: bool = False,
    pad: float = 0.10,
    center: bool = True,
    hyperlink_url: str | None = None,
):
    inner_w = max_w - (2 * pad if with_light_frame else 0.0)
    inner_h = max_h - (2 * pad if with_light_frame else 0.0)
    if inner_w / inner_h > asset.aspect:
        h = inner_h
        w = h * asset.aspect
    else:
        w = inner_w
        h = w / asset.aspect

    outer_w = w + (2 * pad if with_light_frame else 0.0)
    outer_h = h + (2 * pad if with_light_frame else 0.0)
    ox = left + (max_w - outer_w) / 2.0 if center else left
    oy = top + (max_h - outer_h) / 2.0 if center else top

    if with_light_frame:
        add_light_frame(slide, ox, oy, outer_w, outer_h)
        pic = slide.shapes.add_picture(str(asset.path), Inches(ox + pad), Inches(oy + pad), Inches(w), Inches(h))
    else:
        pic = slide.shapes.add_picture(str(asset.path), Inches(ox), Inches(oy), Inches(w), Inches(h))
    if hyperlink_url:
        pic.click_action.hyperlink.address = hyperlink_url
    return (ox, oy, outer_w, outer_h)


def add_latex_pic(
    slide,
    asset: ImageAsset,
    left: float,
    top: float,
    max_w: float,
    max_h: float,
    scale_dpi: float = 280.0,
    center: bool = True,
):
    nat_w = asset.w_px / scale_dpi
    nat_h = asset.h_px / scale_dpi
    if nat_w > max_w or nat_h > max_h:
        r = min(max_w / nat_w, max_h / nat_h)
        w, h = nat_w * r, nat_h * r
    else:
        w, h = nat_w, nat_h
    x = left + (max_w - w) / 2.0 if center else left
    y = top + (max_h - h) / 2.0 if center else top
    slide.shapes.add_picture(str(asset.path), Inches(x), Inches(y), Inches(w), Inches(h))


def add_runs_paragraph(
    para,
    segments: Iterable[tuple[str, int, RGBColor, bool, str]],
    align=PP_ALIGN.LEFT,
    line_spacing: float = 1.22,
    space_after_pt: float = 5,
):
    para.alignment = align
    para.line_spacing = line_spacing
    para.space_after = Pt(space_after_pt)
    for text, size_pt, color, bold, font_name in segments:
        r = para.add_run()
        r.text = text
        r.font.name = font_name
        r.font.size = Pt(size_pt)
        r.font.color.rgb = color
        r.font.bold = bold


def add_text_box(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    lines: list[list[tuple[str, int, RGBColor, bool, str]]],
    align=PP_ALIGN.LEFT,
    valign=MSO_ANCHOR.TOP,
    line_spacing: float = 1.22,
    space_after_pt: float = 6,
):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    for idx, segs in enumerate(lines):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        add_runs_paragraph(p, segs, align=align, line_spacing=line_spacing, space_after_pt=space_after_pt)
    return tb


def set_cell_border(cell, color_hex: str = "273142", width_emu: str = "6350"):
    tc_pr = cell._tc.get_or_add_tcPr()
    for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        for old in list(tc_pr.findall(qn(tag))):
            tc_pr.remove(old)
        tc_pr.append(
            parse_xml(
                f'<{tag} xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" w="{width_emu}">'
                f'<a:solidFill><a:srgbClr val="{color_hex}"/></a:solidFill>'
                f"</{tag}>"
            )
        )


def add_styled_table(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    headers: list[str],
    rows: list[list[tuple[str, RGBColor, bool, str]]],
    col_widths: list[float],
    header_size: int = 13,
    body_size: int = 12,
    highlight_row: int | None = None,
):
    shape = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(left), Inches(top), Inches(width), Inches(height))
    tbl = shape.table
    for ci, cw in enumerate(col_widths):
        tbl.columns[ci].width = Inches(cw)

    for ci, htext in enumerate(headers):
        cell = tbl.cell(0, ci)
        cell.fill.solid()
        cell.fill.fore_color.rgb = C_TBL_HEAD
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_left = Inches(0.10)
        cell.margin_right = Inches(0.10)
        cell.margin_top = Inches(0.05)
        cell.margin_bottom = Inches(0.05)
        set_cell_border(cell, "33415C", "9525")
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT
        r = p.add_run()
        r.text = htext
        r.font.name = FONT_BODY
        r.font.size = Pt(header_size)
        r.font.bold = True
        r.font.color.rgb = C_BRAND_BLUE

    for ri, row in enumerate(rows):
        bg = C_TBL_OK if (highlight_row is not None and ri == highlight_row) else (C_TBL_ROW_A if ri % 2 == 0 else C_TBL_ROW_B)
        for ci, (txt, col, bold, fname) in enumerate(row):
            cell = tbl.cell(ri + 1, ci)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.10)
            cell.margin_right = Inches(0.10)
            cell.margin_top = Inches(0.04)
            cell.margin_bottom = Inches(0.04)
            set_cell_border(cell, "273142", "6350")
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT
            r = p.add_run()
            r.text = txt
            r.font.name = fname
            r.font.size = Pt(body_size)
            r.font.bold = bold
            r.font.color.rgb = col
    return shape


def new_slide_chrome(
    prs: Presentation,
    bg_path: Path,
    brand_path: Path,
    title: str,
    subtitle: str,
    section_tag: str,
    slide_num: int,
    total_slides: int = TOTAL_SLIDES,
    include_header: bool = True,
):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.shapes.add_picture(str(bg_path), Inches(0), Inches(0), Inches(SLIDE_W), Inches(SLIDE_H))

    if include_header:
        slide.shapes.add_picture(str(brand_path), Inches(0.80), Inches(0.35), Inches(0.38), Inches(0.38))
        add_text_box(
            slide,
            1.28,
            0.39,
            5.0,
            0.35,
            [[
                ("BridgeEvo", 15, C_BRAND_BLUE, True, FONT_DISPLAY),
                (" Studio", 15, C_WHITE, False, FONT_DISPLAY),
            ]],
            space_after_pt=0,
        )
        add_glass_card(
            slide,
            16.30,
            0.34,
            2.90,
            0.38,
            fill_color=C_ACCENT,
            fill_alpha=92,
            border_pt=0,
            radius=0.45,
        )
        add_text_box(
            slide,
            16.30,
            0.35,
            2.90,
            0.36,
            [[(section_tag, 11, C_WHITE, True, FONT_DISPLAY)]],
            align=PP_ALIGN.CENTER,
            valign=MSO_ANCHOR.MIDDLE,
            space_after_pt=0,
        )

        add_text_box(
            slide,
            0.80,
            0.84,
            18.40,
            0.66,
            [[(title, 31, C_WHITE, True, FONT_DISPLAY)]],
            space_after_pt=0,
        )
        add_text_box(
            slide,
            0.80,
            1.50,
            18.40,
            0.40,
            [[(subtitle, 14.5, C_SOFT, False, FONT_BODY)]],
            space_after_pt=0,
        )

    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.80), Inches(10.50), Inches(18.40), Inches(0.014))
    line.fill.solid()
    line.fill.fore_color.rgb = C_GLASS_BORDER
    set_shape_alpha(line, 18)
    line.line.fill.background()

    add_text_box(
        slide,
        0.80,
        10.58,
        12.0,
        0.40,
        [[
            ("Muhammad Farhan Abdul Azis (NIM 24060124140166), ", 11, C_MUTED, False, FONT_BODY),
            ("Algoritma Evolusioner", 11, C_BRAND_BLUE, True, FONT_BODY),
        ]],
        space_after_pt=0,
    )
    add_text_box(
        slide,
        16.20,
        10.58,
        3.00,
        0.40,
        [[(f"Slide {slide_num} / {total_slides}", 11, C_MUTED, True, FONT_BODY)]],
        align=PP_ALIGN.RIGHT,
        space_after_pt=0,
    )
    return slide


def verify_output_pptx(pptx_path: Path) -> None:
    """Verify slide count, zero forbidden AI-slop punctuation, and zero Segoe UI font usage."""
    prs = Presentation(str(pptx_path))
    assert len(prs.slides) == TOTAL_SLIDES, f"Expected {TOTAL_SLIDES} slides, got {len(prs.slides)}"

    forbidden_chars = ("\u2014", "\u2022", "\u2605")
    found_chars: list[tuple[int, str, str]] = []
    found_segoe: list[tuple[int, str]] = []

    def check_tf(slide_idx: int, tf) -> None:
        for para in tf.paragraphs:
            for run in para.runs:
                for ch in forbidden_chars:
                    if ch in run.text:
                        found_chars.append((slide_idx, ch, run.text))
                if run.font.name == "Segoe UI":
                    found_segoe.append((slide_idx, run.text))

    for s_idx, slide in enumerate(prs.slides, start=1):
        for sh in slide.shapes:
            if sh.has_text_frame:
                check_tf(s_idx, sh.text_frame)
            if sh.has_table:
                for row in sh.table.rows:
                    for cell in row.cells:
                        check_tf(s_idx, cell.text_frame)

    assert not found_chars, f"Forbidden punctuation found: {found_chars[:5]}"
    assert not found_segoe, f"Legacy Segoe UI font found: {found_segoe[:5]}"
    print(f"Verified 0 forbidden chars and 0 Segoe UI runs across all {len(prs.slides)} slides.")


def main(argv: list[str] | None = None) -> Path:
    parser = argparse.ArgumentParser(description="Build BridgeEvo PowerPoint deck.")
    parser.add_argument("--out", type=Path, default=OUT_PPTX, help="Output .pptx path")
    args = parser.parse_args(argv)
    target_path: Path = args.out

    bg_path = build_gui_bg()
    brand_path = build_gui_mark()
    video_thumb = build_video_thumbnail(GUI_SCREENSHOT)

    figs = {
        "before_after": load_compressed_figure(ARTIFACTS / "pulau_laut_crossing" / "before_after.png"),
        "evolution_strip": load_compressed_figure(ARTIFACTS / "pulau_laut_crossing" / "evolution_strip.png"),
        "constraints_conv": load_compressed_figure(ARTIFACTS / "pulau_laut_crossing" / "constraints_and_convergence.png"),
        "structural_resp": load_compressed_figure(ARTIFACTS / "pulau_laut_crossing" / "structural_response.png"),
        "chrom_heatmap": load_compressed_figure(ARTIFACTS / "pulau_laut_crossing" / "chromosome_heatmap.png"),
        "road_encoding": load_compressed_figure(ARTIFACTS / "pulau_laut_crossing" / "road_encoding.png"),
        "case_studies": load_compressed_figure(ARTIFACTS / "case_studies_comparison.png"),
        "multiseed_algo": load_compressed_figure(ARTIFACTS / "multiseed_algorithm_comparison.png"),
        "algo_bridges": load_compressed_figure(ARTIFACTS / "algorithm_bridges_comparison.png"),
        "sustain_cost": load_compressed_figure(ARTIFACTS / "sustainability_cost_impact.png"),
    }
    diags = build_custom_diagrams()

    tex = {
        "obj": render_latex(
            r"$\min_{\mathbf{x}}\; m(\mathbf{x}) = \sum_{e \in \mathcal{A}(\mathbf{x})} \rho A_e L_e \quad \mathrm{s.t.}\quad r_i(\mathbf{x}) \leq 1,\; i=1..12$",
            "tex_obj.png",
            fontsize=22,
        ),
        "fea_k": render_latex(
            r"$\mathbf{K}_{ff}\mathbf{u}_f = \mathbf{f}_f, \qquad \mathbf{k}_e = \frac{E A_e}{L_e}\,\mathbf{b}_e\mathbf{b}_e^{\top}$",
            "tex_fea_k.png",
            fontsize=22,
        ),
        "fea_stress": render_latex(
            r"$N_e = \frac{E A_e}{L_e}\Delta L_e, \quad \sigma_e = \frac{N_e}{A_e}, \quad P_{\mathrm{cr},e} = \frac{\pi^2 E I_e}{(K L_e)^2}$",
            "tex_fea_stress.png",
            fontsize=21,
        ),
        "viol": render_latex(
            r"$V(\mathbf{x}) = \sum_{i=1}^{12} \max\!\left(0,\; r_i(\mathbf{x}) - 1\right), \qquad \mathrm{Layak} \;\Leftrightarrow\; V(\mathbf{x}) = 0$",
            "tex_viol.png",
            fontsize=23,
        ),
        "chrom_vec": render_latex(
            r"$\mathbf{x} = \left(\, c_{96},\; v_{66},\; b^{\mathrm{loc}}_{128},\; b^{\mathrm{long}}_{124} \;\mid\; h^u_{31},\; h^l_{31},\; s^u_{31},\; s^l_{31},\; w_5 \,\right) \in \mathbb{Z}^{414} \times \mathbb{R}^{129}$",
            "tex_chrom_vec.png",
            fontsize=22,
        ),
        "deb_t0": render_latex(r"$\mathrm{Tier\;0\; (V = 0):}\quad \mathrm{rank}(\mathbf{x}) = \left(0,\; 0,\; m(\mathbf{x})\right)$", "tex_deb_t0.png", fontsize=21, color="#53FF59"),
        "deb_t1": render_latex(r"$\mathrm{Tier\;1\; (V > 0):}\quad \mathrm{rank}(\mathbf{x}) = \left(1,\; V(\mathbf{x}),\; m(\mathbf{x})\right)$", "tex_deb_t1.png", fontsize=21, color="#EEFF53"),
        "deb_t2": render_latex(r"$\mathrm{Tier\;2\; (Singular):}\quad \mathrm{rank}(\mathbf{x}) = \left(2,\; \infty,\; \infty\right)$", "tex_deb_t2.png", fontsize=21, color="#FF896F"),
        "road_eq": render_latex(
            r"$y_{\mathrm{deck}}(x) = y_{\mathrm{entry}} + \frac{y_{\mathrm{exit}} - y_{\mathrm{entry}}}{L}\,x + \sum_{m=0}^{4} w_m \sin\!\left(\frac{(m+1)\pi x}{L}\right)$",
            "tex_road_eq.png",
            fontsize=22,
        ),
        "blend": render_latex(
            r"$\mathbf{x}_{\mathrm{anak}} = \alpha\,\mathbf{x}_A + (1-\alpha)\,\mathbf{x}_B, \quad \alpha \sim \mathcal{U}(0{,}15,\; 0{,}85)$",
            "tex_blend.png",
            fontsize=21,
        ),
        "gauss": render_latex(
            r"$\Delta h_i = \mathcal{N}(0,\sigma^2)\,\exp\!\left(-\frac{(i-c)^2}{2w^2}\right)$",
            "tex_gauss.png",
            fontsize=22,
        ),
        "man_decode": render_latex(
            r"$y_{\mathrm{deck}}(160) = 30 + 6{,}0\,\sin\!\left(\frac{\pi}{2}\right) = 36{,}0\;\mathrm{m}, \qquad m_e = \rho\, A_e\, L_e$",
            "tex_man_decode.png",
            fontsize=20,
        ),
        "man_ratios": render_latex(
            r"$r_{\mathrm{disp}} = \frac{382}{400} = 0{,}955 \leq 1, \quad r_{\mathrm{ship}} = \frac{22}{20} = 1{,}10 \;\Rightarrow\; V = 1{,}10 - 1 = 0{,}10$",
            "tex_man_ratios.png",
            fontsize=19,
        ),
        "man_blend": render_latex(
            r"$h_{\mathrm{anak}}[1] = 0{,}4(34) + 0{,}6(44) = 40{,}0\;\mathrm{m}$" + "\n" + r"$w_{\mathrm{anak}}[0] = 0{,}4(4{,}0) + 0{,}6(6{,}0) = 5{,}2\;\mathrm{m}$",
            "tex_man_blend.png",
            fontsize=19,
        ),
        "man_elitism": render_latex(
            r"$P_{t+1} = \mathrm{Top}_{64}\!\left(\mathrm{sort}_{\mathrm{rank}}(P_t \cup C_t)\right), \quad |P_t \cup C_t| = 128$",
            "tex_man_elitism.png",
            fontsize=19,
            color="#53FF59",
        ),
    }

    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W)
    prs.slide_height = Inches(SLIDE_H)

    # =========================================================================
    # SLIDE 1: COVER
    # =========================================================================
    s1 = new_slide_chrome(prs, bg_path, brand_path, "", "", "", 1, include_header=False)
    s1.shapes.add_picture(str(brand_path), Inches(0.80), Inches(0.55), Inches(0.46), Inches(0.46))
    add_text_box(
        s1,
        1.38,
        0.60,
        7.5,
        0.42,
        [[
            ("BridgeEvo", 16, C_BRAND_BLUE, True, FONT_DISPLAY),
            (" Studio", 16, C_WHITE, False, FONT_DISPLAY),
            (", Proyek Algoritma Evolusioner", 14, C_MUTED, False, FONT_BODY),
        ]],
        space_after_pt=0,
    )
    add_text_box(
        s1,
        0.80,
        1.75,
        8.60,
        3.10,
        [
            [("Optimasi Evolusioner", 45, C_WHITE, True, FONT_DISPLAY)],
            [("Jembatan Rangka", 45, C_WHITE, True, FONT_DISPLAY)],
            [("Baja 320 m", 45, C_BLUE, True, FONT_DISPLAY)],
        ],
        line_spacing=1.10,
        space_after_pt=2,
    )
    add_text_box(
        s1,
        0.80,
        5.00,
        8.50,
        1.20,
        [[
            ("Prototipe akademik berbasis ", 18, C_SOFT, False, FONT_BODY),
            ("Structured Genetic Algorithm", 18, C_WHITE, True, FONT_BODY),
            (" dan ", 18, C_SOFT, False, FONT_BODY),
            ("FEA 2D Cholesky", 18, C_WHITE, True, FONT_BODY),
            (" untuk studi kasus penyeberangan maritim Selat Laut.", 18, C_SOFT, False, FONT_BODY),
        ]],
        line_spacing=1.35,
    )

    kpis_s1 = [
        ("320 m", "Bentang Tunggal (32 Panel)", C_WHITE),
        ("543", "Gen Campuran (9 Array)", C_BRAND_BLUE),
        ("12 / 12", "Kendala Rekayasa Terpenuhi", C_OK),
        ("-65,8%", "Reduksi Massa vs Layak 1", C_CYAN),
    ]
    for i, (val, lbl, col) in enumerate(kpis_s1):
        cx = 0.80 + (i % 2) * 4.30
        cy = 6.50 + (i // 2) * 1.45
        add_glass_card(s1, cx, cy, 4.10, 1.25, fill_alpha=83, border_alpha=14)
        add_text_box(
            s1,
            cx + 0.22,
            cy + 0.14,
            3.66,
            1.00,
            [[(val, 25, col, True, FONT_DISPLAY)], [(lbl, 12.5, C_SOFT, False, FONT_BODY)]],
            line_spacing=1.15,
            space_after_pt=2,
        )

    add_glass_card(s1, 9.55, 1.05, 9.65, 8.85, fill_alpha=78, border_alpha=14)
    add_picture_fit(s1, figs["before_after"], 9.85, 1.35, 9.05, 6.20, with_light_frame=True, pad=0.12)
    add_text_box(
        s1,
        9.85,
        7.85,
        9.05,
        1.80,
        [
            [("Penemuan Bentuk Tanpa Prior Geometri (Selat Laut, Batas Datar +96 m)", 16, C_WHITE, True, FONT_BODY)],
            [("- Gen 0 Acak Netral: ", 14, C_MUTED, False, FONT_BODY), ("4.907,1 t (V = 14,35), ", 14, C_BAD, True, FONT_BODY), ("menabrak alur pelayaran +25,0 m", 14, C_SOFT, False, FONT_BODY)],
            [("- Gen 57 Layak Pertama: ", 14, C_MUTED, False, FONT_BODY), ("6.813,0 t, 12/12 kendala terpenuhi", 14, C_WARN, True, FONT_BODY)],
            [("- Gen 250 Pemenang: ", 14, C_MUTED, False, FONT_BODY), ("2.329,3 t (279 batang aktif, rasio maks 0,990, lendutan 382,0 mm)", 14, C_OK, True, FONT_BODY)],
        ],
        line_spacing=1.28,
        space_after_pt=4,
    )

    # =========================================================================
    # SLIDE 2: IDENTITAS PENYUSUN
    # =========================================================================
    s2 = new_slide_chrome(
        prs,
        bg_path,
        brand_path,
        "Identitas Penyusun & Ruang Lingkup",
        "Tugas Besar Mata Kuliah Algoritma Evolusioner (Tahun Akademik 2026)",
        "IDENTITAS",
        2,
    )
    add_glass_card(s2, 0.80, 2.15, 11.20, 4.45, fill_alpha=83, border_alpha=14)
    add_text_box(
        s2,
        1.20,
        2.45,
        10.40,
        3.90,
        [
            [("PENYUSUN PROYEK", 13, C_BRAND_BLUE, True, FONT_DISPLAY)],
            [("Muhammad Farhan Abdul Azis", 32, C_WHITE, True, FONT_DISPLAY)],
            [("NIM :  24060124140166", 21, C_CYAN, True, FONT_MONO)],
            [("Mata Kuliah :  Algoritma Evolusioner", 20, C_SOFT, True, FONT_BODY)],
            [("Topik :  Optimasi Struktur Jembatan Rangka Pipa Baja 320 m (Structured GA + FEA 2D)", 15.5, C_MUTED, False, FONT_BODY)],
        ],
        line_spacing=1.35,
        space_after_pt=8,
    )

    stats_s2 = [
        ("543 Gen", "414 Diskret + 129 Kontinu", C_BRAND_BLUE),
        ("16.064", "Evaluasi FEA / Skenario (Pop 64 x Gen 250)", C_BLUE),
        ("3 Skenario", "Selat Laut (+96 m), Cliff (+100 m), Surge (+84 m)", C_CYAN),
        ("5 Algoritma", "Structured GA vs (1+λ)-ES, PSO, DE, Random", C_OK),
    ]
    for idx, (st_val, st_lbl, st_col) in enumerate(stats_s2):
        bx = 12.25 + (idx % 2) * 3.55
        by = 2.15 + (idx // 2) * 2.30
        add_glass_card(s2, bx, by, 3.35, 2.15, fill_alpha=83, border_alpha=12)
        add_text_box(
            s2,
            bx + 0.20,
            by + 0.30,
            2.95,
            1.65,
            [[(st_val, 24, st_col, True, FONT_DISPLAY)], [(st_lbl, 13, C_SOFT, False, FONT_BODY)]],
            line_spacing=1.25,
            space_after_pt=6,
        )

    cards_s2 = [
        ("01. Fokus Teori & Kromosom", "Menjelaskan struktur kromosom 543 gen (9 array), encoding profil jalan Fourier, pemeringkatan Deb, serta simulasi perhitungan manual langkah demi langkah.", C_BRAND_BLUE),
        ("02. Pembuktian Komparatif Adil", "Membandingkan Structured GA dengan 4 algoritma pembanding pada anggaran identik (7.680 evaluasi FEA per seed, 5 random seed) untuk membuktikan peran operator terstruktur.", C_BLUE),
        ("03. Prototipe & GUI Interaktif", "Dilengkapi mesin FEA 2D Cholesky terverifikasi, 3 studi kasus batas ketinggian datar, dan antarmuka web BridgeEvo Studio (replay 2D/3D serta eksekusi Live GA).", C_OK),
    ]
    for i, (ct, cb, cc) in enumerate(cards_s2):
        cx = 0.80 + i * 6.20
        add_glass_card(s2, cx, 6.85, 6.00, 3.35, fill_alpha=83, border_alpha=12)
        add_text_box(
            s2,
            cx + 0.25,
            7.10,
            5.50,
            2.85,
            [[(ct, 17, cc, True, FONT_BODY)], [(cb, 14, C_SOFT, False, FONT_BODY)]],
            line_spacing=1.35,
            space_after_pt=10,
        )

    # =========================================================================
    # SLIDE 3: DEMO VIDEO: BRIDGEEVO STUDIO (RESERVED AT BEGINNING)
    # =========================================================================
    s3 = new_slide_chrome(
        prs,
        bg_path,
        brand_path,
        "Demo Video: BridgeEvo Studio",
        "Pratinjau antarmuka interaktif dan alur demonstrasi aplikasi sebelum masuk ke pembahasan teknis",
        "DEMO VIDEO",
        3,
    )
    # Left main glass card + recessed well holding 16:9 clickable thumbnail
    yt_url = "https://youtu.be/Fr82_Il2U-w"
    gh_url = "https://github.com/Lescovar42/Alevo-UAS-Project"

    add_glass_card(s3, 0.80, 2.05, 12.40, 8.22, fill_alpha=83, border_alpha=14)
    add_glass_card(s3, 1.00, 2.25, 12.00, 6.75, fill_color=C_WELL_BG, fill_alpha=95, border_color=C_BLUE, border_alpha=24, radius=0.03)
    add_picture_fit(s3, video_thumb, 1.00, 2.25, 12.00, 6.75, hyperlink_url=yt_url)
    add_text_box(
        s3,
        1.05,
        9.16,
        11.90,
        1.00,
        [
            [("Tangkapan layar BridgeEvo Studio pada skenario Selat Laut (Gen 250, Layak 12/12, massa 2.329,3 t).", 14, C_WHITE, True, FONT_BODY)],
            [("Klik thumbnail atau tautan YouTube di sebelah kanan untuk membuka video demonstrasi.", 13, C_MUTED, False, FONT_BODY)],
        ],
        line_spacing=1.24,
        space_after_pt=3,
    )

    # Right top card: Clickable Video & GitHub Repo links
    add_glass_card(s3, 13.45, 2.05, 5.75, 3.20, fill_alpha=83, border_alpha=14)
    add_text_box(
        s3,
        13.70,
        2.18,
        5.25,
        0.38,
        [[("TAUTAN VIDEO & REPOSITORI", 14.5, C_BRAND_BLUE, True, FONT_DISPLAY)]],
        space_after_pt=0,
    )
    add_text_box(
        s3,
        13.70,
        2.58,
        5.25,
        0.26,
        [[("Video Demo (YouTube):", 11.5, C_MUTED, True, FONT_BODY)]],
        space_after_pt=0,
    )
    yt_card = add_glass_card(s3, 13.70, 2.86, 5.25, 0.56, fill_color=C_WELL_BG, fill_alpha=95, border_color=C_ACCENT, border_alpha=75, border_pt=1.0, radius=0.14)
    yt_card.click_action.hyperlink.address = yt_url
    tb_yt = add_text_box(
        s3,
        13.84,
        2.90,
        4.97,
        0.48,
        [[(yt_url, 13.5, C_BRAND_BLUE, True, FONT_MONO)]],
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
        space_after_pt=0,
    )
    yt_box = slide3_yt_card = None
    tb_yt.click_action.hyperlink.address = yt_url

    add_text_box(
        s3,
        13.70,
        3.52,
        5.25,
        0.26,
        [[("Source Code (GitHub):", 11.5, C_MUTED, True, FONT_BODY)]],
        space_after_pt=0,
    )
    gh_card = add_glass_card(s3, 13.70, 3.80, 5.25, 0.56, fill_color=C_WELL_BG, fill_alpha=95, border_color=C_BLUE, border_alpha=45, border_pt=0.9, radius=0.14)
    gh_card.click_action.hyperlink.address = gh_url
    tb_gh = add_text_box(
        s3,
        13.80,
        3.84,
        5.05,
        0.48,
        [[(gh_url, 11.0, C_CYAN, True, FONT_MONO)]],
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
        space_after_pt=0,
    )
    tb_gh.click_action.hyperlink.address = gh_url

    add_text_box(
        s3,
        13.70,
        4.50,
        5.25,
        0.65,
        [[("GUI Lokal: ", 11.5, C_MUTED, False, FONT_BODY), ("python -m bridge_evo_gui --port 8080", 11.5, C_SOFT, True, FONT_MONO)]],
        line_spacing=1.20,
        space_after_pt=0,
    )

    # Right bottom card: 4-minute timestamp structure
    add_glass_card(s3, 13.45, 5.45, 5.75, 4.82, fill_alpha=83, border_alpha=14)
    add_text_box(
        s3,
        13.70,
        5.64,
        5.25,
        4.45,
        [
            [("ALUR DEMO SINGKAT (4 MENIT)", 15, C_OK, True, FONT_DISPLAY)],
            [("00:00  ", 13.5, C_BLUE, True, FONT_MONO), ("Konteks bentang 320 m dan kondisi Gen 0 kotak netral (V = 14,35)", 13.5, C_SOFT, False, FONT_BODY)],
            [("00:45  ", 13.5, C_BLUE, True, FONT_MONO), ("Evolusi Gen 0 ke Gen 250 (Gen 57 layak, reduksi -65,8%) serta inspeksi 2D/3D", 13.5, C_SOFT, False, FONT_BODY)],
            [("02:15  ", 13.5, C_BLUE, True, FONT_MONO), ("Tab Compare: perbandingan 3 studi kasus batas datar dan 5 algoritma (5 seed)", 13.5, C_SOFT, False, FONT_BODY)],
            [("03:25  ", 13.5, C_BLUE, True, FONT_MONO), ("Tab Live GA: eksekusi real-time (SSE) dan ringkasan hasil", 13.5, C_SOFT, False, FONT_BODY)],
        ],
        line_spacing=1.30,
        space_after_pt=8,
    )

    # =========================================================================
    # SLIDE 4: AGENDA PRESENTASI
    # =========================================================================
    s4 = new_slide_chrome(
        prs,
        bg_path,
        brand_path,
        "Agenda & Alur Pembahasan",
        "Struktur 19 slide: dari demo aplikasi & urgensi hingga teori manual dan benchmark 5 algoritma",
        "AGENDA",
        4,
    )
    agenda_blocks = [
        ("A. Masalah & Model Fisika (Slide 5-8)", [
            "01. Urgensi & Perumusan Masalah (320 m)",
            "02. Model Fisika FEA 2D Cholesky (4 Beban)",
            "03. 12 Kendala Rekayasa & Total Pelanggaran V",
            "04. Tabel Rincian Lengkap 12 Rasio Kendala",
        ], C_BRAND_BLUE),
        ("B. Kromosom & Algoritma GA (Slide 9-13)", [
            "05. Struktur Kromosom: 543 Gen dalam 9 Array",
            "06. Peta Heatmap 543 Gen & 10 Profil Pipa",
            "07. Siklus Generasi GA & Pemeringkatan 3-Tier Deb",
            "08. Encoding Jalan Fourier & Gen 0 Netral",
            "09. Operator Khusus Rangka, Mutasi Adaptif & Repair",
        ], C_BLUE),
        ("C. Simulasi Teori Manual (Slide 14-15)", [
            "10. Perhitungan Manual (1/2): Decode, FEA & Turnamen",
            "11. Perhitungan Manual (2/2): Crossover, Mutasi & Elitisme",
        ], C_CYAN),
        ("D. Hasil, Benchmark & Penutup (Slide 16-19)", [
            "12. Hasil Studi Kasus Utama: Selat Laut (+96 m)",
            "13. Benchmark Adil 5 Algoritma (5 Seed x 7.680 FEA)",
            "14. Perbandingan 3 Studi Kasus & Estimasi Biaya/CO₂",
            "15. GUI BridgeEvo Studio, Kesimpulan & Batasan",
        ], C_OK),
    ]
    for i, (ht, items, hc) in enumerate(agenda_blocks):
        bx = 0.80 + (i % 2) * 5.25
        by = 2.08 if i < 2 else 6.12
        bh = 3.85 if i < 2 else 4.10
        add_glass_card(s4, bx, by, 5.05, bh, fill_alpha=83, border_alpha=12)
        lines = [[(ht, 15.5, hc, True, FONT_BODY)]]
        for it in items:
            lines.append([(it, 13, C_SOFT, False, FONT_BODY)])
        add_text_box(s4, bx + 0.22, by + 0.18, 4.61, bh - 0.30, lines, line_spacing=1.25, space_after_pt=5)

    add_glass_card(s4, 11.35, 2.08, 7.85, 8.14, fill_alpha=80, border_alpha=14)
    add_text_box(
        s4,
        11.60,
        2.25,
        7.35,
        0.55,
        [[("Preview Evolusi Bentuk: Kotak Acak (Gen 0) → Struktur Optimal (Gen 250)", 14, C_WHITE, True, FONT_BODY)]],
        align=PP_ALIGN.CENTER,
        space_after_pt=0,
    )
    add_picture_fit(s4, figs["evolution_strip"], 11.55, 2.82, 7.45, 5.95, with_light_frame=True, pad=0.10)
    add_text_box(
        s4,
        11.60,
        8.95,
        7.35,
        1.15,
        [[
            ("6 tonggak evolusi menunjukkan penemuan alami ruang pelengkung di atas alur pelayaran (", 13, C_SOFT, False, FONT_BODY),
            ("Gen 57: 6.813,0 t", 13, C_WARN, True, FONT_BODY),
            (") lalu pemangkasan batang hingga ", 13, C_SOFT, False, FONT_BODY),
            ("2.329,3 t (-65,8%)", 13, C_OK, True, FONT_BODY),
            (".", 13, C_SOFT, False, FONT_BODY),
        ]],
        align=PP_ALIGN.CENTER,
        line_spacing=1.30,
    )

    # =========================================================================
    # SLIDE 5: URGENSI PENELITIAN & PERUMUSAN MASALAH
    # =========================================================================
    s5 = new_slide_chrome(
        prs,
        bg_path,
        brand_path,
        "Urgensi Penelitian & Perumusan Masalah",
        "Mengapa perancangan jembatan maritim bentang panjang membutuhkan Algoritma Evolusioner",
        "URGENSI",
        5,
    )
    urgency_cards = [
        (
            "01. URGENSI INFRASTRUKTUR, BIAYA & KARBON",
            C_BAD,
            2.05,
            2.56,
            [
                "Indonesia sebagai negara kepulauan membutuhkan jembatan maritim bentang panjang (studi kasus koridor Selat Laut 320 m) yang kuat menahan beban berat tanpa memutus alur pelayaran.",
                "Baja struktural merupakan penyumbang biaya dan emisi karbon terbesar (~1,85 tCO₂e/ton). Desain yang berhenti di 'asal aman' berisiko memboroskan ratusan miliar rupiah dan ribuan ton CO₂.",
            ],
            C_SOFT,
        ),
        (
            "02. KEBUNTUAN DESAIN MANUAL & OPTIMASI KLASIK",
            C_WARN,
            4.82,
            2.56,
            [
                "Perancangan manual (trial-and-error) hanya sanggup menguji 2-3 bentuk baku (box atau arch standar), sehingga topologi efisien di luar kebiasaan jarang ditemukan.",
                "Metode gradien/kalkulus klasik gagal diterapkan karena variabel bersifat campuran (diskret: hapus/pilih 10 ukuran pipa; kontinu: koordinat simpul) dan kendala tekuk serta navigasi bersifat non-linear tak-terdiferensiasi.",
            ],
            C_SOFT,
        ),
        (
            "03. LEDAKAN KOMBINATORIAL & SOLUSI EVOLUSIONER",
            C_CYAN,
            7.59,
            2.66,
            [
                "Kombinasi 414 batang pipa saja mencapai 10¹⁶² x 11²⁵² ≈ 10⁴²⁴ konfigurasi, ditambah 129 variabel bentuk kontinu. Pencarian brute-force atau acak mustahil secara komputasi.",
                "Structured GA mengatasi kebuntuan ini dengan mengoptimalkan topologi, ukuran pipa, bentuk rangka, dan profil lengkung jalan secara simultan dari nol tanpa menebak bentuk awal.",
            ],
            C_OK,
        ),
    ]
    for title_txt, hdr_col, cy, ch, paras, second_col in urgency_cards:
        add_glass_card(s5, 0.80, cy, 9.15, ch, fill_alpha=83, border_alpha=14)
        add_text_box(
            s5,
            1.02,
            cy + 0.14,
            8.71,
            ch - 0.24,
            [
                [(title_txt, 14.5, hdr_col, True, FONT_DISPLAY)],
                [(paras[0], 13.2, C_SOFT, False, FONT_BODY)],
                [(paras[1], 13.2, second_col, False, FONT_BODY)],
            ],
            line_spacing=1.22,
            space_after_pt=5,
        )

    # Right Top Card: Comparison Table
    add_glass_card(s5, 10.20, 2.05, 9.00, 4.35, fill_alpha=83, border_alpha=14)
    add_text_box(
        s5,
        10.42,
        2.19,
        8.56,
        0.38,
        [[("PERBANDINGAN PENDEKATAN DESAIN JEMBATAN", 14.5, C_BRAND_BLUE, True, FONT_DISPLAY)]],
        space_after_pt=0,
    )
    add_styled_table(
        s5,
        10.42,
        2.60,
        8.56,
        3.55,
        ["Pendekatan", "Eksplorasi Bentuk", "Skala 543D & Kendala", "Keterbatasan / Nilai"],
        [
            [("Desain Manual", C_WHITE, True, FONT_BODY), ("2-3 template baku", C_SOFT, False, FONT_BODY), ("Lambat (trial-error)", C_SOFT, False, FONT_BODY), ("Berhenti saat aman, boros baja", C_SOFT, False, FONT_BODY)],
            [("Optimasi Gradien", C_WHITE, True, FONT_BODY), ("Hanya kontinu mulus", C_SOFT, False, FONT_BODY), ("Gagal di diskret/tekuk", C_SOFT, False, FONT_BODY), ("Terjebak minimum lokal", C_SOFT, False, FONT_BODY)],
            [("Brute-Force / Acak", C_WHITE, True, FONT_BODY), ("Tak terarah", C_SOFT, False, FONT_BODY), ("Mustahil (~10⁴²⁴ state)", C_BAD, False, FONT_BODY), ("0% layak (gagal kendala)", C_BAD, False, FONT_BODY)],
            [("Structured GA", C_OK, True, FONT_BODY), ("Simultan 9 Array", C_OK, False, FONT_BODY), ("Lolos 12/12 kendala", C_OK, False, FONT_BODY), ("Hemat hingga 65,8% massa baja", C_OK, True, FONT_BODY)],
        ],
        [2.05, 1.90, 2.15, 2.46],
        header_size=12,
        body_size=11.5,
        highlight_row=3,
    )

    # Right Bottom Card: Problem Formulation + Objective Eq
    add_glass_card(s5, 10.20, 6.62, 9.00, 3.63, fill_alpha=83, border_alpha=14)
    add_text_box(
        s5,
        10.42,
        6.78,
        8.56,
        1.40,
        [
            [("PERUMUSAN MASALAH (STUDI KASUS SELAT LAUT)", 14.5, C_BRAND_BLUE, True, FONT_DISPLAY)],
            [("- Bentang tunggal 320 m (32 panel), alur pelayaran selebar 120 m (atap kapal +25,0 m), batas ketinggian datar +96 m.", 13, C_SOFT, False, FONT_BODY)],
            [("- Mencari desain dengan 0 pelanggaran kendala (V = 0) sekaligus meminimalkan total massa baja:", 13, C_SOFT, False, FONT_BODY)],
        ],
        line_spacing=1.22,
        space_after_pt=4,
    )
    add_latex_pic(s5, tex["obj"], 10.42, 8.22, 8.56, 0.82)
    add_text_box(
        s5,
        10.42,
        9.22,
        8.56,
        0.88,
        [[
            ("Dampak Terukur: ", 13, C_OK, True, FONT_BODY),
            ("Reduksi massa -65,8% vs desain layak pertama (estimasi hemat Rp 251,1 M dan 8.295 tCO₂e pada studi kasus utama).", 13, C_SOFT, False, FONT_BODY),
        ]],
        line_spacing=1.24,
    )

    # =========================================================================
    # SLIDE 6: MODEL FISIKA FEA 2D & PEMBEBANAN STATIS
    # =========================================================================
    s6 = new_slide_chrome(
        prs,
        bg_path,
        brand_path,
        "Model Fisika FEA 2D & 4 Kasus Pembebanan",
        "Analisis elemen hingga rangka sendi-elastis linier menggunakan faktorisasi Cholesky berskala diagonal",
        "FISIKA",
        6,
    )
    add_glass_card(s6, 0.80, 2.08, 9.20, 4.35, fill_alpha=83, border_alpha=14)
    add_text_box(
        s6,
        1.05,
        2.25,
        8.70,
        2.10,
        [
            [("SOLVER MATRIKS KEKAKUAN & STABILITAS", 15.5, C_BRAND_BLUE, True, FONT_DISPLAY)],
            [("- Model Elemen: ", 14, C_WHITE, True, FONT_BODY), ("Rangka 2D sendi-elastis (99 simpul, 198 DOF; 3 DOF tumpuan tetap: sendi kiri u_x, u_y dan rol kanan u_y).", 14, C_SOFT, False, FONT_BODY)],
            [("- Material Baja: ", 14, C_WHITE, True, FONT_BODY), ("E = 200 GPa, tegangan leleh f_y = 355 MPa, ρ = 7.850 kg/m³, faktor keamanan SF = 1,5 (K_e = 1,0).", 14, C_SOFT, False, FONT_BODY)],
            [("- Verifikasi Numerik: ", 14, C_WHITE, True, FONT_BODY), ("Penskalaan diagonal K_ff, faktorisasi Cholesky; ditolak (Tier 2) jika pivot < 10⁻⁶ atau residu > 10⁻⁷.", 14, C_SOFT, False, FONT_BODY)],
        ],
        line_spacing=1.25,
        space_after_pt=5,
    )
    add_latex_pic(s6, tex["fea_k"], 1.05, 4.48, 8.70, 0.82)
    add_latex_pic(s6, tex["fea_stress"], 1.05, 5.40, 8.70, 0.90)

    add_glass_card(s6, 0.80, 6.62, 9.20, 3.64, fill_alpha=83, border_alpha=12)
    add_text_box(
        s6,
        1.05,
        6.78,
        8.70,
        3.35,
        [
            [("4 KASUS PEMBEBANAN STATIS + BERAT SENDIRI", 15.5, C_CYAN, True, FONT_DISPLAY)],
            [("- Berat Sendiri & Beban Mati: ", 14, C_WHITE, True, FONT_BODY), ("Massa pipa (ρ A L g) ditambah beban garis dek 8 kN/m (ditransfer merata ke simpul dek).", 14, C_SOFT, False, FONT_BODY)],
            [("- Beban Hidup (140 kN / simpul internal): ", 14, C_WHITE, True, FONT_BODY), ("Dievaluasi simultan dalam satu faktorisasi K_ff untuk 4 skenario:", 14, C_SOFT, False, FONT_BODY)],
            [("   1) Full deck     2) Left half (x ≤ L/2)     3) Right half (x ≥ L/2)     4) Central patch", 13.5, C_WHITE, True, FONT_BODY)],
            [("- Batas Layan L/800: ", 14, C_WHITE, True, FONT_BODY), ("Lendutan vertikal maksimum di seluruh kasus beban harus ≤ 400 mm.", 14, C_OK, True, FONT_BODY)],
        ],
        line_spacing=1.26,
        space_after_pt=5,
    )

    add_glass_card(s6, 10.25, 2.08, 8.95, 8.18, fill_alpha=80, border_alpha=14)
    add_text_box(
        s6,
        10.45,
        2.22,
        8.55,
        0.42,
        [[("Respons Struktural Desain Akhir: Gaya Aksial, Utilisasi & Lendutan", 14, C_WHITE, True, FONT_BODY)]],
        align=PP_ALIGN.CENTER,
        space_after_pt=0,
    )
    add_picture_fit(s6, figs["structural_resp"], 10.45, 2.68, 8.55, 7.38, with_light_frame=True, pad=0.10)

    # =========================================================================
    # SLIDE 7: 12 KENDALA REKAYASA & PELANGGARAN V
    # =========================================================================
    s7 = new_slide_chrome(
        prs,
        bg_path,
        brand_path,
        "12 Kendala Rekayasa & Fungsi Pelanggaran V",
        "Setiap desain dievaluasi oleh 12 rasio kendala tak-berdimensi terhadap batas aman r_i ≤ 1,00",
        "KENDALA",
        7,
    )
    add_glass_card(s7, 0.80, 2.08, 6.20, 2.82, fill_alpha=83, border_alpha=14)
    add_text_box(
        s7,
        1.02,
        2.22,
        5.76,
        1.30,
        [
            [("DEFINISI KELAYAKAN", 15, C_BRAND_BLUE, True, FONT_DISPLAY)],
            [("Setiap rasio r_i ≤ 1,00 berarti aman. Kelebihan r_i - 1,00 dijumlahkan menjadi total pelanggaran V:", 13.5, C_SOFT, False, FONT_BODY)],
        ],
        line_spacing=1.24,
        space_after_pt=4,
    )
    add_latex_pic(s7, tex["viol"], 0.96, 3.65, 5.88, 1.05)

    add_glass_card(s7, 7.20, 2.08, 5.80, 2.82, fill_alpha=83, border_alpha=12)
    add_text_box(
        s7,
        7.42,
        2.22,
        5.36,
        2.55,
        [
            [("KENDALA STRUKTURAL (r₁-r₃)", 15, C_CYAN, True, FONT_DISPLAY)],
            [("1. Tegangan (Stress): ", 13, C_WHITE, True, FONT_BODY), ("|σ_e| ≤ f_y / 1,5 (236,7 MPa).", 13, C_SOFT, False, FONT_BODY)],
            [("2. Tekuk Euler: ", 13, C_WHITE, True, FONT_BODY), ("Gaya tekan |N_e| ≤ P_cr / 1,5.", 13, C_SOFT, False, FONT_BODY)],
            [("3. Lendutan: ", 13, C_WHITE, True, FONT_BODY), ("|u_max| ≤ 400 mm di 4 kasus beban.", 13, C_SOFT, False, FONT_BODY)],
            [("Selat Laut Gen 250: ", 13, C_OK, True, FONT_BODY), ("max(r) = 0,990; u_max = 382,0 mm.", 13, C_OK, True, FONT_BODY)],
        ],
        line_spacing=1.25,
        space_after_pt=4,
    )

    add_glass_card(s7, 13.20, 2.08, 6.00, 2.82, fill_alpha=83, border_alpha=12)
    add_text_box(
        s7,
        13.42,
        2.22,
        5.56,
        2.55,
        [
            [("NAVIGASI, AMPLOP & GEOMETRI (r₄-r₁₂)", 15, C_WARN, True, FONT_DISPLAY)],
            [("4-5. Navigasi & Atas: ", 13, C_WHITE, True, FONT_BODY), ("Ruang kapal ≥ 22 m & batas datar +96 m.", 13, C_SOFT, False, FONT_BODY)],
            [("6-8. Jalan Raya: ", 13, C_WHITE, True, FONT_BODY), ("Grade ≤ 6,5%, Δ grade ≤ 1,0%, dek ≤ 68 m.", 13, C_SOFT, False, FONT_BODY)],
            [("9-12. Rangka & Air: ", 13, C_WHITE, True, FONT_BODY), ("Tinggi atas ≥ 14 m, bawah ≥ 6 m, freeboard ≥ 2 m, crown.", 13, C_SOFT, False, FONT_BODY)],
        ],
        line_spacing=1.25,
        space_after_pt=4,
    )

    add_glass_card(s7, 0.80, 5.08, 18.40, 5.20, fill_alpha=80, border_alpha=14)
    add_picture_fit(s7, figs["constraints_conv"], 1.00, 5.22, 18.00, 4.92, with_light_frame=True, pad=0.10)

    # =========================================================================
    # SLIDE 8: TABEL LENGKAP 12 RASIO KENDALA
    # =========================================================================
    s8 = new_slide_chrome(
        prs,
        bg_path,
        brand_path,
        "Daftar Lengkap 12 Rasio Kendala Rekayasa",
        "Verifikasi eksplisit setiap kendala dari source code (constraints.py) terhadap desain akhir Selat Laut (Gen 250)",
        "VERIFIKASI",
        8,
    )
    c12_headers = ["#", "Nama Kendala", "Kategori", "Rumus / Batas Izin", "Nilai & Status Selat Laut (Gen 250)"]
    c12_rows = [
        [("1", C_BRAND_BLUE, True, FONT_MONO), ("Stress", C_WHITE, True, FONT_BODY), ("Struktural", C_CYAN, False, FONT_BODY), ("max(|σ_e|) / (f_y / 1,5) ≤ 1,00 (236,7 MPa)", C_SOFT, False, FONT_BODY), ("0,910 ≤ 1,00 (Aman)", C_OK, True, FONT_BODY)],
        [("2", C_BRAND_BLUE, True, FONT_MONO), ("Euler", C_WHITE, True, FONT_BODY), ("Struktural", C_CYAN, False, FONT_BODY), ("max(-N_e * SF) / P_cr,e ≤ 1,00 (tekuk tekan)", C_SOFT, False, FONT_BODY), ("0,990 ≤ 1,00 (Kendala Aktif)", C_OK, True, FONT_BODY)],
        [("3", C_BRAND_BLUE, True, FONT_MONO), ("Displacement", C_WHITE, True, FONT_BODY), ("Struktural", C_CYAN, False, FONT_BODY), ("max(|u_y|) / (L / 800) ≤ 1,00 (400 mm)", C_SOFT, False, FONT_BODY), ("382,0 mm / 400 = 0,955 (Aman)", C_OK, True, FONT_BODY)],
        [("4", C_BRAND_BLUE, True, FONT_MONO), ("Ship clearance", C_WHITE, True, FONT_BODY), ("Navigasi", C_WARN, False, FONT_BODY), ("22,0 m / min(y_bawah - HHWL) ≤ 1,00 (x=110..230)", C_SOFT, False, FONT_BODY), ("23,47 m ≥ 22,0 m (+1,47 m margin)", C_OK, True, FONT_BODY)],
        [("5", C_BRAND_BLUE, True, FONT_MONO), ("Height envelope", C_WHITE, True, FONT_BODY), ("Amplop Atas", C_WARN, False, FONT_BODY), ("(y_atas + R_pipa(1+s)) / 96,0 m ≤ 1,00", C_SOFT, False, FONT_BODY), ("Seluruh simpul & pipa ≤ +96,0 m", C_OK, True, FONT_BODY)],
        [("6", C_BRAND_BLUE, True, FONT_MONO), ("Road grade", C_WHITE, True, FONT_BODY), ("Jalan Raya", C_BLUE, False, FONT_BODY), ("max(|Δy_deck / Δx|) / 0,065 ≤ 1,00 (≤ 6,5%)", C_SOFT, False, FONT_BODY), ("6,10% ≤ 6,50% (0,939)", C_OK, True, FONT_BODY)],
        [("7", C_BRAND_BLUE, True, FONT_MONO), ("Grade change", C_WHITE, True, FONT_BODY), ("Jalan Raya", C_BLUE, False, FONT_BODY), ("max(|Δgrade|) / 0,010 ≤ 1,00 (≤ 1,0% / panel)", C_SOFT, False, FONT_BODY), ("≤ 0,010 (Transisi halus)", C_OK, True, FONT_BODY)],
        [("8", C_BRAND_BLUE, True, FONT_MONO), ("Deck elevation", C_WHITE, True, FONT_BODY), ("Jalan Raya", C_BLUE, False, FONT_BODY), ("max(y_deck) / 68,0 m ≤ 1,00", C_SOFT, False, FONT_BODY), ("Maks +35,97 m ≤ 68,0 m", C_OK, True, FONT_BODY)],
        [("9", C_BRAND_BLUE, True, FONT_MONO), ("Min upper depth", C_WHITE, True, FONT_BODY), ("Geometri", C_BRAND_BLUE, False, FONT_BODY), ("14,0 m / min(upper_heights) ≤ 1,00", C_SOFT, False, FONT_BODY), ("≥ 14,0 m sepanjang bentang", C_OK, True, FONT_BODY)],
        [("10", C_BRAND_BLUE, True, FONT_MONO), ("Min lower depth", C_WHITE, True, FONT_BODY), ("Geometri", C_BRAND_BLUE, False, FONT_BODY), ("6,0 m / min(lower_depths) ≤ 1,00", C_SOFT, False, FONT_BODY), ("≥ 6,0 m sepanjang bentang", C_OK, True, FONT_BODY)],
        [("11", C_BRAND_BLUE, True, FONT_MONO), ("Water freeboard", C_WHITE, True, FONT_BODY), ("Navigasi", C_WARN, False, FONT_BODY), ("(HHWL + 2,0 m) / min(y_bawah seluruh bentang) ≤ 1,00", C_SOFT, False, FONT_BODY), ("Jauh di atas +5,0 m (Aman)", C_OK, True, FONT_BODY)],
        [("12", C_BRAND_BLUE, True, FONT_MONO), ("Road crown", C_WHITE, True, FONT_BODY), ("Jalan Raya", C_BLUE, False, FONT_BODY), ("5,0 m / crown_tengah_bentang ≤ 1,00", C_SOFT, False, FONT_BODY), ("Crown +5,97 m ≥ 5,0 m (Aman)", C_OK, True, FONT_BODY)],
    ]
    add_styled_table(
        s8,
        0.80,
        2.05,
        18.40,
        8.22,
        c12_headers,
        c12_rows,
        [0.65, 2.55, 1.85, 7.15, 6.20],
        header_size=13,
        body_size=11.5,
        highlight_row=1,
    )

    # =========================================================================
    # SLIDE 9: STRUKTUR KROMOSOM 543 GEN (9 ARRAY)
    # =========================================================================
    s9 = new_slide_chrome(
        prs,
        bg_path,
        brand_path,
        "Struktur Kromosom: 543 Gen dalam 9 Array",
        "Representasi campuran integer-diskret (topologi & ukuran pipa) dan riil-kontinu (geometri simpul & lengkung jalan)",
        "KROMOSOM",
        9,
    )
    add_glass_card(s9, 0.80, 2.02, 18.40, 2.75, fill_alpha=83, border_alpha=14)
    add_latex_pic(s9, tex["chrom_vec"], 1.10, 2.10, 17.80, 0.72)
    add_picture_fit(s9, diags["chromosome_bar"], 1.00, 2.86, 18.00, 1.84)

    add_glass_card(s9, 0.80, 4.95, 9.05, 5.32, fill_alpha=83, border_alpha=12)
    add_text_box(
        s9,
        1.05,
        5.12,
        8.55,
        2.35,
        [
            [("4 ARRAY DISKRET: 414 GEN TOPOLOGI & PENAMPANG PIPA", 15, C_BLUE, True, FONT_DISPLAY)],
            [("- chords (3 x 32 = 96 gen): ", 13.5, C_WHITE, True, FONT_MONO), ("Nilai 1..10 (selalu aktif). Dek, sabuk atas, sabuk bawah.", 13.5, C_SOFT, False, FONT_BODY)],
            [("- verticals (2 x 33 = 66 gen): ", 13.5, C_WHITE, True, FONT_MONO), ("Nilai 1..10 (selalu aktif). Menjaga kestabilan tiap simpul.", 13.5, C_SOFT, False, FONT_BODY)],
            [("- local_braces (2 x 32 x 2 = 128 gen): ", 13.5, C_WHITE, True, FONT_MONO), ("Nilai 0 (dihapus) atau 1..10. Diagonal silang 1-panel.", 13.5, C_SOFT, False, FONT_BODY)],
            [("- long_braces (2 x 31 x 2 = 124 gen): ", 13.5, C_WHITE, True, FONT_MONO), ("Nilai 0 (dihapus) atau 1..10. Diagonal panjang 2-panel.", 13.5, C_SOFT, False, FONT_BODY)],
        ],
        line_spacing=1.22,
        space_after_pt=4,
    )
    add_styled_table(
        s9,
        1.05,
        7.65,
        8.55,
        2.42,
        ["Kode Gen", "0", "1", "3", "5", "7", "9", "10"],
        [
            [("D_out (mm)", C_BRAND_BLUE, True, FONT_BODY), ("Mati", C_BAD, True, FONT_BODY), ("324", C_SOFT, False, FONT_MONO), ("508", C_SOFT, False, FONT_MONO), ("762", C_SOFT, False, FONT_MONO), ("1.016", C_SOFT, False, FONT_MONO), ("1.524", C_WHITE, True, FONT_MONO), ("1.830", C_WHITE, True, FONT_MONO)],
            [("Tebal t (mm)", C_BRAND_BLUE, True, FONT_BODY), ("-", C_MUTED, False, FONT_MONO), ("12,5", C_SOFT, False, FONT_MONO), ("18,0", C_SOFT, False, FONT_MONO), ("25,0", C_SOFT, False, FONT_MONO), ("32,0", C_SOFT, False, FONT_MONO), ("45,0", C_WHITE, True, FONT_MONO), ("55,0", C_WHITE, True, FONT_MONO)],
        ],
        [1.65, 0.90, 0.95, 0.95, 0.95, 1.05, 1.05, 1.05],
        header_size=12,
        body_size=11.5,
    )

    add_glass_card(s9, 10.15, 4.95, 9.05, 5.32, fill_alpha=83, border_alpha=12)
    add_text_box(
        s9,
        10.40,
        5.12,
        8.55,
        5.00,
        [
            [("5 ARRAY KONTINU: 129 GEN GEOMETRI SIMPUL & JALAN", 15, C_OK, True, FONT_DISPLAY)],
            [("- upper_heights (31 gen): ", 14, C_WHITE, True, FONT_MONO), ("Tinggi simpul sabuk atas relatif terhadap dek, rentang [14,0; 58,0] m (ujung tetap 18,0 m).", 14, C_SOFT, False, FONT_BODY)],
            [("- lower_depths (31 gen): ", 14, C_WHITE, True, FONT_MONO), ("Kedalaman simpul sabuk bawah di bawah dek, rentang [6,0; 32,0] m (ujung tetap 10,0 m).", 14, C_SOFT, False, FONT_BODY)],
            [("- upper_shift (31 gen): ", 14, C_WHITE, True, FONT_MONO), ("Pergeseran horizontal Δx simpul atas ±18% panel (±1,8 m) untuk sudut diagonal optimal.", 14, C_SOFT, False, FONT_BODY)],
            [("- lower_shift (31 gen): ", 14, C_WHITE, True, FONT_MONO), ("Pergeseran horizontal Δx simpul bawah ±18% panel (±1,8 m).", 14, C_SOFT, False, FONT_BODY)],
            [("- deck_warp (5 gen): ", 14, C_WHITE, True, FONT_MONO), ("5 koefisien mode sinus (m = 0..4) untuk mengatur tinggi crown jalan & asimetri lintasan.", 14, C_SOFT, False, FONT_BODY)],
            [("Mengapa Campuran? ", 14, C_WARN, True, FONT_BODY), ("Gen diskret memangkas batang redundan (414 → 279), sementara gen kontinu membentuk lengkung arch dan kedalaman alur kapal secara mulus.", 14, C_SOFT, False, FONT_BODY)],
        ],
        line_spacing=1.26,
        space_after_pt=6,
    )

    # =========================================================================
    # SLIDE 10: PETA 543 GEN (CHROMOSOME HEATMAP)
    # =========================================================================
    s10 = new_slide_chrome(
        prs,
        bg_path,
        brand_path,
        "Visualisasi Kromosom Pemenang (Gen 250 Selat Laut)",
        "Pembacaan langsung isi ke-543 gen pada individu pemenang: pipa utama membesar di jalur beban, diagonal banyak dipangkas",
        "KROMOSOM",
        10,
    )
    items_s10 = [
        ("1. Chords (96 Gen)", "Selalu aktif (1..10). Sabuk atas & dek lebih tebal di area tumpuan dan pelengkung.", C_BLUE),
        ("2. Verticals (66 Gen)", "Penghubung dek ke sabuk atas dan bawah; menebal di zona transfer gaya geser.", C_CYAN),
        ("3. Local Braces (128 Gen)", "Sebagian besar bernilai 0 (gelap), dipangkas GA menyisakan pola diagonal efisien.", C_BRAND_BLUE),
        ("4. Long Braces (124 Gen)", "Sangat jarang aktif (hampir semua 0); hanya muncul di bentang kritis.", C_WARN),
        ("5. Kontinu (129 Gen)", "upper_heights membentuk profil pelengkung; lower_depths menipis di alur kapal.", C_OK),
    ]
    for i, (it, ib, ic) in enumerate(items_s10):
        iy = 2.08 + i * 1.65
        add_glass_card(s10, 0.80, iy, 6.95, 1.48, fill_alpha=83, border_alpha=12)
        add_text_box(
            s10,
            1.02,
            iy + 0.14,
            6.50,
            1.22,
            [[(it, 15, ic, True, FONT_BODY)], [(ib, 13, C_SOFT, False, FONT_BODY)]],
            line_spacing=1.22,
            space_after_pt=4,
        )

    add_glass_card(s10, 8.00, 2.08, 11.20, 8.15, fill_alpha=80, border_alpha=14)
    add_picture_fit(s10, figs["chrom_heatmap"], 8.18, 2.22, 10.84, 7.87, with_light_frame=True, pad=0.10)

    # =========================================================================
    # SLIDE 11: PROSES GENERASI GA & RANKING DEB
    # =========================================================================
    s11 = new_slide_chrome(
        prs,
        bg_path,
        brand_path,
        "Proses Generasi Structured GA & Pemeringkatan Deb",
        "Siklus evolusi elitis (μ + λ) dengan cache evaluasi dan seleksi prioritas-kelayakan 3 tingkat",
        "ALGORITMA GA",
        11,
    )
    add_glass_card(s11, 0.80, 2.05, 18.40, 2.95, fill_alpha=83, border_alpha=14)
    add_picture_fit(s11, diags["ga_loop"], 0.95, 2.15, 18.10, 2.75)

    add_glass_card(s11, 0.80, 5.20, 9.10, 5.05, fill_alpha=83, border_alpha=12)
    add_text_box(
        s11,
        1.05,
        5.38,
        8.60,
        1.25,
        [
            [("PEMERINGKATAN 3-TINGKAT DEB (TANPA BOBOT PENALTI)", 15, C_BRAND_BLUE, True, FONT_DISPLAY)],
            [("Desain layak selalu menang atas desain tidak layak, sehingga GA tidak perlu tuning koefisien penalti:", 13.5, C_SOFT, False, FONT_BODY)],
        ],
        line_spacing=1.25,
    )
    add_latex_pic(s11, tex["deb_t0"], 1.05, 6.65, 8.60, 0.80, center=False)
    add_latex_pic(s11, tex["deb_t1"], 1.05, 7.55, 8.60, 0.80, center=False)
    add_latex_pic(s11, tex["deb_t2"], 1.05, 8.45, 8.60, 0.80, center=False)
    add_text_box(
        s11,
        1.05,
        9.40,
        8.60,
        0.70,
        [[("Efek alami: Fase 1 fokus turunkan V → 0 (Gen 0-56), Fase 2 baru menekan massa (Gen 57-250).", 13, C_OK, True, FONT_BODY)]],
    )

    add_glass_card(s11, 10.15, 5.20, 9.05, 5.05, fill_alpha=83, border_alpha=12)
    add_text_box(
        s11,
        10.40,
        5.38,
        8.55,
        4.65,
        [
            [("MEKANISME EKSEKUSI TIAP GENERASI (t = 1..250)", 15, C_CYAN, True, FONT_DISPLAY)],
            [("1. Byte-Key Cache: ", 14, C_WHITE, True, FONT_BODY), ("Setiap kromosom diubah menjadi kunci byte dari 9 array; duplikat tidak memanggil solver FEA ulang.", 14, C_SOFT, False, FONT_BODY)],
            [("2. Seleksi Turnamen (k = 3): ", 14, C_WHITE, True, FONT_BODY), ("Ambil 3 individu acak dari populasi 64, pemenang rank() dipilih jadi induk p₁ atau p₂.", 14, C_SOFT, False, FONT_BODY)],
            [("3. Reproduksi 64 Anak: ", 14, C_WHITE, True, FONT_BODY), ("Peluang crossover p_c = 0,65 diikuti mutasi adaptif dan fungsi repair().", 14, C_SOFT, False, FONT_BODY)],
            [("4. Elitisme (μ + λ = 64 + 64 → 64): ", 14, C_WHITE, True, FONT_BODY), ("Gabungkan 64 induk + 64 anak = 128, urutkan dengan rank(), pertahankan 64 terbaik.", 14, C_SOFT, False, FONT_BODY)],
            [("- Anggaran standar studi kasus: ", 13.5, C_WARN, True, FONT_BODY), ("64 x (1 + 250) = 16.064 permintaan evaluasi.", 13.5, C_WARN, True, FONT_BODY)],
        ],
        line_spacing=1.28,
        space_after_pt=6,
    )

    # =========================================================================
    # SLIDE 12: ENCODING JALAN & INISIALISASI NETRAL GEN 0
    # =========================================================================
    s12 = new_slide_chrome(
        prs,
        bg_path,
        brand_path,
        "Encoding Profil Jalan (deck_warp) & Gen 0 Netral",
        "Cara 5 gen harmonik sinus membentuk lengkung jalan serta alasan inisialisasi kotak acak tanpa prior arch",
        "ENCODING",
        12,
    )
    add_glass_card(s12, 0.80, 2.05, 9.05, 3.82, fill_alpha=83, border_alpha=14)
    add_text_box(
        s12,
        1.05,
        2.20,
        8.55,
        1.55,
        [
            [("FORMULASI PROFIL JALAN (5 MODE SINUS)", 15, C_CYAN, True, FONT_DISPLAY)],
            [("Elevasi dek jalan dibangun dari garis lurus penghubung dua tumpuan ditambah superposisi 5 harmonik sinus (m = 0..4):", 13.5, C_SOFT, False, FONT_BODY)],
        ],
        line_spacing=1.25,
    )
    add_latex_pic(s12, tex["road_eq"], 1.00, 3.35, 8.65, 1.05)
    add_text_box(
        s12,
        1.05,
        4.52,
        8.55,
        1.20,
        [[
            ("- Mode 0 (", 13.5, C_WHITE, True, FONT_BODY),
            ("w₀ ∈ [0; 6,4] m", 13.5, C_OK, True, FONT_MONO),
            (") mengangkat puncak crown melewati alur kapal; Mode 1-4 mengatur kemiringan asimetris (skenario Cliff 32 ke 40 m).", 13.5, C_SOFT, False, FONT_BODY),
        ]],
        line_spacing=1.24,
    )

    add_glass_card(s12, 10.15, 2.05, 9.05, 3.82, fill_alpha=83, border_alpha=12)
    add_text_box(
        s12,
        10.40,
        2.20,
        8.55,
        3.50,
        [
            [("MENGAPA GEN 0 TIDAK BERATURAN? (TANPA PRIOR)", 15, C_WARN, True, FONT_DISPLAY)],
            [("- Inisialisasi Netral: ", 13.5, C_WHITE, True, FONT_BODY), ("neutral_box_design() membangkitkan 64 individu kotak bergelombang acak dengan tinggi/dalam acak di rentang aman lokal.", 13.5, C_SOFT, False, FONT_BODY)],
            [("- Tidak Menyuntikkan Jawaban: ", 13.5, C_WHITE, True, FONT_BODY), ("Tidak ada lengkung arch maupun lubang kapal di awal. Gen 0 terbaik Selat Laut: 4.907,1 t, crown +2,91 m, V = 14,35 (tidak layak).", 13.5, C_SOFT, False, FONT_BODY)],
            [("- Tujuan Populasi Beragam: ", 13.5, C_WHITE, True, FONT_BODY), ("Menyediakan material genetik beragam bagi operator crossover sejak generasi pertama.", 13.5, C_OK, True, FONT_BODY)],
        ],
        line_spacing=1.25,
        space_after_pt=5,
    )

    add_glass_card(s12, 0.80, 6.05, 18.40, 4.25, fill_alpha=80, border_alpha=14)
    add_picture_fit(s12, figs["road_encoding"], 1.00, 6.18, 18.00, 3.98, with_light_frame=True, pad=0.10)

    # =========================================================================
    # SLIDE 13: OPERATOR KHUSUS RANGKA, MUTASI ADAPTIF & REPAIR
    # =========================================================================
    s13 = new_slide_chrome(
        prs,
        bg_path,
        brand_path,
        "Operator Khusus Struktur, Mutasi Adaptif & Repair()",
        "Operator domain-aware membuat pencarian GA efektif di ruang 543 dimensi berkendala ketat",
        "OPERATOR",
        13,
    )
    add_glass_card(s13, 0.80, 2.05, 8.95, 4.25, fill_alpha=83, border_alpha=14)
    add_text_box(
        s13,
        1.05,
        2.20,
        8.45,
        2.45,
        [
            [("ZONE CROSSOVER (p_c = 0,65)", 15, C_BLUE, True, FONT_DISPLAY)],
            [("- Array Diskret (4 Blok Batang): ", 13.5, C_WHITE, True, FONT_BODY), ("Memilih irisan [left : right] sepanjang 2-10 panel berurutan lalu menukar seluruh batang chords, verticals, dan braces pada zona tersebut dari Induk B ke Induk A.", 13.5, C_SOFT, False, FONT_BODY)],
            [("- Array Kontinu (5 Blok Bentuk): ", 13.5, C_WHITE, True, FONT_BODY), ("Menginterpolasi linier profil tinggi, pergeseran, dan deck_warp agar bentuk tetap mulus:", 13.5, C_SOFT, False, FONT_BODY)],
        ],
        line_spacing=1.25,
        space_after_pt=5,
    )
    add_latex_pic(s13, tex["blend"], 1.05, 4.48, 8.45, 0.85)
    add_text_box(
        s13,
        1.05,
        5.42,
        8.45,
        0.75,
        [[("Diskret: blok [left:right] menjaga keterhubungan rangka; Kontinu: blending menjaga kelengkungan dek.", 13, C_CYAN, False, FONT_BODY)]],
        line_spacing=1.22,
    )

    add_glass_card(s13, 0.80, 6.50, 8.95, 3.76, fill_alpha=83, border_alpha=12)
    add_text_box(
        s13,
        1.05,
        6.68,
        8.45,
        1.90,
        [
            [("MUTASI GELOMBANG GAUSSIAN & FUNGSI REPAIR()", 15, C_OK, True, FONT_DISPLAY)],
            [("- Perubahan tinggi simpul memakai gelombang lokal halus di sekitar panel acak c (lebar w ∈ [1,8; 10]):", 13.5, C_SOFT, False, FONT_BODY)],
        ],
        line_spacing=1.25,
    )
    add_latex_pic(s13, tex["gauss"], 1.05, 7.65, 8.45, 0.90)
    add_text_box(
        s13,
        1.05,
        8.68,
        8.45,
        1.45,
        [[
            ("- repair(): ", 13.5, C_WARN, True, FONT_MONO),
            ("Menjepit chords/verticals ke [1..10], upper_heights ke [14, 58] m, lower_depths ke [6, 32] m, shift ke ±1,8 m, serta mengunci kedalaman ujung (18 m & 10 m).", 13.5, C_SOFT, False, FONT_BODY),
        ]],
        line_spacing=1.24,
    )

    add_glass_card(s13, 10.00, 2.05, 9.20, 8.21, fill_alpha=83, border_alpha=12)
    add_text_box(
        s13,
        10.25,
        2.22,
        8.70,
        0.50,
        [[("MUTASI ADAPTIF: PRA-LAYAK (V > 0) VS PASCA-LAYAK (V = 0)", 15, C_BRAND_BLUE, True, FONT_DISPLAY)]],
        space_after_pt=0,
    )
    add_styled_table(
        s13,
        10.25,
        2.78,
        8.70,
        4.60,
        ["Komponen Gen", "Pra-Layak (V > 0)", "Pasca-Layak (V = 0)"],
        [
            [("Arah Ukuran Pipa", C_WHITE, True, FONT_BODY), ("Condong NAIK [-1, +1, +1]", C_WARN, True, FONT_MONO), ("Condong TURUN [-1,-1,-1,+1]", C_OK, True, FONT_MONO)],
            [("Penipisan Global", C_WHITE, True, FONT_BODY), ("Tidak aktif", C_MUTED, False, FONT_BODY), ("15% kurangi 1 level 1 grup", C_OK, False, FONT_BODY)],
            [("Amplitudo Bentuk σ", C_WHITE, True, FONT_BODY), ("Besar (σ = 5,0 m, 2 bump 70%)", C_WARN, False, FONT_BODY), ("Halus (σ = 2,5 m, 1 bump)", C_OK, False, FONT_BODY)],
            [("Mutasi deck_warp", C_WHITE, True, FONT_BODY), ("Peluang 65% (σ₀ = 1,2 m)", C_WARN, False, FONT_BODY), ("Peluang 35% (σ₀ = 0,35 m)", C_OK, False, FONT_BODY)],
            [("local_braces", C_WHITE, True, FONT_BODY), ("60% balik / hapus 0 / tambah", C_SOFT, False, FONT_BODY), ("60% balik / hapus 0 / tambah", C_SOFT, False, FONT_BODY)],
            [("long_braces", C_WHITE, True, FONT_BODY), ("35% toggle 0 ↔ aktif (5..10)", C_SOFT, False, FONT_BODY), ("35% toggle 0 ↔ aktif (5..10)", C_SOFT, False, FONT_BODY)],
        ],
        [2.60, 3.05, 3.05],
        header_size=12.5,
        body_size=11.5,
    )
    add_text_box(
        s13,
        10.25,
        7.60,
        8.70,
        2.45,
        [
            [("KENAPA OPERATOR INI UNGGUL DI 543D?", 14.5, C_CYAN, True, FONT_DISPLAY)],
            [("- Mengubah 1 grup batang per panel menjaga kontinuitas jalur gaya dibanding mutasi bit acak.", 13.5, C_SOFT, False, FONT_BODY)],
            [("- Mutasi adaptif secara otomatis beralih dari mode 'perkuat struktur agar lolos V=0' menjadi 'pangkas material untuk minimalkan massa'.", 13.5, C_SOFT, False, FONT_BODY)],
        ],
        line_spacing=1.26,
        space_after_pt=6,
    )

    # =========================================================================
    # SLIDE 14: SIMULASI PERHITUNGAN MANUAL (1/2)
    # =========================================================================
    s14 = new_slide_chrome(
        prs,
        bg_path,
        brand_path,
        "Simulasi Perhitungan Manual (1/2): Decode, FEA & Seleksi",
        "Ilustrasi skala mini (4 panel & 1 mode jalan) untuk memperagakan evaluasi 1 generasi secara manual di kelas",
        "TEORI MANUAL",
        14,
    )
    add_glass_card(s14, 0.80, 2.05, 18.40, 1.58, fill_alpha=83, border_alpha=14)
    add_text_box(
        s14,
        1.05,
        2.16,
        17.90,
        1.38,
        [
            [("1. CONTOH KROMOSOM MINI (POTONGAN 4 PANEL & 1 MODE JALAN)", 14.5, C_BRAND_BLUE, True, FONT_DISPLAY)],
            [("- Induk A:  ", 13.5, C_BLUE, True, FONT_BODY), ("chords = [6, 7, 7, 5]   local_braces = [5, 0, 6, 4]   upper_heights = [28, 34, 34, 28] m   deck_warp[0] = 4,0 m", 13, C_WHITE, False, FONT_MONO)],
            [("- Induk B:  ", 13.5, C_CYAN, True, FONT_BODY), ("chords = [4, 5, 6, 8]   local_braces = [0, 5, 5, 0]   upper_heights = [32, 44, 44, 32] m   deck_warp[0] = 6,0 m", 13, C_WHITE, False, FONT_MONO)],
        ],
        line_spacing=1.28,
        space_after_pt=3,
    )

    add_glass_card(s14, 0.80, 3.82, 9.05, 6.45, fill_alpha=83, border_alpha=12)
    add_text_box(
        s14,
        1.05,
        3.98,
        8.55,
        1.25,
        [
            [("2. DECODE GEOMETRI & HITUNG MASSA (INDUK B)", 15, C_CYAN, True, FONT_DISPLAY)],
            [("Di tengah bentang x = 160 m (y_entry = y_exit = 30 m, w₀ = 6,0 m) dan massa 1 batang pipa:", 13.5, C_SOFT, False, FONT_BODY)],
        ],
        line_spacing=1.22,
    )
    add_latex_pic(s14, tex["man_decode"], 1.00, 5.15, 8.65, 0.88)
    add_text_box(
        s14,
        1.05,
        6.18,
        8.55,
        1.25,
        [
            [("3. SOLVER FEA 2D CHOLESKY & 12 RASIO KENDALA", 15, C_WARN, True, FONT_DISPLAY)],
            [("Selesaikan K u = f untuk mendapat lendutan u, gaya aksial N_e, dan tekuk P_cr. Contoh V:", 13.5, C_SOFT, False, FONT_BODY)],
        ],
        line_spacing=1.22,
    )
    add_latex_pic(s14, tex["man_ratios"], 1.00, 7.45, 8.65, 0.90)
    add_text_box(
        s14,
        1.05,
        8.55,
        8.55,
        1.55,
        [[
            ("Total Pelanggaran V = Σ max(0, r_i - 1): ", 13.5, C_WHITE, True, FONT_BODY),
            ("Jika seluruh 12 rasio r_i ≤ 1,00 maka V = 0 (Layak). Pada contoh di atas, ruang kapal hanya 20 m (< 22 m) sehingga menyumbang pelanggaran sebesar V = 0,10.", 13.5, C_SOFT, False, FONT_BODY),
        ]],
        line_spacing=1.26,
    )

    add_glass_card(s14, 10.15, 3.82, 9.05, 6.45, fill_alpha=83, border_alpha=12)
    add_text_box(
        s14,
        10.40,
        3.98,
        8.55,
        0.95,
        [
            [("4. CONTOH SELEKSI TURNAMEN DEB (k = 3)", 15, C_OK, True, FONT_DISPLAY)],
            [("Ambil 3 individu acak dari populasi 64, lalu bandingkan tuple rank() secara leksikografis:", 13.5, C_SOFT, False, FONT_BODY)],
        ],
        line_spacing=1.22,
    )
    add_styled_table(
        s14,
        10.40,
        5.05,
        8.55,
        2.75,
        ["Kandidat", "Status", "V", "Massa", "Tuple rank()"],
        [
            [("Ind 1", C_WHITE, True, FONT_BODY), ("Layak", C_OK, False, FONT_BODY), ("0", C_OK, False, FONT_MONO), ("2.800 t", C_SOFT, False, FONT_MONO), ("(0, 0, 2800)", C_SOFT, False, FONT_MONO)],
            [("Ind 2 (Menang)", C_OK, True, FONT_BODY), ("Layak", C_OK, True, FONT_BODY), ("0", C_OK, True, FONT_MONO), ("2.500 t", C_OK, True, FONT_MONO), ("(0, 0, 2500) ← MENANG", C_OK, True, FONT_MONO)],
            [("Ind 3", C_BAD, True, FONT_BODY), ("Tak Layak", C_BAD, False, FONT_BODY), ("0,40", C_BAD, False, FONT_MONO), ("1.900 t", C_WARN, False, FONT_MONO), ("(1, 0.40, 1900)", C_BAD, False, FONT_MONO)],
        ],
        [1.75, 1.35, 0.85, 1.40, 3.20],
        header_size=12.5,
        body_size=12,
        highlight_row=1,
    )
    add_text_box(
        s14,
        10.40,
        8.05,
        8.55,
        2.05,
        [
            [("POIN PENTING UNTUK DIJELASKAN SAAT PRESENTASI:", 14, C_WARN, True, FONT_DISPLAY)],
            [("- Mengapa Ind 3 (1.900 t) tetap kalah dari Ind 2 (2.500 t)? ", 13.5, C_WHITE, True, FONT_BODY), ("Karena Tier 0 (V = 0) selalu menang mutlak atas Tier 1 (V > 0).", 13.5, C_SOFT, False, FONT_BODY)],
            [("- Hasilnya: ", 13.5, C_WHITE, True, FONT_BODY), ("Induk tidak layak ringan dilarang menyingkirkan desain aman.", 13.5, C_OK, True, FONT_BODY)],
        ],
        line_spacing=1.26,
        space_after_pt=5,
    )

    # =========================================================================
    # SLIDE 15: SIMULASI PERHITUNGAN MANUAL (2/2)
    # =========================================================================
    s15 = new_slide_chrome(
        prs,
        bg_path,
        brand_path,
        "Simulasi Perhitungan Manual (2/2): Crossover, Mutasi & Elitisme",
        "Lanjutan siklus generasi dari dua induk terpilih hingga pembentukan populasi generasi t + 1",
        "TEORI MANUAL",
        15,
    )
    add_glass_card(s15, 0.80, 2.02, 18.40, 3.25, fill_alpha=83, border_alpha=14)
    add_text_box(
        s15,
        1.05,
        2.12,
        17.90,
        0.40,
        [[("5. ZONE CROSSOVER PADA GEN DISKRET (p_c = 0,65, ZONA PANEL 1..2)", 15, C_BLUE, True, FONT_DISPLAY)]],
        space_after_pt=0,
    )
    add_picture_fit(s15, diags["zone_crossover"], 1.00, 2.52, 18.00, 2.65)

    add_glass_card(s15, 0.80, 5.45, 5.95, 4.82, fill_alpha=83, border_alpha=12)
    add_text_box(
        s15,
        1.02,
        5.62,
        5.50,
        1.40,
        [
            [("6. BLENDING GEN KONTINU", 15, C_CYAN, True, FONT_DISPLAY)],
            [("Misal terambil bobot acak α = 0,4 (sehingga 1 - α = 0,6):", 13.5, C_SOFT, False, FONT_BODY)],
        ],
        line_spacing=1.24,
    )
    add_latex_pic(s15, tex["man_blend"], 0.96, 6.95, 5.62, 1.25)
    add_text_box(
        s15,
        1.02,
        8.45,
        5.50,
        1.65,
        [[("Nilai anak selalu berada di antara A dan B, sehingga profil tinggi rangka serta crown jalan tetap halus dan kontinu.", 13.5, C_SOFT, False, FONT_BODY)]],
        line_spacing=1.26,
    )

    add_glass_card(s15, 7.02, 5.45, 5.95, 4.82, fill_alpha=83, border_alpha=12)
    add_text_box(
        s15,
        7.24,
        5.62,
        5.50,
        4.48,
        [
            [("7. MUTASI ADAPTIF & REPAIR()", 15, C_BRAND_BLUE, True, FONT_DISPLAY)],
            [("- Karena kedua induk sudah layak (V = 0), mutasi memilih langkah dari [-1, -1, -1, +1]:", 13.5, C_SOFT, False, FONT_BODY)],
            [("   chords[1] = 5 + (-1) = 4 (pipa mengecil)", 13, C_OK, True, FONT_MONO)],
            [("- Tinggi simpul digeser Gaussian halus σ = 2,5 m:", 13.5, C_SOFT, False, FONT_BODY)],
            [("   h[1] = 40,0 - 1,4 = 38,6 m", 13, C_WHITE, True, FONT_MONO)],
            [("- Fungsi repair():", 13.5, C_WARN, True, FONT_BODY)],
            [("   Memastikan chords tetap ∈ [1..10] dan tinggi simpul tetap di [14; 58] m.", 13.5, C_SOFT, False, FONT_BODY)],
        ],
        line_spacing=1.25,
        space_after_pt=5,
    )

    add_glass_card(s15, 13.25, 5.45, 5.95, 4.82, fill_alpha=83, border_alpha=12)
    add_text_box(
        s15,
        13.47,
        5.62,
        5.50,
        1.20,
        [
            [("8. ELITISME (μ + λ) → POPULASI t+1", 15, C_OK, True, FONT_DISPLAY)],
            [("Bentuk 64 anak baru lalu evaluasi FEA + cache, kemudian gabungkan induk dan anak:", 13.5, C_SOFT, False, FONT_BODY)],
        ],
        line_spacing=1.24,
    )
    add_latex_pic(s15, tex["man_elitism"], 13.40, 6.85, 5.65, 1.00)
    add_text_box(
        s15,
        13.47,
        8.05,
        5.50,
        2.05,
        [
            [("- Solusi terbaik tidak pernah hilang antar-generasi (kurva konvergensi monoton).", 13.5, C_SOFT, False, FONT_BODY)],
            [("- Siklus langkah 1-8 diulang otomatis hingga 250 generasi.", 13.5, C_WHITE, True, FONT_BODY)],
        ],
        line_spacing=1.26,
        space_after_pt=5,
    )

    # =========================================================================
    # SLIDE 16: HASIL STUDI KASUS UTAMA: SELAT LAUT (+96 m)
    # =========================================================================
    s16 = new_slide_chrome(
        prs,
        bg_path,
        brand_path,
        "Hasil Studi Kasus Utama: Selat Laut Crossing (+96 m)",
        "Koridor konseptual 320 m (30 → 30 m, atap kapal +25,0 m): penemuan lengkung alami dan reduksi massa -65,8%",
        "HASIL UTAMA",
        16,
    )
    kpis_s16 = [
        ("Gen 0 Awal", "4.907,1 t (V = 14,35)", "Kotak netral menabrak kanal (+25 m)", C_BAD),
        ("Layak Pertama", "Gen 57 (6.813,0 t)", "12/12 kendala terpenuhi pertama kali", C_WARN),
        ("Pemenang Gen 250", "2.329,3 t (-65,8%)", "279 batang aktif (pangkas 135 dari 414)", C_OK),
        ("Uji Keandalan 5 Seed", "5 / 5 (100%) Layak", "Rata-rata 2.581,5 ± 339,7 t (FF avg Gen 87,2)", C_CYAN),
    ]
    for i, (kt, kv, kd, kc) in enumerate(kpis_s16):
        ky = 2.08 + i * 1.48
        add_glass_card(s16, 0.80, ky, 6.85, 1.32, fill_alpha=83, border_alpha=12)
        add_text_box(
            s16,
            1.02,
            ky + 0.12,
            6.40,
            1.10,
            [[(kt, 12.5, C_MUTED, True, FONT_BODY)], [(kv, 20, kc, True, FONT_DISPLAY)], [(kd, 12.5, C_SOFT, False, FONT_BODY)]],
            line_spacing=1.16,
            space_after_pt=1,
        )

    add_glass_card(s16, 0.80, 8.05, 6.85, 2.22, fill_alpha=83, border_alpha=14)
    add_text_box(
        s16,
        1.02,
        8.18,
        6.40,
        1.98,
        [
            [("RINGKASAN TEKNIS DESAIN FINAL (SEED 2027)", 13.5, C_BRAND_BLUE, True, FONT_DISPLAY)],
            [("- Crown Jalan: +5,97 m, Grade Maks: 6,10% (≤ 6,5%)", 13, C_SOFT, False, FONT_BODY)],
            [("- Clearance Kapal: 23,47 m (margin +1,47 m di atas 22 m)", 13, C_OK, True, FONT_BODY)],
            [("- Lendutan Maks: 382,0 mm (≤ 400 mm), Max Ratio: 0,990", 13, C_SOFT, False, FONT_BODY)],
            [("- Biaya & Karbon Ilustratif: $8,15M (Rp 130,4 M), 4.309 tCO₂e", 13, C_CYAN, False, FONT_BODY)],
        ],
        line_spacing=1.22,
        space_after_pt=3,
    )

    add_glass_card(s16, 7.90, 2.08, 11.30, 8.18, fill_alpha=80, border_alpha=14)
    add_text_box(
        s16,
        8.10,
        2.22,
        10.90,
        0.42,
        [[("Perbandingan Geometri & Distribusi Pipa: Gen 0 (Atas Kiri) vs Gen 250 (Atas Kanan)", 14, C_WHITE, True, FONT_BODY)]],
        align=PP_ALIGN.CENTER,
        space_after_pt=0,
    )
    add_picture_fit(s16, figs["before_after"], 8.10, 2.68, 10.90, 7.40, with_light_frame=True, pad=0.10)

    # =========================================================================
    # SLIDE 17: BENCHMARK 5 ALGORITMA (5 SEED, ANGGARAN SETARA)
    # =========================================================================
    s17 = new_slide_chrome(
        prs,
        bg_path,
        brand_path,
        "Perbandingan 5 Algoritma (5 Seed, Anggaran Setara)",
        "Uji kontrol adil pada Selat Laut: tepat 7.680 evaluasi FEA per seed (populasi 48, 5 random seed independen)",
        "BENCHMARK",
        17,
    )
    b_headers = ["Algoritma", "Layak", "Median V", "Massa Mean (t)", "Waktu"]
    b_rows = [
        [("Structured GA (Terbaik)", C_OK, True, FONT_BODY), ("5/5 (100%)", C_OK, True, FONT_MONO), ("0,000", C_OK, True, FONT_MONO), ("3.991,4 ± 708,2", C_OK, True, FONT_MONO), ("40,3 s", C_SOFT, False, FONT_MONO)],
        [("(1+λ)-ES", C_CYAN, True, FONT_BODY), ("4/5 (80%)", C_WARN, True, FONT_MONO), ("0,000*", C_WARN, False, FONT_MONO), ("3.314,8 ± 772,1", C_SOFT, False, FONT_MONO), ("38,0 s", C_SOFT, False, FONT_MONO)],
        [("PSO", C_WHITE, False, FONT_BODY), ("0/5 (0%)", C_BAD, True, FONT_MONO), ("3,82", C_BAD, False, FONT_MONO), ("Tak Layak", C_MUTED, False, FONT_BODY), ("29,9 s", C_SOFT, False, FONT_MONO)],
        [("DE/current-to-best/1", C_WHITE, False, FONT_BODY), ("0/5 (0%)", C_BAD, True, FONT_MONO), ("9,84", C_BAD, False, FONT_MONO), ("Tak Layak", C_MUTED, False, FONT_BODY), ("32,3 s", C_SOFT, False, FONT_MONO)],
        [("Random Search", C_WHITE, False, FONT_BODY), ("0/5 (0%)", C_BAD, True, FONT_MONO), ("12,78", C_BAD, False, FONT_MONO), ("Tak Layak", C_MUTED, False, FONT_BODY), ("24,5 s", C_SOFT, False, FONT_MONO)],
    ]
    add_styled_table(
        s17,
        0.80,
        2.05,
        9.40,
        3.25,
        b_headers,
        b_rows,
        [2.75, 1.60, 1.35, 2.45, 1.25],
        header_size=12.5,
        body_size=11.5,
        highlight_row=0,
    )
    add_glass_card(s17, 0.80, 5.45, 9.40, 1.50, fill_alpha=83, border_alpha=12)
    add_text_box(
        s17,
        1.02,
        5.55,
        8.96,
        1.30,
        [[
            ("Mengapa PSO, DE, dan Random Gagal (0/5)? ", 13.5, C_WARN, True, FONT_BODY),
            ("Di ruang 543 dimensi, vektor kontinu standar tidak menjaga blok panel rangka; *(1+λ)-ES gagal tipis di Seed 2027 (lendutan 403,2 mm > 400 mm), sedangkan Structured GA konsisten 5/5 layak.", 13.5, C_SOFT, False, FONT_BODY),
        ]],
        line_spacing=1.24,
    )
    add_glass_card(s17, 0.80, 7.12, 9.40, 3.15, fill_alpha=80, border_alpha=12)
    add_picture_fit(s17, figs["multiseed_algo"], 0.96, 7.22, 9.08, 2.95, with_light_frame=True, pad=0.08)

    add_glass_card(s17, 10.45, 2.05, 8.75, 8.22, fill_alpha=80, border_alpha=14)
    add_text_box(
        s17,
        10.65,
        2.18,
        8.35,
        0.44,
        [[("Inspeksi Bentuk Jembatan 5 Algoritma (Seed 2027, 7.680 FEA)", 14, C_WHITE, True, FONT_BODY)]],
        align=PP_ALIGN.CENTER,
        space_after_pt=0,
    )
    add_picture_fit(s17, figs["algo_bridges"], 10.65, 2.64, 8.35, 6.00, with_light_frame=True, pad=0.08)
    add_text_box(
        s17,
        10.65,
        8.82,
        8.35,
        1.35,
        [[
            ("Terlihat di Seed 2027: hanya ", 13, C_SOFT, False, FONT_BODY),
            ("Structured GA (4.480,1 t, V=0)", 13, C_OK, True, FONT_BODY),
            (" yang lolos 12/12 kendala. (1+λ)-ES nyaris layak (6.239,8 t, V=8,67e-5), sedangkan PSO, DE, dan Random terjebak menabrak batas navigasi.", 13, C_SOFT, False, FONT_BODY),
        ]],
        align=PP_ALIGN.CENTER,
        line_spacing=1.25,
    )

    # =========================================================================
    # SLIDE 18: PERBANDINGAN 3 STUDI KASUS & EKONOMI
    # =========================================================================
    s18 = new_slide_chrome(
        prs,
        bg_path,
        brand_path,
        "Perbandingan 3 Studi Kasus (Batas Ketinggian Datar)",
        "Menguji adaptasi Structured GA pada kondisi batas vertikal, asimetri tumpuan, dan pasang badai (Pop 64, Gen 250)",
        "STUDI KASUS",
        18,
    )
    sc_headers = ["Skenario", "Ujung (m)", "Batas Atas", "FF Gen", "Massa Final", "Reduksi", "Biaya / CO₂"]
    sc_rows = [
        [("Selat Laut (Utama)", C_OK, True, FONT_BODY), ("30 → 30", C_SOFT, False, FONT_MONO), ("+96 m", C_CYAN, True, FONT_MONO), ("Gen 57", C_SOFT, False, FONT_MONO), ("2.329,3 t", C_OK, True, FONT_MONO), ("-65,8%", C_OK, True, FONT_MONO), ("$8,15M / 4.309t", C_SOFT, False, FONT_MONO)],
        [("Cliff-to-Port", C_BLUE, True, FONT_BODY), ("32 → 40", C_SOFT, False, FONT_MONO), ("+100 m", C_CYAN, True, FONT_MONO), ("Gen 57", C_SOFT, False, FONT_MONO), ("2.180,0 t", C_OK, True, FONT_MONO), ("-64,6%", C_OK, True, FONT_MONO), ("$7,63M / 4.033t", C_SOFT, False, FONT_MONO)],
        [("Tight-Airspace Surge", C_WARN, True, FONT_BODY), ("30 → 30", C_SOFT, False, FONT_MONO), ("+84 m", C_BAD, True, FONT_MONO), ("Gen 131", C_WARN, True, FONT_MONO), ("2.873,5 t", C_WARN, True, FONT_MONO), ("-51,3%", C_WARN, True, FONT_MONO), ("$10,06M / 5.316t", C_SOFT, False, FONT_MONO)],
    ]
    add_styled_table(
        s18,
        0.80,
        2.05,
        9.40,
        2.85,
        sc_headers,
        sc_rows,
        [2.20, 1.05, 1.15, 0.95, 1.30, 1.05, 1.70],
        header_size=12,
        body_size=11,
        highlight_row=0,
    )
    add_glass_card(s18, 0.80, 5.08, 9.40, 1.38, fill_alpha=83, border_alpha=12)
    add_text_box(
        s18,
        1.02,
        5.18,
        8.96,
        1.18,
        [[
            ("Dampak Himpitan Vertikal (+84 m & Surge +4,5 m): ", 13.5, C_WARN, True, FONT_BODY),
            ("Ruang tinggi struktur jauh lebih sempit sehingga GA baru menemukan desain layak di Gen 131 dan butuh pipa lebih tebal (+544 t atau +23,4% massa dibanding Selat Laut).", 13.5, C_SOFT, False, FONT_BODY),
        ]],
        line_spacing=1.24,
    )
    add_glass_card(s18, 0.80, 6.62, 9.40, 3.65, fill_alpha=80, border_alpha=12)
    add_picture_fit(s18, figs["sustain_cost"], 0.96, 6.72, 9.08, 3.45, with_light_frame=True, pad=0.08)

    add_glass_card(s18, 10.45, 2.05, 8.75, 8.22, fill_alpha=80, border_alpha=14)
    add_text_box(
        s18,
        10.65,
        2.18,
        8.35,
        0.44,
        [[("Bentuk Jembatan Optimal & Distribusi Batang pada 3 Studi Kasus", 14, C_WHITE, True, FONT_BODY)]],
        align=PP_ALIGN.CENTER,
        space_after_pt=0,
    )
    add_picture_fit(s18, figs["case_studies"], 10.65, 2.66, 8.35, 5.80, with_light_frame=True, pad=0.08)
    add_text_box(
        s18,
        10.65,
        8.68,
        8.35,
        1.45,
        [[
            ("Pada ", 13, C_SOFT, False, FONT_BODY),
            ("Cliff-to-Port", 13, C_BLUE, True, FONT_BODY),
            (", mode jalan 2-5 membentuk profil asimetris ke tebing +40 m. Ketiga desain lolos 12/12 kendala dengan margin ruang kapal ", 13, C_SOFT, False, FONT_BODY),
            ("+1,07 m s.d. +1,77 m", 13, C_OK, True, FONT_BODY),
            (".", 13, C_SOFT, False, FONT_BODY),
        ]],
        align=PP_ALIGN.CENTER,
        line_spacing=1.25,
    )

    # =========================================================================
    # SLIDE 19: GUI BRIDGEEVO STUDIO, KESIMPULAN & BATASAN AKADEMIK
    # =========================================================================
    s19 = new_slide_chrome(
        prs,
        bg_path,
        brand_path,
        "GUI BridgeEvo Studio, Kesimpulan & Batasan",
        "Ringkasan temuan utama, demonstrasi antarmuka interaktif, dan ruang lingkup prototipe akademik",
        "PENUTUP",
        19,
    )
    closing_cards = [
        ("KESIMPULAN UTAMA", [
            [("- Representasi Campuran 543 Gen: ", 13.5, C_WHITE, True, FONT_BODY), ("Mampu menemukan bentuk arch dan crown dari Gen 0 kotak acak tanpa prior geometri.", 13.5, C_SOFT, False, FONT_BODY)],
            [("- Konsistensi 100%: ", 13.5, C_OK, True, FONT_BODY), ("Seluruh 3 skenario dan 5 seed Selat Laut mencapai 12/12 kendala dengan reduksi massa 51,3%-65,8%.", 13.5, C_SOFT, False, FONT_BODY)],
            [("- Keunggulan Metode: ", 13.5, C_CYAN, True, FONT_BODY), ("Structured GA unggul atas (1+λ)-ES (80%), PSO (0%), DE (0%), dan Random Search (0%) pada budget 7.680 FEA.", 13.5, C_SOFT, False, FONT_BODY)],
        ], C_OK),
        ("GUI BRIDGEEVO STUDIO", [
            [("- Replay 2D & 3D Interaktif: ", 13.5, C_WHITE, True, FONT_BODY), ("Mode Structure, Utilization, dan Diameter dari Gen 0 hingga Gen 250.", 13.5, C_SOFT, False, FONT_BODY)],
            [("- Tab Compare Lengkap: ", 13.5, C_BLUE, True, FONT_BODY), ("Membandingkan 3 jembatan studi kasus dan ke-5 algoritma secara visual maupun metrik 5-seed.", 13.5, C_SOFT, False, FONT_BODY)],
            [("- Eksekusi Live (SSE): ", 13.5, C_BRAND_BLUE, True, FONT_BODY), ("Ubah parameter lokasi atau algoritma dan pantau evolusi real-time di http://127.0.0.1:8080.", 13.5, C_SOFT, False, FONT_BODY)],
        ], C_BLUE),
        ("BATASAN & DISCLAIMER AKADEMIK", [
            [("- Model Struktural 2D: ", 13.5, C_WARN, True, FONT_BODY), ("Analisis memakai FEA 2D sendi-elastis linier, beban statis, dan tekuk Euler sederhana.", 13.5, C_SOFT, False, FONT_BODY)],
            [("- Belum Dimodelkan: ", 13.5, C_WHITE, True, FONT_BODY), ("Beban dinamik angin/gempa 3D, detail sambungan las/baut, fatik, dan biaya konstruksi penuh.", 13.5, C_SOFT, False, FONT_BODY)],
            [("- Disclaimer Selat Laut: ", 13.5, C_BAD, True, FONT_BODY), ("Bersifat prototipe konseptual; proyek aktual Pulau Laut adalah cable-stayed bentang 350 m (clearance 30 m KKJTJ).", 13.5, C_SOFT, False, FONT_BODY)],
        ], C_WARN),
    ]
    for idx, (ct, c_rows, cc) in enumerate(closing_cards):
        cx = 0.80 + idx * 6.20
        add_glass_card(s19, cx, 2.08, 6.00, 4.95, fill_alpha=83, border_alpha=12)
        lines = [[(ct, 15.5, cc, True, FONT_DISPLAY)]] + c_rows
        add_text_box(s19, cx + 0.24, 2.26, 5.52, 4.60, lines, line_spacing=1.28, space_after_pt=8)

    add_glass_card(s19, 0.80, 7.28, 18.40, 2.95, fill_alpha=85, border_alpha=18)
    add_text_box(
        s19,
        1.15,
        7.55,
        17.70,
        2.45,
        [
            [("Terima Kasih: Sesi Demo Live GUI & Tanya Jawab", 28, C_WHITE, True, FONT_DISPLAY)],
            [("Muhammad Farhan Abdul Azis (NIM 24060124140166), Algoritma Evolusioner", 16.5, C_BRAND_BLUE, True, FONT_BODY)],
            [("GUI: python -m bridge_evo_gui --host 127.0.0.1 --port 8080   (Uji Otomatis: 20/20 Pass)", 13.5, C_CYAN, False, FONT_MONO)],
        ],
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
        line_spacing=1.42,
        space_after_pt=6,
    )

    saved_path = target_path
    try:
        prs.save(saved_path)
    except PermissionError:
        if target_path == OUT_PPTX:
            print(f"Warning: {target_path} is locked by PowerPoint; saving to fallback {OUT_PPTX_FALLBACK}")
            saved_path = OUT_PPTX_FALLBACK
            prs.save(saved_path)
        else:
            raise
    print("Saved PPTX:", saved_path, "size:", saved_path.stat().st_size, "slides:", len(prs.slides))
    verify_output_pptx(saved_path)
    return saved_path


if __name__ == "__main__":
    main()
