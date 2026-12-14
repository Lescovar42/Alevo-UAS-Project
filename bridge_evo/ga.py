"""Structured mixed-integer Genetic Algorithm with streaming callbacks and multi-seed runner."""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import os
from time import perf_counter
from typing import Any, Callable, Iterator

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from .config import (
    MEMBER_KEYS,
    SHAPE_KEYS,
    BridgeSpec,
    GARunConfig,
    SiteScenario,
    SustainabilityModel,
)
from .constraints import analyze_design, precheck
from .economics import compute_economics, compute_savings_summary
from .fea import verify_result
from .topology import (
    TrussTopology,
    build_topology,
    midpoint_road_crown,
    neutral_box_design,
    repair,
)


def rank(result: dict[str, Any]) -> tuple[int, float, float]:
    """Deb's 3-tier feasibility-first lexicographic ranking."""
    if not result.get("stable", False):
        return (2, float(np.inf), float(result.get("mass", np.inf)))
    if result["feasible"]:
        return (0, 0.0, float(result["mass"]))
    return (1, float(result["violation"]), float(result["mass"]))


def mutate(
    design: dict[str, np.ndarray],
    rng: np.random.Generator,
    scenario: SiteScenario,
    spec: BridgeSpec,
    feasible_parent: bool = False,
) -> dict[str, np.ndarray]:
    """Domain-aware mixed-integer mutation across sections, topology, shape, and road modes."""
    d = deepcopy(design)
    steps = [-1, -1, -1, 1] if feasible_parent else [-1, 1, 1]
    for _ in range(int(rng.integers(1, 6))):
        key = str(rng.choice(MEMBER_KEYS))
        a = d[key]
        row = int(rng.integers(a.shape[0]))
        start = int(rng.integers(a.shape[1]))
        stop = min(start + int(rng.integers(1, 7)), a.shape[1])
        block = a[row, start:stop]
        lower = 1 if key in ("chords", "verticals") else 0
        present = block > 0
        step = int(rng.choice(steps))
        block[present] = np.clip(block[present] + step, max(1, lower), spec.nsec)
    if feasible_parent and rng.random() < 0.15:
        key = str(rng.choice(MEMBER_KEYS))
        mask = d[key] > 0
        d[key][mask] = np.clip(d[key][mask] - 1, 1, spec.nsec)

    if rng.random() < 0.60:
        band, bay = int(rng.integers(2)), int(rng.integers(spec.panels))
        pair = d["local_braces"][band, bay].copy()
        action = int(rng.integers(3))
        if action == 0:
            pair = pair[::-1]
        elif action == 1 and np.count_nonzero(pair) == 2:
            pair[int(rng.integers(2))] = 0
        else:
            j = int(rng.integers(2))
            pair[j] = max(int(pair.max()), 5)
        d["local_braces"][band, bay] = pair

    if rng.random() < 0.35:
        b = int(rng.integers(2))
        bay = int(rng.integers(spec.panels - 1))
        orient = int(rng.integers(2))
        old = d["long_braces"][b, bay, orient]
        d["long_braces"][b, bay, orient] = 0 if old > 0 else int(rng.integers(5, spec.nsec + 1))

    x = np.arange(spec.panels - 1)
    n_shape = 2 if (not feasible_parent and rng.random() < 0.70) else 1
    if rng.random() < 0.92:
        for _ in range(n_shape):
            key = str(rng.choice(SHAPE_KEYS[:-1]))
            center = float(rng.uniform(0.0, spec.panels - 2))
            width = float(rng.uniform(1.8, 10.0))
            amp = 0.35 if "shift" in key else (2.5 if feasible_parent else 5.0)
            d[key] += rng.normal(0.0, amp) * np.exp(-0.5 * ((x - center) / width) ** 2)

    if rng.random() < (0.35 if feasible_parent else 0.65):
        idx = int(rng.integers(spec.road_modes))
        sigma = (0.35 if feasible_parent else 1.2) if idx == 0 else 0.15
        d["deck_warp"][idx] += rng.normal(0.0, sigma)

    return repair(d, rng, scenario, spec)


def crossover(
    a: dict[str, np.ndarray],
    b: dict[str, np.ndarray],
    rng: np.random.Generator,
    scenario: SiteScenario,
    spec: BridgeSpec,
) -> dict[str, np.ndarray]:
    """Zone crossover across contiguous panels + continuous shape blending."""
    d = deepcopy(a)
    left = int(rng.integers(0, spec.panels - 2))
    right = min(spec.panels, left + int(rng.integers(2, 11)))
    for key in MEMBER_KEYS:
        d[key][:, left:right] = b[key][:, left:right]
    alpha = float(rng.uniform(0.15, 0.85))
    for key in SHAPE_KEYS:
        d[key] = alpha * a[key] + (1.0 - alpha) * b[key]
    return repair(d, rng, scenario, spec)


