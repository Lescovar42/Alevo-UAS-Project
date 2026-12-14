"""Continuous-segment clearances, airspace ceiling checks, precheck, and full design analysis."""

from __future__ import annotations

from typing import Any

import numpy as np

from .config import BridgeSpec, SiteScenario
from .fea import analyze_structure
from .topology import TrussTopology, build_topology, midpoint_road_crown


def window_bottom(
    xy: np.ndarray,
    edges: np.ndarray,
    radius: np.ndarray,
    window: tuple[float, float],
) -> np.ndarray:
    """Minimum of conservative circular-tube lower surfaces clipped to a horizontal window."""
    p, q = xy[:, edges[:, 0]], xy[:, edges[:, 1]]
    x0, x1, y0, y1 = p[:, :, 0], q[:, :, 0], p[:, :, 1], q[:, :, 1]
    dx = x1 - x0
    lo, hi = window[0] - radius[None, :], window[1] + radius[None, :]
    valid = (np.maximum(x0, x1) >= lo) & (np.minimum(x0, x1) <= hi)
    safe_dx = np.where(np.abs(dx) > 1e-12, dx, 1.0)
    ta, tb = (lo - x0) / safe_dx, (hi - x0) / safe_dx
    t0 = np.clip(np.minimum(ta, tb), 0.0, 1.0)
    t1 = np.clip(np.maximum(ta, tb), 0.0, 1.0)
    vertical = np.abs(dx) <= 1e-12
    t0 = np.where(vertical, 0.0, t0)
    t1 = np.where(vertical, 1.0, t1)
    bottom = np.minimum(y0 + t0 * (y1 - y0), y0 + t1 * (y1 - y0)) - radius[None, :]
    return np.where(valid, bottom, np.inf)


def roof_ratio(
    xy: np.ndarray,
    edges: np.ndarray,
    radius: np.ndarray,
    height_x: np.ndarray,
    height_cap: np.ndarray,
    roof_slope_val: float,
) -> np.ndarray:
    """Check each straight member at endpoints and every crossed ceiling breakpoint."""
    p, q = xy[:, edges[:, 0]], xy[:, edges[:, 1]]
    x0, dx = p[:, :, 0], q[:, :, 0] - p[:, :, 0]
    y0, dy = p[:, :, 1], q[:, :, 1] - p[:, :, 1]
    safe = np.where(np.abs(dx) > 1e-12, dx, 1.0)
    raw = (height_x[None, None, :] - x0[:, :, None]) / safe[:, :, None]
    t = np.concatenate((np.zeros((*dx.shape, 1)), np.ones((*dx.shape, 1)), raw), axis=2)
    valid = (t >= 0.0) & (t <= 1.0)
    t = np.clip(t, 0.0, 1.0)
    xx = x0[:, :, None] + t * dx[:, :, None]
    yy = y0[:, :, None] + t * dy[:, :, None]
    caps = np.interp(xx, height_x, height_cap)
    top = yy + radius[None, :, None] * (1.0 + roof_slope_val)
    return np.where(valid, top / caps, -np.inf).max(axis=(1, 2))


def precheck(scenario: SiteScenario, spec: BridgeSpec | None = None) -> list[str]:
    """Necessary geometric conditions only; passing is not proof of feasibility."""
    spec = spec or BridgeSpec()
    messages: list[str] = []
    if abs(scenario.exit - scenario.entry) / spec.span > spec.road_max_grade + 1e-12:
        messages.append("Endpoint rise exceeds span * maximum road grade.")
    if max(scenario.entry, scenario.exit) > spec.deck_height_cap:
        messages.append("An endpoint exceeds the deck-elevation cap.")
    caps = scenario.height_cap(spec)
    if min(caps[0] - scenario.entry, caps[-1] - scenario.exit) < spec.end_upper + spec.outer.min() / 2.0:
        messages.append("Fixed upper end node cannot fit under the endpoint height cap.")
    channel = scenario.channel
    if not (0.0 <= channel[0] < channel[1] <= spec.span):
        messages.append("Channel limits must be ordered and lie inside the span.")
    hx = spec.height_x_arr
    xx = np.r_[channel, hx[(hx > channel[0]) & (hx < channel[1])]]
    reachable_deck = np.minimum.reduce(
        [
            scenario.entry + spec.road_max_grade * xx,
            scenario.exit + spec.road_max_grade * (spec.span - xx),
            np.full_like(xx, spec.deck_height_cap),
        ]
    )
    minimum_deck = (
        scenario.high_water
        + scenario.ship_height
        + scenario.ship_margin
        + spec.lower_bounds[0]
        + spec.outer.min() / 2.0
    )
    if np.min(reachable_deck) < minimum_deck:
        messages.append(
            "Even the grade-limited maximum deck cannot fit minimum lower depth and ship clearance."
        )
    return messages


