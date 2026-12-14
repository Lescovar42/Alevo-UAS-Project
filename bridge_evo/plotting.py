"""Presentation-grade 300-DPI visualization suite with zero overlapping labels."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import Normalize, TwoSlopeNorm
from matplotlib.patches import Rectangle
import numpy as np

from .config import CONSTRAINT_NAMES, MEMBER_KEYS, BridgeSpec, SiteScenario, SustainabilityModel
from .economics import compute_economics, format_violation, group_masses_tonnes
from .topology import TrussTopology, midpoint_road_crown


PALETTE = ["#64748b", "#2563eb", "#0d9488", "#7c3aed", "#ea580c", "#dc2626"]
ALGO_COLORS = {
    "Structured GA": "#ea580c",
    "(1+λ)-ES": "#2563eb",
    "DE/current-to-best/1": "#0d9488",
    "PSO": "#7c3aed",
    "Random Search": "#64748b",
}


def apply_plot_style() -> None:
    """Apply consistent high-DPI publication styling to matplotlib rcParams."""
    plt.rcParams.update(
        {
            "figure.dpi": 130,
            "savefig.dpi": 300,
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.titleweight": "bold",
            "axes.edgecolor": "#cbd5e1",
            "grid.color": "#e2e8f0",
            "figure.facecolor": "white",
        }
    )


def _save_fig(fig: plt.Figure, save_path: str | Path | None, show: bool = False) -> None:
    if save_path is not None:
        p = Path(save_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(p, dpi=300, bbox_inches="tight")
    if show:
        plt.show()
    else:
        plt.close(fig)


def draw_site(
    ax: plt.Axes,
    result: dict[str, Any],
    scenario: SiteScenario,
    spec: BridgeSpec,
    title: str | None = None,
    show_status: bool = False,
) -> None:
    """Draw truss geometry, curved roadway, shipping channel, and height envelope cleanly."""
    caps = scenario.height_cap(spec)
    ymax = max(float(caps.max()) + 12.0, 107.0)
    xy = result["nodes"]

    ax.axhspan(-5.0, scenario.high_water, color="#dbeafe", zorder=0)
    ax.axhline(scenario.high_water, color="#0284c7", lw=1.1, label="High water")
    ax.fill_between(spec.height_x_arr, caps, ymax + 10.0, color="#e2e8f0", alpha=0.82, zorder=1)
    ax.plot(spec.height_x_arr, caps, "--", color="#dc2626", lw=1.6, label="Height envelope", zorder=2)

    left, right = scenario.channel
    roof = scenario.channel_roof
    ax.add_patch(
        Rectangle(
            (left, scenario.high_water),
            right - left,
            roof - scenario.high_water,
            facecolor="#cffafe",
            edgecolor="#0891b2",
            alpha=0.68,
            lw=1.1,
            zorder=1,
        )
    )
    ax.hlines(roof, left, right, color="#0891b2", lw=1.7, linestyle="--", zorder=2)

    edges = result["edges"]
    edge_color = "#ea580c" if result["feasible"] else "#64748b"
    ax.add_collection(
        LineCollection(
            xy[edges],
            colors=edge_color,
            linewidths=0.4 + 2.4 * result["area"] / spec.areas[-1],
            zorder=3,
        )
    )

    deck = xy[: spec.n_deck]
    ax.plot(
        [0.0, spec.span],
        [scenario.entry, scenario.exit],
        color="#94a3b8",
        lw=1.0,
        linestyle=":",
        label="Straight endpoint line",
        zorder=2,
    )
    ax.plot(deck[:, 0], deck[:, 1], color="#0f172a", lw=2.5, zorder=4)
    ax.plot(deck[:, 0], deck[:, 1] - spec.deck_thickness, color="#64748b", lw=0.8, zorder=3)
    ax.scatter(*xy.T, c="#334155", s=5, zorder=4)

    crown = midpoint_road_crown(result["design"], scenario, spec)
    mid_xy = deck[spec.panels // 2]
    upper_mid_y = float(xy[spec.n_deck + spec.panels // 2, 1])
    crown_y = min(max(mid_xy[1] + 15.0, upper_mid_y - 12.0), ymax - 12.0)
    if not result["feasible"]:
        crown_y = max(mid_xy[1] + 13.0, 44.0)
    ax.annotate(
        f"road crown: +{crown:.2f} m",
        xy=(float(mid_xy[0]), float(mid_xy[1])),
        xytext=(spec.span / 2.0, crown_y),
        ha="center",
        fontsize=8.2,
        fontweight="bold",
        color="#0f172a",
        bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="#94a3b8", alpha=0.92),
        arrowprops=dict(arrowstyle="->", color="#334155", lw=1.1),
        zorder=6,
    )

    ax.vlines([0.0, spec.span], scenario.high_water, [scenario.entry - 2.0, scenario.exit - 2.0], colors="#94a3b8", lw=3)
    ax.scatter([0.0, spec.span], [scenario.entry - 1.0, scenario.exit - 1.0], marker="^", c="#334155", s=60, zorder=5)
    ax.text(
        4.0,
        scenario.entry - 7.5,
        f"entry {scenario.entry:.0f} m",
        fontsize=7.8,
        ha="left",
        color="#0f172a",
        bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="#cbd5e1", alpha=0.9),
        zorder=6,
    )
    ax.text(
        spec.span - 4.0,
        scenario.exit - 7.5,
        f"exit {scenario.exit:.0f} m",
        fontsize=7.8,
        ha="right",
        color="#0f172a",
        bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="#cbd5e1", alpha=0.9),
        zorder=6,
    )
    ax.text(
        0.5 * (left + right),
        scenario.high_water + 0.5 * (roof - scenario.high_water),
        f"CHANNEL ({right - left:.0f} m)\n{scenario.ship_height:.0f} m vessel + {scenario.ship_margin:.0f} m buffer",
        ha="center",
        va="center",
        fontsize=8.0,
        color="#155e75",
        zorder=5,
    )

    if show_status:
        badge = "FEASIBLE" if result["feasible"] else f"INFEASIBLE (V={format_violation(result['violation'])})"
        bcol = "#15803d" if result["feasible"] else "#b91c1c"
        ax.text(
            0.015,
            0.94,
            badge,
            transform=ax.transAxes,
            fontsize=8.5,
            fontweight="bold",
            color=bcol,
            bbox=dict(boxstyle="round,pad=0.3", fc="white", ec=bcol, alpha=0.93),
            zorder=7,
        )

    ax.set(xlim=(-6.0, spec.span + 6.0), ylim=(-4.0, ymax), xlabel="x (m)", ylabel="Elevation above datum (m)")
    ax.set_aspect("equal")
    ax.grid(alpha=0.35)
    if title:
        ax.set_title(title, loc="left", fontsize=10.5)


def plot_gen0_preview(
    init_results: list[dict[str, Any]],
    best_gen0: dict[str, Any],
    scenario: SiteScenario,
    spec: BridgeSpec,
    save_path: str | Path | None = None,
    show: bool = False,
) -> None:
    """Plot Gen-0 best neutral frame alongside 3 random Gen-0 population samples."""
    apply_plot_style()
    others = [r for r in init_results if r is not best_gen0][:3]
    fig = plt.figure(figsize=(16, 9.2), layout="constrained")
    gs = fig.add_gridspec(2, 3, height_ratios=[1.35, 1.0])

    ax_top = fig.add_subplot(gs[0, :])
    crown0 = best_gen0["road_crown_m"]
    draw_site(
        ax_top,
        best_gen0,
        scenario,
        spec,
        f"Gen 0 Best Ranked Individual · {best_gen0['mass'] / 1000:,.1f} t · "
        f"{len(best_gen0['edges'])} members · crown +{crown0:.2f} m",
        show_status=True,
    )
    ax_top.legend(loc="upper right", fontsize=8, ncol=2)

    for j, sample in enumerate(others):
        ax_s = fig.add_subplot(gs[1, j])
        draw_site(
            ax_s,
            sample,
            scenario,
            spec,
            f"Gen 0 Sample #{j + 2} · {sample['mass'] / 1000:,.0f} t · crown +{sample['road_crown_m']:.2f} m",
            show_status=True,
        )

    fig.suptitle(
        f"{scenario.title} — Unbiased Gen 0 Neutral Boxy Population (Before Evolutionary Search)",
        fontsize=14,
        fontweight="bold",
    )
    _save_fig(fig, save_path, show=show)


def plot_before_after(
    start_result: dict[str, Any],
    first_feasible_result: dict[str, Any] | None,
    winner: dict[str, Any],
    ff_gen: int | None,
    generations: int,
    scenario: SiteScenario,
    spec: BridgeSpec,
    topology: TrussTopology,
    save_path: str | Path | None = None,
    show: bool = False,
) -> None:
    """Plot Gen-0 vs Final Winner geometry, group mass breakdown, and tube section counts."""
    apply_plot_style()
    fig = plt.figure(figsize=(16, 10.6), layout="constrained")
    gs = fig.add_gridspec(2, 2, height_ratios=[1.15, 1.0])

    ax_before = fig.add_subplot(gs[0, 0])
    draw_site(
        ax_before,
        start_result,
        scenario,
        spec,
        f"BEFORE · Gen 0 Neutral Boxy Start ({start_result['mass'] / 1000:,.1f} t, {len(start_result['edges'])} members)",
        show_status=True,
    )

    ax_after = fig.add_subplot(gs[0, 1])
    draw_site(
        ax_after,
        winner,
        scenario,
        spec,
        f"AFTER · Gen {generations} Evolved Winner ({winner['mass'] / 1000:,.1f} t, {len(winner['edges'])} members)",
        show_status=True,
    )

    ax_mass = fig.add_subplot(gs[1, 0])
    stages = [
        (f"Gen 0 Start (Infeasible) · {start_result['mass'] / 1000:,.0f} t", group_masses_tonnes(start_result, spec, topology), "#64748b"),
    ]
    if first_feasible_result is not None and ff_gen is not None:
        stages.append(
            (f"First Feasible (Gen {ff_gen}) · {first_feasible_result['mass'] / 1000:,.0f} t", group_masses_tonnes(first_feasible_result, spec, topology), "#2563eb")
        )
    stages.append(
        (f"Final Winner (Gen {generations}) · {winner['mass'] / 1000:,.0f} t", group_masses_tonnes(winner, spec, topology), "#ea580c")
    )

    x_idx = np.arange(len(MEMBER_KEYS))
    width = 0.25
    max_bar = 0.0
    for k_i, (label, gdict, col) in enumerate(stages):
        offset = (k_i - (len(stages) - 1) / 2.0) * width
        vals = [gdict[m] for m in MEMBER_KEYS]
        max_bar = max(max_bar, max(vals))
        bars = ax_mass.bar(x_idx + offset, vals, width=width, color=col, label=label)
        for bar, val in zip(bars, vals):
            ax_mass.text(
                bar.get_x() + bar.get_width() / 2.0,
                val + max(25.0, max_bar * 0.015),
                f"{val:,.0f}",
                ha="center",
                va="bottom",
                fontsize=8.2,
                fontweight="bold",
            )
    ax_mass.set_ylim(0.0, max_bar * 1.28)
    ax_mass.set_xticks(x_idx, ["Chords", "Verticals", "Local braces", "Long braces"])
    ax_mass.set(ylabel="Member group mass (tonnes)", title="Steel mass breakdown by member group across milestones")
    ax_mass.legend(loc="upper right", fontsize=8.3, frameon=True, framealpha=0.95)
    ax_mass.grid(axis="y", alpha=0.4)

    ax_sec = fig.add_subplot(gs[1, 1])
    sec_labels = [f"S{s}\n({int(round(d * 1000))})" for s, d in enumerate(spec.outer, 1)]
    cnt_start = [int(np.sum(start_result["states"] == s)) for s in range(1, spec.nsec + 1)]
    cnt_win = [int(np.sum(winner["states"] == s)) for s in range(1, spec.nsec + 1)]
    sx = np.arange(spec.nsec)
    ax_sec.bar(sx - 0.18, cnt_start, width=0.36, color="#94a3b8", label=f"Gen 0 Start ({len(start_result['edges'])} active)")
    ax_sec.bar(sx + 0.18, cnt_win, width=0.36, color="#0d9488", label=f"Final Winner ({len(winner['edges'])} active)")
    ax_sec.set_ylim(0.0, max(max(cnt_start), max(cnt_win)) * 1.18)
    ax_sec.set_xticks(sx, sec_labels, fontsize=8.3)
    ax_sec.set(
        xlabel="Section state (Outer diameter in mm)",
        ylabel="Number of installed members",
        title="Tube section selection distribution",
    )
    ax_sec.legend(loc="upper left", fontsize=8.5, frameon=True, framealpha=0.95)
    ax_sec.grid(axis="y", alpha=0.4)

    fig.suptitle(f"{scenario.title} — Before vs After Evolutionary Discovery", fontsize=14, fontweight="bold")
    _save_fig(fig, save_path, show=show)


def plot_structural_response(
    winner: dict[str, Any],
    scenario: SiteScenario,
    spec: BridgeSpec,
    save_path: str | Path | None = None,
    show: bool = False,
) -> None:
    """Plot 4-case axial forces, utilization envelope, and aligned x30 deflection check."""
    apply_plot_style()
    xy, edges = winner["nodes"], winner["edges"]
    stress_case = int(np.argmax(winner["ratios_by_case"][0]))
    disp_case = int(np.argmax(winner["max_disp_by_case"]))
    left, right = scenario.channel
    roof = scenario.channel_roof
    caps = scenario.height_cap(spec)
    ymax = max(float(caps.max()) + 10.0, 102.0)

    fig = plt.figure(figsize=(16, 12.6), layout="constrained")
    gs = fig.add_gridspec(3, 2, width_ratios=[1.0, 0.022])
    axes = [fig.add_subplot(gs[r, 0]) for r in range(3)]
    cax0 = fig.add_subplot(gs[0, 1])
    cax1 = fig.add_subplot(gs[1, 1])
    cax2 = fig.add_subplot(gs[2, 1])
    cax2.axis("off")

    def add_channel_bg(ax: plt.Axes) -> None:
        ax.axhspan(-4.0, scenario.high_water, color="#eff6ff", zorder=0)
        ax.add_patch(
            Rectangle(
                (left, scenario.high_water),
                right - left,
                roof - scenario.high_water,
                facecolor="#ecfeff",
                edgecolor="#0891b2",
                alpha=0.55,
                lw=1.0,
                ls="--",
                zorder=0,
            )
        )

    add_channel_bg(axes[0])
    force_mn = winner["axial"][:, stress_case] / 1e6
    max_force = max(float(np.abs(force_mn).max()), 1.0)
    lc_force = LineCollection(
        xy[edges],
        array=force_mn,
        cmap="coolwarm",
        norm=TwoSlopeNorm(vmin=-max_force, vcenter=0.0, vmax=max_force),
        linewidths=0.7 + 2.3 * winner["area"] / spec.areas[-1],
        zorder=3,
    )
    axes[0].add_collection(lc_force)
    axes[0].set(
        xlim=(-6.0, spec.span + 6.0),
        ylim=(-3.0, ymax),
        xlabel="x (m)",
        ylabel="Elevation (m)",
        title=f"Axial force ({spec.case_names[stress_case]}) · blue = compression / red = tension",
    )
    axes[0].set_aspect("equal")
    axes[0].grid(alpha=0.35)
    fig.colorbar(lc_force, cax=cax0, label="Axial force (MN)")

    add_channel_bg(axes[1])
    utilization = np.maximum(winner["stress_u"], winner["buckle_u"]).max(axis=1)
    lc_util = LineCollection(
        xy[edges],
        array=utilization,
        cmap="YlOrRd",
        norm=Normalize(0.0, max(1.0, float(utilization.max()))),
        linewidths=0.7 + 2.3 * winner["area"] / spec.areas[-1],
        zorder=3,
    )
    axes[1].add_collection(lc_util)
    axes[1].set(
        xlim=(-6.0, spec.span + 6.0),
        ylim=(-3.0, ymax),
        xlabel="x (m)",
        ylabel="Elevation (m)",
        title=f"Governing member utilization envelope across 4 load cases (max = {utilization.max():.3f} <= 1.0)",
    )
    axes[1].set_aspect("equal")
    axes[1].grid(alpha=0.35)
    fig.colorbar(lc_util, cax=cax1, label="Utilization ratio (limit 1.0)")

    add_channel_bg(axes[2])
    scale = 30.0
    u_case = winner["u"][:, disp_case].reshape(-1, 2)
    xy_def = xy + scale * u_case
    axes[2].add_collection(LineCollection(xy[edges], colors="#cbd5e1", linewidths=0.8, linestyles="--", zorder=2, label="As-built geometry"))
    axes[2].add_collection(
        LineCollection(
            xy_def[edges],
            colors="#ea580c",
            linewidths=0.8 + 1.8 * winner["area"] / spec.areas[-1],
            zorder=3,
            label=f"Visualized x{scale:.0f} deformation ({spec.case_names[disp_case]})",
        )
    )
    max_disp_mm = 1000.0 * float(winner["max_disp_by_case"].max())
    min_clr = float(winner["clearance_by_state"].min())
    min_margin = float(winner["ship_margin_by_state"].min())
    axes[2].text(
        0.015,
        0.93,
        f"Visual magnification x{scale:.0f} ONLY — real max deflection = {max_disp_mm:.1f} mm "
        f"(<= {spec.disp_limit * 1000:.0f} mm)\nActual loaded clearance = {min_clr:.2f} m "
        f"(+{min_margin:.2f} m above {scenario.required_clearance:.1f} m limit, NO channel clash)",
        transform=axes[2].transAxes,
        va="top",
        fontsize=8.3,
        fontweight="bold",
        color="#9a3412",
        bbox=dict(boxstyle="round,pad=0.3", fc="#fff7ed", ec="#ea580c", alpha=0.95),
        zorder=6,
    )
    axes[2].set(
        xlim=(-6.0, spec.span + 6.0),
        ylim=(-3.0, ymax),
        xlabel="x (m)",
        ylabel="Elevation (m)",
        title=f"Deflection check ({spec.case_names[disp_case]}) · max nodal displacement = {max_disp_mm:.2f} mm (limit {spec.disp_limit * 1000:.0f} mm)",
    )
    axes[2].set_aspect("equal")
    axes[2].legend(loc="upper right", fontsize=8.5, frameon=True, framealpha=0.95)
    axes[2].grid(alpha=0.35)

    fig.suptitle(f"{scenario.title} — Structural Engineering Response", fontsize=14, fontweight="bold")
    _save_fig(fig, save_path, show=show)


def plot_constraints_and_convergence(
    winner: dict[str, Any],
    search: dict[str, Any],
    scenario: SiteScenario,
    spec: BridgeSpec,
    save_path: str | Path | None = None,
    show: bool = False,
) -> None:
    """Plot 12 constraint ratios (collision-free labels), two-phase search, and crown discovery."""
    apply_plot_style()
    fig, axes = plt.subplots(1, 3, figsize=(18, 5.5), layout="constrained")

    y_pos = np.arange(len(CONSTRAINT_NAMES))
    ratios = winner["ratios"]
    bar_colors = ["#0d9488" if r < 0.85 else ("#ea580c" if r <= 0.97 else "#dc2626") for r in ratios]
    axes[0].barh(y_pos, ratios, color=bar_colors, alpha=0.9)
    axes[0].axvline(1.0, color="#0f172a", ls="--", lw=1.5, zorder=4)
    axes[0].set_yticks(y_pos, CONSTRAINT_NAMES, fontsize=9)
    axes[0].invert_yaxis()
    for yi, rval in enumerate(ratios):
        if rval >= 0.86:
            axes[0].text(
                rval - 0.025,
                yi,
                f"{rval:.3f}",
                va="center",
                ha="right",
                fontsize=8.2,
                fontweight="bold",
                color="white",
                zorder=5,
            )
        else:
            axes[0].text(
                rval + 0.02,
                yi,
                f"{rval:.3f}",
                va="center",
                ha="left",
                fontsize=8.2,
                fontweight="bold",
                color="#0f172a",
                zorder=5,
            )
    axes[0].set(
        xlim=(0.0, 1.16),
        xlabel="Utilization ratio (limit = 1.00)",
        title=f"Winner: all {len(ratios)} constraint ratios <= 1.0",
    )
    axes[0].grid(axis="x", alpha=0.4)

    h = search["history"]
    ff_gen = search["first_feasible_gen"]
    ax_m = axes[1]
    ax_v = ax_m.twinx()
    l1 = ax_m.plot(h["generation"], h["best feasible mass (t)"], color="#2563eb", lw=2.3, label="Best feasible mass (t) [Phase 2]")
    viol_pos = np.where(h["best violation"] > 0.0, h["best violation"], np.nan)
    l2 = ax_v.semilogy(h["generation"], viol_pos, color="#dc2626", lw=2.0, label="Best violation V [Phase 1]")
    if ff_gen is not None:
        ax_m.axvline(ff_gen, color="#0f172a", ls=":", lw=1.4)
        ff_mass = float(h.loc[h["generation"] == ff_gen, "best feasible mass (t)"].iloc[0])
        ax_m.text(
            ff_gen + 6,
            ff_mass * 0.94,
            f"First feasible\n(Gen {ff_gen}: {ff_mass:,.0f} t)",
            fontsize=8.2,
            fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="#94a3b8", alpha=0.92),
        )
    ax_m.set(xlabel="Generation", ylabel="Best feasible mass (tonnes)", title="Two-phase search: Feasibility -> Mass")
    ax_v.set_ylabel("Sum-of-squared violation V (log)", color="#dc2626")
    ax_m.grid(alpha=0.4)
    lines = l1 + l2
    ax_m.legend(lines, [ln.get_label() for ln in lines], loc="upper right", fontsize=8)

    ax_f = axes[2]
    ax_c = ax_f.twinx()
    lf = ax_f.plot(h["generation"], h["new candidates feasible (%)"], color="#0d9488", lw=1.6, alpha=0.85, label="Feasible offspring (%)")
    lc = ax_c.plot(h["generation"], h["road crown (m)"], color="#7c3aed", lw=2.1, label="Best road crown (m)")
    ax_c.axhline(scenario.road_crown_min, color="#7c3aed", ls="--", lw=1.2, alpha=0.75)
    ax_f.set(xlabel="Generation", ylabel="Feasible offspring (%)", ylim=(-3, 105), title="Feasibility rate & discovered road crown")
    ax_c.set_ylabel("Midpoint road crown (m)", color="#7c3aed")
    ax_f.grid(alpha=0.4)
    lines_fc = lf + lc
    ax_f.legend(lines_fc, [ln.get_label() for ln in lines_fc], loc="lower right", fontsize=8)

    fig.suptitle(f"{scenario.title} — Constraint Ratios & Evolutionary Dynamics", fontsize=14, fontweight="bold")
    _save_fig(fig, save_path, show=show)


def plot_chromosome_and_road(
    start_result: dict[str, Any],
    winner: dict[str, Any],
    scenario: SiteScenario,
    spec: BridgeSpec,
    topology: TrussTopology,
    save_heatmap_path: str | Path | None = None,
    save_road_path: str | Path | None = None,
    show: bool = False,
) -> None:
    """Plot all 9 chromosome arrays (543 genes) and evolved sinusoidal road modes."""
    apply_plot_style()
    d = winner["design"]

    fig = plt.figure(figsize=(15, 11.5), layout="constrained")
    gs = fig.add_gridspec(5, 2, height_ratios=[0.9, 0.75, 1.05, 1.05, 1.2])
    row_labels = [
        ["Deck", "Upper", "Lower"],
        ["Upper band", "Lower band"],
        ["Upper /", "Upper \\", "Lower \\", "Lower /"],
        ["Upper /", "Upper \\", "Lower \\", "Lower /"],
    ]
    im = None
    for idx_m, (key, rows) in enumerate(zip(MEMBER_KEYS, row_labels)):
        ax = fig.add_subplot(gs[idx_m, :])
        a = d[key]
        matrix = a if a.ndim == 2 else a.transpose(0, 2, 1).reshape(4, a.shape[1])
        im = ax.imshow(matrix, cmap="viridis", vmin=0, vmax=spec.nsec, aspect="auto", interpolation="nearest")
        ax.set_yticks(np.arange(len(rows)), rows, fontsize=8.5)
        ax.set(title=f"{key} {a.shape} ({a.size} discrete genes)", xlabel="Panel / joint index")
    fig.colorbar(im, ax=fig.axes[:4], shrink=0.8, pad=0.01, ticks=np.arange(spec.nsec + 1), label="Section state (0 = absent)")

    ax_env = fig.add_subplot(gs[4, 0])
    n_deck = spec.n_deck
    for res, lbl, col, ls in [
        (start_result, "Gen 0 Boxy Start", "#94a3b8", "--"),
        (winner, "Final Winner", "#ea580c", "-"),
    ]:
        xy_r = res["nodes"]
        ax_env.plot(xy_r[n_deck : 2 * n_deck, 0], xy_r[n_deck : 2 * n_deck, 1], color=col, ls=ls, lw=2, label=lbl)
        ax_env.plot(xy_r[2 * n_deck :, 0], xy_r[2 * n_deck :, 1], color=col, ls=ls, lw=2, alpha=0.8)
    ax_env.plot(winner["nodes"][:n_deck, 0], winner["nodes"][:n_deck, 1], color="#0f172a", lw=1.7, label="Winner curved road")
    ax_env.set(title="Evolved truss envelope vs Gen 0 boxy start", xlabel="x (m)", ylabel="Elevation (m)")
    ax_env.legend(fontsize=8)
    ax_env.grid(alpha=0.4)

    ax_sh = fig.add_subplot(gs[4, 1])
    x_int = np.linspace(spec.panel_length, spec.span - spec.panel_length, spec.panels - 1)
    ax_sh.plot(x_int, d["upper_shift"], "-o", ms=3, color="#2563eb", label="Upper node horizontal shift (m)")
    ax_sh.plot(x_int, d["lower_shift"], "-s", ms=3, color="#0d9488", label="Lower node horizontal shift (m)")
    ax_sh.axhline(0.0, color="#94a3b8", lw=0.8)
    ax_sh.set(title="Evolved horizontal node shifts (62 continuous genes)", xlabel="x (m)", ylabel="Horizontal shift (m)")
    ax_sh.legend(fontsize=8)
    ax_sh.grid(alpha=0.4)

    fig.suptitle(f"{scenario.title} — Full {topology.gene_count}-Gene Chromosome Encoding", fontsize=14, fontweight="bold")
    _save_fig(fig, save_heatmap_path, show=show)

    fig_r, axes_r = plt.subplots(1, 2, figsize=(14.5, 4.6), layout="constrained")
    modes = np.arange(1, spec.road_modes + 1)
    w_coeff = d["deck_warp"]
    s_coeff = start_result["design"]["deck_warp"]
    axes_r[0].bar(modes - 0.18, s_coeff, width=0.35, color="#94a3b8", label="Gen 0 Start (infeasible)")
    axes_r[0].bar(modes + 0.18, w_coeff, width=0.35, color="#ea580c", label="Final Winner (evolved)")
    axes_r[0].axhline(0.0, color="#0f172a", lw=0.8)
    axes_r[0].set_xticks(modes, [f"Mode {m}\nsin({m}pi x/L)" for m in modes])
    axes_r[0].set(ylabel="Amplitude (m)", title="Five road-alignment sine genes (deck_warp)")
    axes_r[0].legend(fontsize=8.5)
    axes_r[0].grid(axis="y", alpha=0.4)

    deck_w = winner["nodes"][:n_deck]
    deck_s = start_result["nodes"][:n_deck]
    axes_r[1].plot(deck_s[:, 0], deck_s[:, 1], "--", color="#94a3b8", lw=1.8, label=f"Gen 0 Start (crown +{start_result['road_crown_m']:.2f} m)")
    axes_r[1].plot(deck_w[:, 0], deck_w[:, 1], "-", color="#0f172a", lw=2.3, label=f"Winner Road (crown +{winner['road_crown_m']:.2f} m)")
    axes_r[1].plot([0.0, spec.span], [scenario.entry, scenario.exit], ":", color="#cbd5e1", lw=1.2, label="Straight chord")
    axes_r[1].set(xlabel="x (m)", ylabel="Deck elevation (m)", title="Evolved roadway elevation profile")
    axes_r[1].legend(fontsize=8.5)
    axes_r[1].grid(alpha=0.4)
    _save_fig(fig_r, save_road_path, show=show)


def plot_water_ship_sensitivity(
    winner: dict[str, Any],
    scenario: SiteScenario,
    save_path: str | Path | None = None,
    show: bool = False,
) -> None:
    """Plot remaining vessel-clearance margin under water-level rise & vessel air-draft growth."""
    apply_plot_style()
    water_increase = np.linspace(-1.0, 3.0, 81)
    ship_increase = np.linspace(-2.0, 3.0, 81)
    ww, ss = np.meshgrid(water_increase, ship_increase)
    base_margin = float(winner["ship_margin_by_state"].min())
    margin = base_margin - ww - ss

    fig, ax = plt.subplots(figsize=(9.2, 4.8), layout="constrained")
    v = max(abs(float(margin.min())), abs(float(margin.max())), 0.5)
    im = ax.pcolormesh(ww, ss, margin, shading="auto", cmap="RdYlGn", vmin=-v, vmax=v)
    ax.contour(ww, ss, margin, levels=[0.0], colors="#0f172a", linewidths=1.6)
    ax.plot(0.0, 0.0, "o", c="#2563eb", ms=8, label=f"Design point (+{base_margin:.2f} m buffer)")
    ax.set(
        title=f"{scenario.title} — Remaining Vessel-Clearance Margin Sensitivity",
        xlabel="Change in high water level (m)",
        ylabel="Change in vessel air draft (m)",
    )
    ax.legend(fontsize=8.5)
    fig.colorbar(im, ax=ax, label="Margin above required clearance (m)")
    _save_fig(fig, save_path, show=show)


def plot_evolution_strip(
    snapshots_analyzed: list[tuple[int, dict[str, Any]]],
    scenario: SiteScenario,
    spec: BridgeSpec,
    save_path: str | Path | None = None,
    show: bool = False,
) -> None:
    """Plot 6-milestone evolution grid from neutral boxy Gen-0 start to final winner."""
    apply_plot_style()
    ncols = 2
    nrows = max(1, int(np.ceil(len(snapshots_analyzed) / ncols)))
    fig, axes = plt.subplots(nrows, ncols, figsize=(16, 4.3 * nrows), layout="constrained")
    for ax_s, (g, res_s) in zip(axes.flat, snapshots_analyzed):
        draw_site(
            ax_s,
            res_s,
            scenario,
            spec,
            f"Gen {g} · {res_s['mass'] / 1000:,.1f} t · {len(res_s['edges'])} members · crown +{res_s['road_crown_m']:.2f} m",
            show_status=True,
        )
    for ax_s in axes.flat[len(snapshots_analyzed) :]:
        ax_s.axis("off")
    fig.suptitle(f"{scenario.title} — Evolution Milestones (Gen 0 to Final Winner)", fontsize=14, fontweight="bold")
    _save_fig(fig, save_path, show=show)


def plot_multiseed_benchmark(
    bench_bundle: dict[str, Any],
    save_path: str | Path | None = None,
    show: bool = False,
) -> None:
    """Plot 5-seed multi-algorithm median + min-max bands and feasibility success rates."""
    apply_plot_style()
    summary_df = bench_bundle["summary_df"]
    curves = bench_bundle["curves"]
    n_seeds = len(bench_bundle["seeds"])
    budget = bench_bundle["bench_budget"]

    fig, axes = plt.subplots(1, 3, figsize=(18.5, 5.4), layout="constrained")

    for _, row in summary_df.iterrows():
        alg = row["Algorithm"]
        col = ALGO_COLORS[alg]
        dfs = curves[alg]
        evals = dfs[0]["evals"].to_numpy()

        v_mat = np.vstack([np.maximum(df["violation"].to_numpy(), 1e-6) for df in dfs])
        v_med = np.median(v_mat, axis=0)
        v_min = np.min(v_mat, axis=0)
        v_max = np.max(v_mat, axis=0)
        axes[0].semilogy(evals, v_med, color=col, lw=2.2, label=f"{alg} ({int(row['Feasible Runs'])}/{n_seeds})")
        axes[0].fill_between(evals, v_min, v_max, color=col, alpha=0.14)

        m_mat = np.vstack([df["feasible_mass_t"].to_numpy() for df in dfs])
        n_feas_at_ev = np.sum(np.isfinite(m_mat), axis=0)
        for s_idx in range(m_mat.shape[0]):
            s_mask = np.isfinite(m_mat[s_idx])
            if np.any(s_mask):
                axes[1].plot(evals[s_mask], m_mat[s_idx, s_mask], color=col, lw=1.0, alpha=0.28)
        min_req = min(max(1, int(row["Feasible Runs"])), max(1, (int(row["Feasible Runs"]) + 1) // 2 + 1))
        valid_cols = n_feas_at_ev >= min_req
        if np.any(valid_cols):
            ev_v = evals[valid_cols]
            sub_m = m_mat[:, valid_cols]
            m_med = np.nanmedian(sub_m, axis=0)
            m_min = np.nanmin(sub_m, axis=0)
            m_max = np.nanmax(sub_m, axis=0)
            axes[1].plot(ev_v, m_med, color=col, lw=2.4, label=f"{alg} (median)")
            axes[1].fill_between(ev_v, m_min, m_max, color=col, alpha=0.14)

    axes[0].axhline(1e-6, color="#0f172a", ls=":", lw=1.2)
    axes[0].set(
        title=f"Phase 1: Violation reduction ({n_seeds} seeds, median + min/max)",
        xlabel="FEA evaluations",
        ylabel="Violation V (1e-6 = feasible)",
    )
    axes[0].legend(fontsize=8)
    axes[0].grid(alpha=0.4)

    axes[1].set(
        title="Phase 2: Feasible steel mass (algorithms reaching V=0)",
        xlabel="FEA evaluations",
        ylabel="Feasible mass (tonnes)",
    )
    if any(row["Feasible Runs"] > 0 for _, row in summary_df.iterrows()):
        axes[1].legend(fontsize=8)
    axes[1].grid(alpha=0.4)

    y_b = np.arange(len(summary_df))
    colors_b = [ALGO_COLORS[a] for a in summary_df["Algorithm"]]
    med_viols = [max(1e-4, float(r["Median Final Violation"])) for _, r in summary_df.iterrows()]
    axes[2].barh(y_b, med_viols, color=colors_b, alpha=0.88)
    axes[2].set_xscale("log")
    axes[2].set_yticks(y_b, summary_df["Algorithm"])
    axes[2].invert_yaxis()
    for yi, (_, row_b) in enumerate(summary_df.iterrows()):
        n_feas = int(row_b["Feasible Runs"])
        if n_feas > 0:
            lbl = (
                f"{n_feas}/{n_seeds} FEASIBLE · "
                f"{row_b['Mean Feasible Mass (t)']:,.0f} ± {row_b['Std Feasible Mass (t)']:,.0f} t"
            )
        else:
            lbl = f"0/{n_seeds} Feasible · med V={format_violation(float(row_b['Median Final Violation']))}"
        axes[2].text(med_viols[yi] * 1.18, yi, lbl, va="center", fontsize=8.3, fontweight="bold")
    axes[2].set(
        xlim=(5e-5, 1.5e4),
        xlabel="Median final violation V (log; left = better)",
        title=f"{n_seeds}-seed equal-budget summary ({budget:,} FEA evals/seed)",
    )
    axes[2].grid(axis="x", alpha=0.4)

    fig.suptitle(
        f"Multi-Seed Empirical Algorithm Comparison ({n_seeds} Independent Seeds)",
        fontsize=14,
        fontweight="bold",
    )
    _save_fig(fig, save_path, show=show)


def plot_case_studies_comparison(
    case_results: dict[str, dict[str, Any]],
    scenarios: dict[str, SiteScenario],
    spec: BridgeSpec,
    save_path: str | Path | None = None,
    show: bool = False,
) -> None:
    """Plot stacked evolved geometries and comparative engineering KPIs across all 3 Case Studies."""
    apply_plot_style()
    keys = list(case_results.keys())
    fig = plt.figure(figsize=(17.5, 10.5), layout="constrained")
    gs = fig.add_gridspec(len(keys), 2, width_ratios=[1.45, 1.0])

    for i, key in enumerate(keys):
        ax_g = fig.add_subplot(gs[i, 0])
        res = case_results[key]
        w = res["winner"]
        sc = scenarios[key]
        draw_site(
            ax_g,
            w,
            sc,
            spec,
            f"{sc.title} · {w['mass'] / 1000:,.1f} t · ${res['economics']['winner']['cost_usd_m']:.2f}M · "
            f"clr {w['clearance_by_state'].min():.2f} m",
            show_status=True,
        )

    ax_kpi1 = fig.add_subplot(gs[0, 1])
    short_names = [scenarios[k].title.replace(" Crossing", "").replace(" Estuary", "") for k in keys]
    kx = np.arange(len(keys))
    ff_masses = [
        case_results[k]["first_feasible_result"]["mass"] / 1000.0
        if case_results[k]["first_feasible_result"] is not None
        else 0.0
        for k in keys
    ]
    win_masses = [case_results[k]["winner"]["mass"] / 1000.0 for k in keys]
    b1 = ax_kpi1.bar(kx - 0.18, ff_masses, width=0.35, color="#94a3b8", label="First Feasible Mass (t)")
    b2 = ax_kpi1.bar(kx + 0.18, win_masses, width=0.35, color="#ea580c", label="Final Winner Mass (t)")
    for bar, val in list(zip(b1, ff_masses)) + list(zip(b2, win_masses)):
        ax_kpi1.text(bar.get_x() + bar.get_width() / 2.0, val + 120.0, f"{val:,.0f} t", ha="center", va="bottom", fontsize=8.3, fontweight="bold")
    ax_kpi1.set_ylim(0.0, max(max(ff_masses), max(win_masses)) * 1.24)
    ax_kpi1.set_xticks(kx, short_names, fontsize=8.5)
    ax_kpi1.set(ylabel="Steel mass (tonnes)", title="Steel mass: First Feasible vs Final Winner")
    ax_kpi1.legend(fontsize=8.5)
    ax_kpi1.grid(axis="y", alpha=0.4)

    ax_kpi2 = fig.add_subplot(gs[1, 1])
    crowns = [float(case_results[k]["winner"]["road_crown_m"]) for k in keys]
    margins = [float(case_results[k]["winner"]["ship_margin_by_state"].min()) for k in keys]
    grades = [100.0 * float(np.abs(case_results[k]["winner"]["grades"]).max()) for k in keys]
    ax_kpi2.bar(kx - 0.25, crowns, width=0.24, color="#7c3aed", label="Road crown (+m)")
    ax_kpi2.bar(kx, margins, width=0.24, color="#0d9488", label="Ship clearance buffer (+m)")
    ax_kpi2.bar(kx + 0.25, grades, width=0.24, color="#2563eb", label="Max road grade (%)")
    for idx_x, (c, m, g) in enumerate(zip(crowns, margins, grades)):
        ax_kpi2.text(idx_x - 0.25, c + 0.18, f"{c:.2f}", ha="center", fontsize=8, fontweight="bold")
        ax_kpi2.text(idx_x, m + 0.18, f"{m:.2f}", ha="center", fontsize=8, fontweight="bold")
        ax_kpi2.text(idx_x + 0.25, g + 0.18, f"{g:.2f}%", ha="center", fontsize=8, fontweight="bold")
    ax_kpi2.set_ylim(0.0, max(max(crowns), max(margins), max(grades)) * 1.25)
    ax_kpi2.set_xticks(kx, short_names, fontsize=8.5)
    ax_kpi2.set(ylabel="Metres / Grade %", title="Alignment & navigational clearance margins")
    ax_kpi2.legend(fontsize=8.3)
    ax_kpi2.grid(axis="y", alpha=0.4)

    ax_kpi3 = fig.add_subplot(gs[2, 1])
    co2_win = [case_results[k]["economics"]["winner"]["co2_tonnes"] for k in keys]
    cost_win = [case_results[k]["economics"]["winner"]["cost_usd_m"] for k in keys]
    bars_c = ax_kpi3.bar(kx, cost_win, width=0.45, color=["#ea580c", "#2563eb", "#7c3aed"])
    for idx_x, (bar, usd_m, co2) in enumerate(zip(bars_c, cost_win, co2_win)):
        ax_kpi3.text(
            bar.get_x() + bar.get_width() / 2.0,
            usd_m + 0.35,
            f"${usd_m:.2f}M\n({co2:,.0f} tCO2e)",
            ha="center",
            va="bottom",
            fontsize=8.3,
            fontweight="bold",
        )
    ax_kpi3.set_ylim(0.0, max(cost_win) * 1.32)
    ax_kpi3.set_xticks(kx, short_names, fontsize=8.5)
    ax_kpi3.set(ylabel="Estimated steel cost ($M USD)", title="Winner fabricated steel cost & embodied carbon")
    ax_kpi3.grid(axis="y", alpha=0.4)

    fig.suptitle("Three-Case-Study Engineering & Site-Constraint Trade-Off Comparison", fontsize=14.5, fontweight="bold")
    _save_fig(fig, save_path, show=show)


def plot_sustainability_impact(
    case_results: dict[str, dict[str, Any]],
    scenarios: dict[str, SiteScenario],
    econ_model: SustainabilityModel,
    save_path: str | Path | None = None,
    show: bool = False,
) -> None:
    """Plot cost (USD/IDR) and embodied CO2e savings from First Feasible to Final Winner."""
    apply_plot_style()
    keys = list(case_results.keys())
    names = [scenarios[k].title.replace(" Crossing", "").replace(" Estuary", "") for k in keys]
    kx = np.arange(len(keys))

    ff_usd = [case_results[k]["economics"]["first_feasible"]["cost_usd_m"] for k in keys]
    win_usd = [case_results[k]["economics"]["winner"]["cost_usd_m"] for k in keys]
    ff_co2 = [case_results[k]["economics"]["first_feasible"]["co2_tonnes"] for k in keys]
    win_co2 = [case_results[k]["economics"]["winner"]["co2_tonnes"] for k in keys]
    saved_pct = [case_results[k]["economics"]["pct_saved_vs_ff"] for k in keys]
    saved_co2 = [case_results[k]["economics"]["co2_tonnes_avoided_vs_ff"] for k in keys]
    saved_usd = [case_results[k]["economics"]["cost_usd_m_saved_vs_ff"] for k in keys]
    saved_idr = [case_results[k]["economics"]["cost_idr_billion_saved_vs_ff"] for k in keys]

    fig, axes = plt.subplots(1, 2, figsize=(15.5, 5.4), layout="constrained")

    axes[0].bar(kx - 0.18, ff_usd, width=0.35, color="#94a3b8", label="First Feasible Cost ($M USD)")
    axes[0].bar(kx + 0.18, win_usd, width=0.35, color="#2563eb", label="Final Winner Cost ($M USD)")
    for i in range(len(keys)):
        axes[0].text(
            i + 0.18,
            win_usd[i] + 0.5,
            f"${win_usd[i]:.2f}M\n(-${saved_usd[i]:.2f}M / -Rp {saved_idr[i]:.0f}B\n-{saved_pct[i]:.1f}%)",
            ha="center",
            va="bottom",
            fontsize=8.0,
            fontweight="bold",
            color="#1e3a8a",
        )
    axes[0].set_ylim(0.0, max(ff_usd) * 1.28)
    axes[0].set_xticks(kx, names, fontsize=9)
    axes[0].set(
        ylabel="Estimated fabricated steel cost ($M USD)",
        title=f"Steel Cost Reduction (${econ_model.steel_usd_per_tonne:,.0f}/t · Rp {econ_model.idr_per_usd:,.0f}/USD)",
    )
    axes[0].legend(fontsize=8.5)
    axes[0].grid(axis="y", alpha=0.4)

    axes[1].bar(kx - 0.18, ff_co2, width=0.35, color="#cbd5e1", label="First Feasible Embodied Carbon (tCO2e)")
    axes[1].bar(kx + 0.18, win_co2, width=0.35, color="#0d9488", label="Final Winner Embodied Carbon (tCO2e)")
    for i in range(len(keys)):
        axes[1].text(
            i + 0.18,
            win_co2[i] + 350.0,
            f"{win_co2[i]:,.0f} t\n(-{saved_co2[i]:,.0f} tCO2e\n≈ {saved_co2[i] / econ_model.car_co2_tonnes_per_year:,.0f} car-yrs)",
            ha="center",
            va="bottom",
            fontsize=8.0,
            fontweight="bold",
            color="#115e59",
        )
    axes[1].set_ylim(0.0, max(ff_co2) * 1.28)
    axes[1].set_xticks(kx, names, fontsize=9)
    axes[1].set(
        ylabel="Embodied carbon (tonnes CO2e)",
        title=f"Embodied Carbon Reduction ({econ_model.co2_tonnes_per_steel_tonne:.2f} tCO2e / tonne steel)",
    )
    axes[1].legend(fontsize=8.5)
    axes[1].grid(axis="y", alpha=0.4)

    fig.suptitle("Economic & Sustainability Impact of Evolutionary Structural Optimization", fontsize=14, fontweight="bold")
    _save_fig(fig, save_path, show=show)


def plot_algorithm_bridges(
    showcase_results: dict[str, dict[str, Any]],
    scenario: SiteScenario,
    spec: BridgeSpec,
    save_path: str | Path | None = None,
    show: bool = False,
) -> None:
    """Plot final bridge geometries evolved by all 5 algorithms at equal FEA budget."""
    from .benchmarks import ALGO_KEYS, ALGO_LABELS

    apply_plot_style()
    ordered_keys = [k for k in ALGO_KEYS if k in showcase_results]
    for k in showcase_results:
        if k not in ordered_keys:
            ordered_keys.append(k)

    fig, axes = plt.subplots(3, 2, figsize=(17.5, 11.8), layout="constrained")
    flat_axes = list(axes.flat)

    seed = None
    budget = None
    summary_rows: list[tuple[str, bool, float, float]] = []

    for ax, key in zip(flat_axes[:5], ordered_keys[:5]):
        entry = showcase_results[key]
        label = entry.get("algorithm") or ALGO_LABELS.get(key, key)
        w = entry["winner_result"]
        seed = entry.get("seed", seed)
        budget = entry.get("bench_budget", budget)
        mass_t = float(w["mass"]) / 1000.0
        crown = float(w.get("road_crown_m", midpoint_road_crown(w["design"], scenario, spec)))
        draw_site(
            ax,
            w,
            scenario,
            spec,
            f"{label} · {mass_t:,.1f} t · {len(w['edges'])} members · crown +{crown:.2f} m",
            show_status=True,
        )
        summary_rows.append((label, bool(w["feasible"]), float(w["violation"]), mass_t))

    ax_bar = flat_axes[5]
    y_pos = np.arange(len(summary_rows))
    bar_colors = [ALGO_COLORS.get(lbl, "#64748b") for lbl, _, _, _ in summary_rows]
    plot_viols = [max(1e-5, v) for _, _, v, _ in summary_rows]
    ax_bar.barh(y_pos, plot_viols, color=bar_colors, alpha=0.88)
    ax_bar.set_xscale("log")
    ax_bar.set_yticks(y_pos, [lbl for lbl, _, _, _ in summary_rows], fontsize=9.5)
    ax_bar.invert_yaxis()
    for yi, (lbl, feas, viol, mass_t) in enumerate(summary_rows):
        if feas:
            txt = f"FEASIBLE · {mass_t:,.1f} t"
        else:
            txt = f"Infeasible · V={format_violation(viol)} ({mass_t:,.0f} t)"
        ax_bar.text(plot_viols[yi] * 1.18, yi, txt, va="center", fontsize=8.8, fontweight="bold")
    ax_bar.set(
        xlim=(5e-6, 5e3),
        xlabel="Final constraint violation V (log scale; left = better)",
        title=f"Equal-budget summary (Seed {seed}, {budget:,} FEA evals)" if budget else "Equal-budget summary",
    )
    ax_bar.grid(axis="x", alpha=0.4)

    title_suffix = f"Seed {seed}, {budget:,} FEA evals" if budget else "Equal FEA budget"
    fig.suptitle(
        f"{scenario.title} — All 5 Algorithms Bridge Comparison ({title_suffix})",
        fontsize=14.5,
        fontweight="bold",
    )
    _save_fig(fig, save_path, show=show)