def iter_ga(
    scenario: SiteScenario,
    spec: BridgeSpec | None = None,
    ga_config: GARunConfig | None = None,
    init_designs: list[dict[str, np.ndarray]] | None = None,
    topology: TrussTopology | None = None,
    econ_model: SustainabilityModel | None = None,
) -> Iterator[dict[str, Any]]:
    """Stream per-generation optimization events for live GUI/CLI progress consumers."""
    spec = spec or BridgeSpec()
    ga_config = ga_config or GARunConfig()
    topology = topology or build_topology(spec)
    econ_model = econ_model or SustainabilityModel()

    failures = precheck(scenario, spec)
    if failures:
        raise ValueError("; ".join(failures))

    rng = np.random.default_rng(ga_config.seed)
    if init_designs is None:
        pop = [neutral_box_design(rng, scenario, spec, topology) for _ in range(ga_config.population)]
    else:
        if len(init_designs) != ga_config.population:
            raise ValueError(
                f"init_designs length ({len(init_designs)}) must equal population ({ga_config.population})."
            )
        pop = [deepcopy(d) for d in init_designs]

    t0 = perf_counter()
    requests = 0
    cache: dict[bytes, dict[str, Any]] = {}

    def assess(d: dict[str, np.ndarray]) -> dict[str, Any]:
        nonlocal requests
        requests += 1
        key = b"".join(d[k].tobytes() for k in MEMBER_KEYS + SHAPE_KEYS)
        if key not in cache:
            res = analyze_design(d, scenario, spec, topology)
            cache[key] = {
                "stable": res["stable"],
                "feasible": res["feasible"],
                "violation": res["violation"],
                "mass": res["mass"],
                "clearance_min": float(res["clearance_by_state"].min()) if res["stable"] else 0.0,
                "max_ratio": float(res["ratios"].max()) if res["stable"] else float(np.inf),
                "active_members": int(len(res["edges"])) if res["stable"] else 0,
            }
        return dict(cache[key], design=d)

    scored = [assess(d) for d in pop]
    start_best = min(scored, key=rank)
    start_design = deepcopy(start_best["design"])
    first_feasible_gen: int | None = None
    first_feasible_design: dict[str, np.ndarray] | None = None

    def make_event(generation: int, batch: list[dict[str, Any]], is_final: bool = False) -> dict[str, Any]:
        nonlocal first_feasible_gen, first_feasible_design
        best = min(scored, key=rank)
        crown = midpoint_road_crown(best["design"], scenario, spec)
        just_found_ff = False
        if best["feasible"] and first_feasible_gen is None:
            first_feasible_gen = generation
            first_feasible_design = deepcopy(best["design"])
            just_found_ff = True
        econ = compute_economics(best["mass"], econ_model)
        return {
            "generation": generation,
            "total_generations": ga_config.generations,
            "requests": requests,
            "fea_calls": len(cache),
            "elapsed_s": perf_counter() - t0,
            "feasible": bool(best["feasible"]),
            "violation": float(best["violation"]),
            "best_mass_t": float(best["mass"] / 1000.0),
            "best_feasible_mass_t": float(best["mass"] / 1000.0) if best["feasible"] else float("nan"),
            "best_cost_usd_m": float(econ["cost_usd_m"]),
            "best_co2_t": float(econ["co2_tonnes"]),
            "road_crown_m": float(crown),
            "min_clearance_m": float(best["clearance_min"]),
            "max_ratio": float(best["max_ratio"]),
            "active_members": int(best["active_members"]),
            "new_feasible_pct": float(100.0 * np.mean([r["feasible"] for r in batch])),
            "just_found_first_feasible": just_found_ff,
            "first_feasible_gen": first_feasible_gen,
            "is_final": is_final,
            "best_design": deepcopy(best["design"]),
            "start_design": start_design if generation == 0 else None,
            "init_designs": pop if generation == 0 else None,
        }

    yield make_event(0, scored, is_final=(ga_config.generations == 0))

    for gen in range(1, ga_config.generations + 1):
        def pick_parent() -> dict[str, Any]:
            indices = rng.integers(len(scored), size=ga_config.tournament_k)
            return min((scored[int(j)] for j in indices), key=rank)

        children: list[dict[str, np.ndarray]] = []
        for _ in range(ga_config.population):
            p1 = pick_parent()
            if rng.random() < ga_config.crossover_rate:
                p2 = pick_parent()
                child = crossover(p1["design"], p2["design"], rng, scenario, spec)
                fp = bool(p1["feasible"] and p2["feasible"])
            else:
                child = deepcopy(p1["design"])
                fp = bool(p1["feasible"])
            children.append(mutate(child, rng, scenario, spec, feasible_parent=fp))

        evaluated = [assess(d) for d in children]
        scored = sorted(scored + evaluated, key=rank)[: ga_config.population]
        yield make_event(gen, evaluated, is_final=(gen == ga_config.generations))