def site_metrics(
    result: dict[str, Any],
    scenario: SiteScenario,
    spec: BridgeSpec,
    topology: TrussTopology,
) -> dict[str, Any]:
    """Evaluate all 9 geometric, navigational, and road-alignment ratios."""
    ncase = result["u"].shape[1]
    loaded = result["nodes"][None, :, :] + result["u"].T.reshape(ncase, topology.n_node, 2)
    xy = np.concatenate((result["nodes"][None, :, :], loaded), axis=0)
    radius = spec.outer[result["states"][result["active"]] - 1] / 2.0
    tube_bottom = window_bottom(xy, result["edges"], radius, scenario.channel)
    deck_edges = topology.edge_groups["chords"][0]
    soffit = window_bottom(xy, deck_edges, np.zeros(spec.panels), scenario.channel) - spec.deck_thickness
    low_steel = tube_bottom.min(axis=1)
    low_soffit = soffit.min(axis=1)
    lowest = np.minimum(low_steel, low_soffit)
    clearance = lowest - scenario.high_water
    required = scenario.required_clearance
    ship_ratios = required / np.maximum(clearance, 0.01)

    height_ratios = roof_ratio(
        xy,
        result["edges"],
        radius,
        spec.height_x_arr,
        scenario.height_cap(spec),
        scenario.roof_slope(spec),
    )

    deck = result["nodes"][: spec.n_deck]
    grades = np.diff(deck[:, 1]) / np.diff(deck[:, 0])
    freeboard = (
        np.minimum(xy[:, result["edges"][:, 0], 1], xy[:, result["edges"][:, 1], 1]) - radius[None, :]
    ).min() - scenario.high_water
    crown = midpoint_road_crown(result["design"], scenario, spec)

    extra = np.array(
        [
            ship_ratios.max(),
            height_ratios.max(),
            np.abs(grades).max() / spec.road_max_grade,
            np.abs(np.diff(grades)).max() / spec.road_max_grade_change,
            deck[:, 1].max() / spec.deck_height_cap,
            spec.upper_bounds[0] / max(np.r_[spec.end_upper, result["design"]["upper_heights"]].min(), 0.01),
            spec.lower_bounds[0] / max(np.r_[spec.end_lower, result["design"]["lower_depths"]].min(), 0.01),
            spec.min_freeboard / max(freeboard, 0.01),
            scenario.road_crown_min / max(crown, 0.01),
        ],
        dtype=np.float64,
    )
    return dict(
        extra_ratios=extra,
        clearance_by_state=clearance,
        ship_margin_by_state=clearance - required,
        low_surface_by_state=lowest,
        height_ratio_by_state=height_ratios,
        grades=grades,
        freeboard=float(freeboard),
        road_crown_m=float(crown),
    )


def analyze_design(
    design: dict[str, np.ndarray],
    scenario: SiteScenario,
    spec: BridgeSpec | None = None,
    topology: TrussTopology | None = None,
    keep_stiffness: bool = False,
) -> dict[str, Any]:
    """Stateless full evaluation of a candidate bridge chromosome across 4 load cases & 12 constraints."""
    spec = spec or BridgeSpec()
    topology = topology or build_topology(spec)
    result = analyze_structure(design, scenario, spec, topology, keep_stiffness=keep_stiffness)
    if not result["stable"]:
        result.update(scenario=scenario.to_dict(), scenario_key=scenario.key)
        return result
    metrics = site_metrics(result, scenario, spec, topology)
    result.update(metrics)
    ratios = np.r_[result["ratios"], metrics["extra_ratios"]]
    excess = np.maximum(ratios - 1.0, 0.0)
    result.update(
        ratios=ratios,
        feasible=bool(np.all(ratios <= 1.0 + 1e-9)),
        violation=float(excess @ excess),
        scenario=scenario.to_dict(),
        scenario_key=scenario.key,
    )
    return result
