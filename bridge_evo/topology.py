"""Truss connectivity, road profile, geometry synthesis, repair, and encoding helpers."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any

import numpy as np

from .config import MEMBER_KEYS, SHAPE_KEYS, BridgeSpec, SiteScenario


@dataclass(frozen=True)
class TrussTopology:
    """Immutable 2D truss connectivity, DOF masks, and 4-case external load matrix."""

    n_deck: int
    n_node: int
    n_members: int
    gene_count: int
    edge_groups: dict[str, np.ndarray]
    shapes: dict[str, tuple[int, ...]]
    slices: dict[str, slice]
    edges: np.ndarray
    fixed: np.ndarray
    free: np.ndarray
    external: np.ndarray


def build_topology(spec: BridgeSpec | None = None) -> TrussTopology:
    """Build the 99-node, 414-candidate-member truss connectivity and load matrix."""
    spec = spec or BridgeSpec()
    n_deck = spec.n_deck
    panels = spec.panels
    panel = spec.panel_length

    def node_id(level: int, p: int) -> int:
        return level * n_deck + p

    edge_groups = {
        "chords": np.array(
            [
                [(node_id(level, i), node_id(level, i + 1)) for i in range(panels)]
                for level in range(3)
            ]
        ),
        "verticals": np.array(
            [
                [(node_id(0, i), node_id(level, i)) for i in range(n_deck)]
                for level in (1, 2)
            ]
        ),
        "local_braces": np.array(
            [
                [
                    [(node_id(0, i), node_id(level, i + 1)), (node_id(0, i + 1), node_id(level, i))]
                    for i in range(panels)
                ]
                for level in (1, 2)
            ]
        ),
        "long_braces": np.array(
            [
                [
                    [(node_id(0, i), node_id(level, i + 2)), (node_id(0, i + 2), node_id(level, i))]
                    for i in range(panels - 1)
                ]
                for level in (1, 2)
            ]
        ),
    }
    shapes = {k: v.shape[:-1] for k, v in edge_groups.items()}
    edges = np.concatenate([v.reshape(-1, 2) for v in edge_groups.values()])

    slices: dict[str, slice] = {}
    cursor = 0
    for key in MEMBER_KEYS:
        size = int(np.prod(shapes[key]))
        slices[key] = slice(cursor, cursor + size)
        cursor += size

    n_members = len(edges)
    n_node = 3 * n_deck
    fixed = np.array([0, 1, 2 * panels + 1], dtype=np.int64)
    free = np.setdiff1d(np.arange(2 * n_node, dtype=np.int64), fixed)

    external = np.zeros((2 * n_node, len(spec.case_names)), dtype=np.float64)
    tributary = np.full(n_deck, panel, dtype=np.float64)
    tributary[[0, -1]] /= 2.0
    external[2 * np.arange(n_deck) + 1, :] = -spec.dead_line_load * tributary[:, None]
    internal = np.arange(1, panels)
    masks = [
        np.ones(panels - 1, dtype=bool),
        internal <= panels / 2,
        internal >= panels / 2,
        np.abs(internal - panels / 2) <= panels / 8,
    ]
    for case_idx, mask in enumerate(masks):
        external[2 * internal[mask] + 1, case_idx] -= spec.live_joint_load

    gene_count = n_members + 4 * (panels - 1) + spec.road_modes
    return TrussTopology(
        n_deck=n_deck,
        n_node=n_node,
        n_members=n_members,
        gene_count=gene_count,
        edge_groups=edge_groups,
        shapes=shapes,
        slices=slices,
        edges=edges,
        fixed=fixed,
        free=free,
        external=external,
    )


def flattened_states(design: dict[str, np.ndarray]) -> np.ndarray:
    """Concatenate the 4 discrete member-state arrays in canonical MEMBER_KEYS order."""
    return np.concatenate([design[k].ravel() for k in MEMBER_KEYS])


def road_elevation(
    design: dict[str, np.ndarray],
    xx: np.ndarray | float,
    scenario: SiteScenario,
    spec: BridgeSpec,
) -> np.ndarray:
    """Compute roadway deck elevation along horizontal x coordinates."""
    xx_arr = np.asarray(xx, dtype=np.float64)
    coefficients = design.get("deck_warp", np.zeros(spec.road_modes, dtype=np.float64))
    modes = np.arange(1, spec.road_modes + 1, dtype=np.float64)
    base = scenario.entry + (scenario.exit - scenario.entry) * xx_arr / spec.span
    return base + np.sin(np.pi * xx_arr[..., None] / spec.span * modes) @ coefficients


def midpoint_road_crown(
    design: dict[str, np.ndarray],
    scenario: SiteScenario,
    spec: BridgeSpec,
) -> float:
    """Return upward road camber at mid-span relative to the straight chord connecting endpoints."""
    mid_elev = float(road_elevation(design, spec.span / 2.0, scenario, spec))
    chord_mid = 0.5 * (scenario.entry + scenario.exit)
    return mid_elev - chord_mid


def geometry(
    design: dict[str, np.ndarray],
    scenario: SiteScenario,
    spec: BridgeSpec,
) -> np.ndarray:
    """Map chromosome arrays to (99, 2) nodal (x, y) coordinates."""
    x = np.linspace(0.0, spec.span, spec.n_deck)
    top_x = x + np.r_[0.0, design["upper_shift"], 0.0]
    low_x = x + np.r_[0.0, design["lower_shift"], 0.0]
    upper = np.r_[spec.end_upper, design["upper_heights"], spec.end_upper]
    lower = np.r_[spec.end_lower, design["lower_depths"], spec.end_lower]
    return np.column_stack(
        (
            np.r_[x, top_x, low_x],
            np.r_[
                road_elevation(design, x, scenario, spec),
                road_elevation(design, top_x, scenario, spec) + upper,
                road_elevation(design, low_x, scenario, spec) - lower,
            ],
        )
    )


def repair_members(
    design: dict[str, np.ndarray],
    rng: np.random.Generator,
    spec: BridgeSpec,
) -> dict[str, np.ndarray]:
    """Enforce integer section bounds, one diagonal per bay, and profile box bounds."""
    d = deepcopy(design)
    for key in MEMBER_KEYS:
        low = 1 if key in ("chords", "verticals") else 0
        d[key] = np.clip(np.rint(d[key]), low, spec.nsec).astype(np.int16)
    for band, bay in np.argwhere(d["local_braces"].sum(axis=2) == 0):
        d["local_braces"][band, bay, int(rng.integers(2))] = int(rng.integers(4, spec.nsec + 1))
    d["upper_heights"] = np.clip(d["upper_heights"], *spec.upper_bounds)
    d["lower_depths"] = np.clip(d["lower_depths"], *spec.lower_bounds)
    d["upper_shift"] = np.clip(d["upper_shift"], -spec.shift_limit, spec.shift_limit)
    d["lower_shift"] = np.clip(d["lower_shift"], -spec.shift_limit, spec.shift_limit)
    return d


def repair(
    design: dict[str, np.ndarray],
    rng: np.random.Generator,
    scenario: SiteScenario,
    spec: BridgeSpec,
) -> dict[str, np.ndarray]:
    """Honest box-bounds & grade-safety repair only; zero arch or channel pre-sculpting."""
    d = deepcopy(design)
    d.setdefault("deck_warp", np.zeros(spec.road_modes, dtype=np.float64))
    d["deck_warp"] = np.clip(d["deck_warp"], spec.road_coeff_low_arr, spec.road_coeff_high_arr)
    x = np.linspace(0.0, spec.span, spec.n_deck)
    for _ in range(50):
        road = road_elevation(d, x, scenario, spec)
        grades = np.diff(road) / spec.panel_length
        if (
            np.abs(grades).max() <= spec.road_max_grade + 1e-12
            and np.abs(np.diff(grades)).max() <= spec.road_max_grade_change + 1e-12
            and road.max() <= spec.deck_height_cap + 1e-12
        ):
            break
        d["deck_warp"] = 0.85 * d["deck_warp"]
    return repair_members(d, rng, spec)


def neutral_box_design(
    rng: np.random.Generator,
    scenario: SiteScenario,
    spec: BridgeSpec,
    topology: TrussTopology,
) -> dict[str, np.ndarray]:
    """Generate an unbiased boxy truss starting frame: flat-ish random profiles, near-flat road."""
    shapes = topology.shapes
    n_int = spec.panels - 1
    d: dict[str, np.ndarray] = {}
    d["chords"] = rng.integers(7, spec.nsec + 1, size=shapes["chords"], dtype=np.int16)
    d["verticals"] = rng.integers(5, spec.nsec + 1, size=shapes["verticals"], dtype=np.int16)
    d["local_braces"] = rng.integers(0, spec.nsec + 1, size=shapes["local_braces"], dtype=np.int16)
    lb = np.zeros(shapes["long_braces"], dtype=np.int16)
    mask = rng.random(lb.shape) < 0.12
    lb[mask] = rng.integers(4, spec.nsec + 1, size=int(mask.sum()), dtype=np.int16)
    d["long_braces"] = lb
    d["upper_heights"] = np.clip(
        rng.uniform(16.0, 24.0) + rng.normal(0.0, 1.2, size=n_int),
        *spec.upper_bounds,
    )
    d["lower_depths"] = np.clip(
        rng.uniform(7.0, 13.0) + rng.normal(0.0, 1.0, size=n_int),
        *spec.lower_bounds,
    )
    d["upper_shift"] = rng.uniform(-0.6, 0.6, size=n_int)
    d["lower_shift"] = rng.uniform(-0.6, 0.6, size=n_int)
    d["deck_warp"] = np.array(
        [
            rng.uniform(0.0, 3.5),
            rng.uniform(-0.20, 0.20),
            rng.uniform(-0.15, 0.15),
            rng.uniform(-0.10, 0.10),
            rng.uniform(-0.06, 0.06),
        ],
        dtype=np.float64,
    )
    return repair(d, rng, scenario, spec)


def vector_bounds(
    spec: BridgeSpec,
    topology: TrussTopology,
) -> tuple[list[tuple[str, tuple[int, ...], int, np.ndarray, np.ndarray, bool]], np.ndarray, np.ndarray]:
    """Return packed 543-D metadata and lower/upper bound vectors for continuous/hybrid solvers."""
    meta: list[tuple[str, tuple[int, ...], int, np.ndarray, np.ndarray, bool]] = []
    n_int = spec.panels - 1
    for key in MEMBER_KEYS + SHAPE_KEYS:
        if key in MEMBER_KEYS:
            lo = 1.0 if key in ("chords", "verticals") else 0.0
            hi = float(spec.nsec)
            shp = topology.shapes[key]
            sz = int(np.prod(shp))
            meta.append((key, shp, sz, np.full(sz, lo), np.full(sz, hi), True))
        elif key == "upper_heights":
            meta.append(
                (key, (n_int,), n_int, np.full(n_int, spec.upper_bounds[0]), np.full(n_int, spec.upper_bounds[1]), False)
            )
        elif key == "lower_depths":
            meta.append(
                (key, (n_int,), n_int, np.full(n_int, spec.lower_bounds[0]), np.full(n_int, spec.lower_bounds[1]), False)
            )
        elif key in ("upper_shift", "lower_shift"):
            meta.append(
                (key, (n_int,), n_int, np.full(n_int, -spec.shift_limit), np.full(n_int, spec.shift_limit), False)
            )
        elif key == "deck_warp":
            meta.append(
                (key, (spec.road_modes,), spec.road_modes, spec.road_coeff_low_arr.copy(), spec.road_coeff_high_arr.copy(), False)
            )
    vec_lo = np.concatenate([m[3] for m in meta])
    vec_hi = np.concatenate([m[4] for m in meta])
    return meta, vec_lo, vec_hi


def pack_design(
    design: dict[str, np.ndarray],
    meta: list[tuple[str, tuple[int, ...], int, np.ndarray, np.ndarray, bool]],
) -> np.ndarray:
    """Flatten a chromosome dictionary into a 1-D float64 vector."""
    return np.concatenate([design[m[0]].astype(np.float64).ravel() for m in meta])


def unpack_design(
    vec: np.ndarray,
    rng: np.random.Generator,
    meta: list[tuple[str, tuple[int, ...], int, np.ndarray, np.ndarray, bool]],
    vec_lo: np.ndarray,
    vec_hi: np.ndarray,
    scenario: SiteScenario,
    spec: BridgeSpec,
) -> dict[str, np.ndarray]:
    """Reconstruct and repair a chromosome dictionary from a 1-D vector."""
    clipped = np.clip(vec, vec_lo, vec_hi)
    d: dict[str, np.ndarray] = {}
    cursor = 0
    for key, shp, sz, _, _, is_int in meta:
        arr = clipped[cursor : cursor + sz].reshape(shp)
        d[key] = np.rint(arr).astype(np.int16) if is_int else arr.astype(np.float64)
        cursor += sz
    return repair(d, rng, scenario, spec)


def design_to_dict(design: dict[str, np.ndarray]) -> dict[str, Any]:
    """Convert NumPy chromosome arrays into plain JSON-serializable lists."""
    return {k: v.tolist() for k, v in design.items()}


def design_from_dict(payload: dict[str, Any]) -> dict[str, np.ndarray]:
    """Restore NumPy chromosome arrays with canonical dtypes from JSON lists."""
    d: dict[str, np.ndarray] = {}
    for k in MEMBER_KEYS:
        d[k] = np.asarray(payload[k], dtype=np.int16)
    for k in SHAPE_KEYS:
        d[k] = np.asarray(payload[k], dtype=np.float64)
    return d