def run_ga(
    scenario: SiteScenario,
    spec: BridgeSpec | None = None,
    ga_config: GARunConfig | None = None,
    init_designs: list[dict[str, np.ndarray]] | None = None,
    topology: TrussTopology | None = None,
    econ_model: SustainabilityModel | None = None,
    on_generation: Callable[[dict[str, Any]], None] | None = None,
    cancel_event: Any | None = None,
    verbose: bool = True,
    verify: bool = True,
) -> dict[str, Any]:
    """Execute full GA optimization with snapshot tracking, verification, and economics."""
    spec = spec or BridgeSpec()
    ga_config = ga_config or GARunConfig()
    topology = topology or build_topology(spec)
    econ_model = econ_model or SustainabilityModel()

    history_rows: list[dict[str, Any]] = []
    snapshot_map: dict[int, dict[str, np.ndarray]] = {}
    start_design: dict[str, np.ndarray] | None = None
    first_feasible_design: dict[str, np.ndarray] | None = None
    first_feasible_gen: int | None = None
    last_event: dict[str, Any] | None = None
    gen0_designs: list[dict[str, np.ndarray]] = []
    cancelled = False

    milestone_gens = {
        0,
        min(25, ga_config.generations),
        int(0.5 * ga_config.generations),
        int(0.75 * ga_config.generations),
        ga_config.generations,
    }

    with threadpool_limits(limits=1):
        for ev in iter_ga(
            scenario=scenario,
            spec=spec,
            ga_config=ga_config,
            init_designs=init_designs,
            topology=topology,
            econ_model=econ_model,
        ):
            last_event = ev
            gen = ev["generation"]
            if gen == 0:
                start_design = deepcopy(ev["start_design"])
                gen0_designs = [deepcopy(d) for d in (ev["init_designs"] or [])]
                snapshot_map[0] = deepcopy(ev["best_design"])
            if ev["just_found_first_feasible"]:
                first_feasible_gen = gen
                first_feasible_design = deepcopy(ev["best_design"])
                snapshot_map[gen] = deepcopy(ev["best_design"])
                if verbose:
                    print(
                        f"  >>> FIRST FEASIBLE at Gen {gen:3d} | mass {ev['best_mass_t']:,.1f} t "
                        f"| crown +{ev['road_crown_m']:.2f} m | {ev['elapsed_s']:.1f} s",
                        flush=True,
                    )
            if gen in milestone_gens:
                snapshot_map[gen] = deepcopy(ev["best_design"])

            if verbose and gen > 0 and (gen % 50 == 0 or gen == ga_config.generations):
                print(
                    f"  Gen {gen:3d} | feasible={str(ev['feasible']):5s} | "
                    f"viol={ev['violation']:.5f} | mass={ev['best_mass_t']:,.1f} t | "
                    f"crown=+{ev['road_crown_m']:.2f} m | {ev['elapsed_s']:.1f} s",
                    flush=True,
                )

            history_rows.append(
                {
                    "generation": gen,
                    "requests": ev["requests"],
                    "FEA calls": ev["fea_calls"],
                    "best violation": ev["violation"],
                    "best mass (t)": ev["best_mass_t"],
                    "best feasible mass (t)": ev["best_feasible_mass_t"],
                    "feasible": ev["feasible"],
                    "new candidates feasible (%)": ev["new_feasible_pct"],
                    "road crown (m)": ev["road_crown_m"],
                }
            )

            if on_generation is not None:
                on_generation(ev)
            if cancel_event is not None and cancel_event.is_set():
                cancelled = True
                snapshot_map[gen] = deepcopy(ev["best_design"])
                break

        assert last_event is not None and start_design is not None
        winner_design = deepcopy(last_event["best_design"])
        best_res = analyze_design(winner_design, scenario, spec, topology, keep_stiffness=True)
        start_res = analyze_design(start_design, scenario, spec, topology)
        ff_res = (
            analyze_design(first_feasible_design, scenario, spec, topology)
            if first_feasible_design is not None
            else None
        )
        init_results = [analyze_design(d, scenario, spec, topology) for d in gen0_designs]

        if verify and best_res["feasible"]:
            verify_result(best_res, spec, topology, eigen_check=True)

    history_df = pd.DataFrame(history_rows)
    feas_hist = history_df["best feasible mass (t)"].dropna()
    if len(feas_hist) > 1:
        assert np.all(np.diff(feas_hist) <= 1e-9), "Feasible mass must not worsen under elitism."

    chosen_gens = sorted(
        set(
            [0]
            + ([min(25, ga_config.generations)] if first_feasible_gen != 25 else [])
            + ([first_feasible_gen] if first_feasible_gen is not None else [])
            + [int(0.5 * ga_config.generations), int(0.75 * ga_config.generations), last_event["generation"]]
        )
    )
    snapshots = [(g, snapshot_map[g]) for g in chosen_gens if g in snapshot_map]
    if len(snapshots) > 6:
        idx = np.linspace(0, len(snapshots) - 1, 6, dtype=int)
        snapshots = [snapshots[int(i)] for i in idx]

    econ_summary = compute_savings_summary(start_res, ff_res, best_res, econ_model)

    return {
        "scenario_key": scenario.key,
        "seed": ga_config.seed,
        "cancelled": cancelled,
        "best": best_res,
        "winner": best_res,
        "start_result": start_res,
        "first_feasible_gen": first_feasible_gen,
        "first_feasible_result": ff_res,
        "baseline": ff_res,
        "init_designs": gen0_designs,
        "init_results": init_results,
        "history": history_df,
        "snapshots": snapshots,
        "economics": econ_summary,
        "seconds": float(last_event["elapsed_s"]),
        "requests": int(last_event["requests"]),
        "fea_calls": int(last_event["fea_calls"]),
    }


def _run_ga_seed_worker(args: tuple[SiteScenario, BridgeSpec, int, int, int]) -> dict[str, Any]:
    """Top-level picklable worker for Windows ProcessPoolExecutor multi-seed GA runs."""
    scenario, spec, seed, population, generations = args
    cfg = GARunConfig(seed=seed, population=population, generations=generations)
    res = run_ga(scenario, spec=spec, ga_config=cfg, verbose=False, verify=True)
    w = res["winner"]
    ff = res["first_feasible_result"]
    return {
        "scenario_key": scenario.key,
        "seed": seed,
        "feasible": bool(w["feasible"]),
        "start_feasible": bool(res["start_result"]["feasible"]),
        "first_feasible_gen": res["first_feasible_gen"],
        "first_feasible_mass_t": float(ff["mass"] / 1000.0) if ff is not None else float("nan"),
        "winner_mass_t": float(w["mass"] / 1000.0),
        "saving_vs_ff_pct": float(res["economics"]["pct_saved_vs_ff"]),
        "active_members": int(len(w["edges"])),
        "road_crown_m": float(w["road_crown_m"]),
        "min_clearance_m": float(w["clearance_by_state"].min()),
        "max_ratio": float(w["ratios"].max()),
        "seconds": float(res["seconds"]),
        "fea_calls": int(res["fea_calls"]),
    }


def run_multiseed_ga(
    scenario: SiteScenario,
    spec: BridgeSpec | None = None,
    seeds: tuple[int, ...] = (2027, 2028, 2029, 2030, 2031),
    population: int = 64,
    generations: int = 250,
    max_workers: int | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Run independent GA seeds in parallel to verify statistical reliability on a scenario."""
    spec = spec or BridgeSpec()
    tasks = [(scenario, spec, int(s), population, generations) for s in seeds]
    workers = max_workers or min(len(tasks), max(1, (os.cpu_count() or 2) - 1))

    if workers <= 1 or len(tasks) == 1:
        rows = [_run_ga_seed_worker(t) for t in tasks]
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            rows = list(pool.map(_run_ga_seed_worker, tasks))

    df = pd.DataFrame(rows)
    feas = df[df["feasible"]]
    summary = {
        "scenario_key": scenario.key,
        "n_seeds": len(seeds),
        "feasible_runs": int(len(feas)),
        "success_rate_pct": float(100.0 * len(feas) / len(seeds)),
        "mean_mass_t": float(feas["winner_mass_t"].mean()) if len(feas) else float("nan"),
        "std_mass_t": float(feas["winner_mass_t"].std(ddof=1)) if len(feas) > 1 else 0.0,
        "min_mass_t": float(feas["winner_mass_t"].min()) if len(feas) else float("nan"),
        "max_mass_t": float(feas["winner_mass_t"].max()) if len(feas) else float("nan"),
        "mean_ff_gen": float(feas["first_feasible_gen"].mean()) if len(feas) else float("nan"),
        "std_ff_gen": float(feas["first_feasible_gen"].std(ddof=1)) if len(feas) > 1 else 0.0,
        "mean_seconds": float(df["seconds"].mean()),
    }
    return df, summary
