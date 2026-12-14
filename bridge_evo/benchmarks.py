"""Multi-algorithm streaming runners and parallel 5-seed equal-budget benchmark."""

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
from .ga import crossover, iter_ga, mutate, rank, run_ga
from .topology import (
    TrussTopology,
    build_topology,
    midpoint_road_crown,
    neutral_box_design,
    pack_design,
    unpack_design,
    vector_bounds,
)


ALGO_SPECS: tuple[tuple[str, str], ...] = (
    ("structured_ga", "Structured GA"),
    ("es_1_plus_lambda", "(1+λ)-ES"),
    ("de_current_to_best", "DE/current-to-best/1"),
    ("pso", "PSO"),
    ("random_search", "Random Search"),
)

ALGO_KEYS: tuple[str, ...] = tuple(k for k, _ in ALGO_SPECS)
ALGO_LABELS: dict[str, str] = dict(ALGO_SPECS)
ALGO_LABEL_TO_KEY: dict[str, str] = {label.lower(): key for key, label in ALGO_SPECS}
ALGO_ORDER: tuple[str, ...] = tuple(label for _, label in ALGO_SPECS)


def normalize_algorithm_key(value: str) -> str:
    """Normalize either an algorithm slug key or display label into its canonical key."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Algorithm name must be a non-empty string.")
    cleaned = value.strip().lower()
    if cleaned in ALGO_LABELS:
        return cleaned
    if cleaned in ALGO_LABEL_TO_KEY:
        return ALGO_LABEL_TO_KEY[cleaned]
    aliases = {
        "ga": "structured_ga",
        "es": "es_1_plus_lambda",
        "(1+lambda)-es": "es_1_plus_lambda",
        "de": "de_current_to_best",
        "random": "random_search",
    }
    if cleaned in aliases:
        return aliases[cleaned]
    valid = ", ".join(f"{k} ({v})" for k, v in ALGO_SPECS)
    raise ValueError(f"Unknown algorithm '{value}'. Valid options: {valid}")


def _eval_compact(
    d: dict[str, np.ndarray],
    scenario: SiteScenario,
    spec: BridgeSpec,
    topology: TrussTopology,
) -> dict[str, Any]:
    r = analyze_design(d, scenario, spec, topology)
    return {
        "stable": r["stable"],
        "feasible": r["feasible"],
        "violation": r["violation"],
        "mass": r["mass"],
        "design": d,
    }


def _log_point(
    hist: list[dict[str, Any]],
    eval_count: int,
    best_r: dict[str, Any],
    scenario: SiteScenario,
    spec: BridgeSpec,
    batch: list[dict[str, Any]] | None = None,
    iteration: int | None = None,
) -> None:
    crown = midpoint_road_crown(best_r["design"], scenario, spec)
    new_feas_pct = float(100.0 * np.mean([r["feasible"] for r in batch])) if batch else float("nan")
    hist.append(
        {
            "generation": int(iteration) if iteration is not None else len(hist),
            "evals": int(eval_count),
            "violation": float(best_r["violation"]),
            "feasible": bool(best_r["feasible"]),
            "feasible_mass_t": float(best_r["mass"] / 1000.0) if best_r["feasible"] else float("nan"),
            "mass_t": float(best_r["mass"] / 1000.0),
            "crown_m": float(crown),
            "new_feasible_pct": new_feas_pct,
        }
    )


def _select_snapshots(
    snapshot_map: dict[int, tuple[int, dict[str, np.ndarray]]],
    ff_it: int | None,
    total_iters: int,
) -> list[tuple[int, int, dict[str, np.ndarray]]]:
    m25 = min(25, total_iters)
    chosen = sorted(
        set(
            [0]
            + ([m25] if ff_it != m25 else [])
            + ([ff_it] if ff_it is not None else [])
            + [int(0.5 * total_iters), int(0.75 * total_iters), total_iters]
        )
    )
    snaps = [(it, snapshot_map[it][0], snapshot_map[it][1]) for it in chosen if it in snapshot_map]
    if len(snaps) > 6:
        idx = np.linspace(0, len(snaps) - 1, 6, dtype=int)
        snaps = [snaps[int(i)] for i in idx]
    return snaps


def iter_algorithm(
    algorithm: str,
    scenario: SiteScenario,
    spec: BridgeSpec | None = None,
    ga_config: GARunConfig | None = None,
    init_designs: list[dict[str, np.ndarray]] | None = None,
    topology: TrussTopology | None = None,
    econ_model: SustainabilityModel | None = None,
) -> Iterator[dict[str, Any]]:
    """Stream per-generation telemetry events for any of the 5 supported optimization algorithms."""
    algo_key = normalize_algorithm_key(algorithm)
    algo_label = ALGO_LABELS[algo_key]

    if algo_key == "structured_ga":
        for ev in iter_ga(
            scenario=scenario,
            spec=spec,
            ga_config=ga_config,
            init_designs=init_designs,
            topology=topology,
            econ_model=econ_model,
        ):
            ev["algorithm_key"] = algo_key
            ev["algorithm_label"] = algo_label
            yield ev
        return

    spec = spec or BridgeSpec()
    ga_config = ga_config or GARunConfig()
    topology = topology or build_topology(spec)
    econ_model = econ_model or SustainabilityModel()

    failures = precheck(scenario, spec)
    if failures:
        raise ValueError("; ".join(failures))

    pop_size = ga_config.population
    generations = ga_config.generations
    rng = np.random.default_rng(ga_config.seed)
    if init_designs is None:
        pop = [neutral_box_design(rng, scenario, spec, topology) for _ in range(pop_size)]
    else:
        if len(init_designs) != pop_size:
            raise ValueError(f"init_designs length ({len(init_designs)}) must equal population ({pop_size}).")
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

    def make_event(
        generation: int,
        best_item: dict[str, Any],
        batch: list[dict[str, Any]],
        is_final: bool = False,
    ) -> dict[str, Any]:
        nonlocal first_feasible_gen
        crown = midpoint_road_crown(best_item["design"], scenario, spec)
        just_found_ff = False
        if best_item["feasible"] and first_feasible_gen is None:
            first_feasible_gen = generation
            just_found_ff = True
        econ = compute_economics(best_item["mass"], econ_model)
        return {
            "algorithm_key": algo_key,
            "algorithm_label": algo_label,
            "generation": generation,
            "total_generations": generations,
            "requests": requests,
            "fea_calls": len(cache),
            "elapsed_s": perf_counter() - t0,
            "feasible": bool(best_item["feasible"]),
            "violation": float(best_item["violation"]),
            "best_mass_t": float(best_item["mass"] / 1000.0),
            "best_feasible_mass_t": float(best_item["mass"] / 1000.0) if best_item["feasible"] else float("nan"),
            "best_cost_usd_m": float(econ["cost_usd_m"]),
            "best_co2_t": float(econ["co2_tonnes"]),
            "road_crown_m": float(crown),
            "min_clearance_m": float(best_item["clearance_min"]),
            "max_ratio": float(best_item["max_ratio"]),
            "active_members": int(best_item["active_members"]),
            "new_feasible_pct": float(100.0 * np.mean([r["feasible"] for r in batch])),
            "just_found_first_feasible": just_found_ff,
            "first_feasible_gen": first_feasible_gen,
            "is_final": is_final,
            "best_design": deepcopy(best_item["design"]),
            "start_design": start_design if generation == 0 else None,
            "init_designs": pop if generation == 0 else None,
        }

    if algo_key == "es_1_plus_lambda":
        best = deepcopy(start_best)
        yield make_event(0, best, scored, is_final=(generations == 0))
        for gen in range(1, generations + 1):
            ch = [
                assess(mutate(best["design"], rng, scenario, spec, feasible_parent=best["feasible"]))
                for _ in range(pop_size)
            ]
            best = min([best] + ch, key=rank)
            yield make_event(gen, best, ch, is_final=(gen == generations))
        return

    if algo_key == "random_search":
        best = deepcopy(start_best)
        yield make_event(0, best, scored, is_final=(generations == 0))
        for gen in range(1, generations + 1):
            batch = []
            for _ in range(pop_size):
                r = assess(neutral_box_design(rng, scenario, spec, topology))
                batch.append(r)
                if rank(r) < rank(best):
                    best = r
            yield make_event(gen, best, batch, is_final=(gen == generations))
        return

    meta, vec_lo, vec_hi = vector_bounds(spec, topology)

    if algo_key == "de_current_to_best":
        sc = deepcopy(scored)
        vecs = np.array([pack_design(r["design"], meta) for r in sc])
        yield make_event(0, min(sc, key=rank), scored, is_final=(generations == 0))
        for gen in range(1, generations + 1):
            best_idx = min(range(pop_size), key=lambda i: rank(sc[i]))
            xbest = vecs[best_idx]
            trials = []
            for i in range(pop_size):
                choices = [j for j in range(pop_size) if j != i]
                idxs = rng.choice(choices, size=2, replace=False)
                f_mut = float(rng.uniform(0.4, 0.85))
                mutant = vecs[i] + f_mut * (xbest - vecs[i]) + f_mut * (vecs[idxs[0]] - vecs[idxs[1]])
                cr = rng.random(len(vec_lo)) < 0.08
                cr[int(rng.integers(len(vec_lo)))] = True
                trial_v = np.where(cr, mutant, vecs[i])
                trial_d = unpack_design(trial_v, rng, meta, vec_lo, vec_hi, scenario, spec)
                trial_r = assess(trial_d)
                trials.append(trial_r)
                if rank(trial_r) <= rank(sc[i]):
                    sc[i] = trial_r
                    vecs[i] = pack_design(trial_d, meta)
            yield make_event(gen, min(sc, key=rank), trials, is_final=(gen == generations))
        return

    if algo_key == "pso":
        sc = deepcopy(scored)
        pos = np.array([pack_design(r["design"], meta) for r in sc])
        vel = rng.uniform(-0.08, 0.08, size=pos.shape) * (vec_hi - vec_lo)
        pbest_pos = pos.copy()
        pbest_r = deepcopy(sc)
        gbest_idx = min(range(pop_size), key=lambda i: rank(pbest_r[i]))
        gbest_pos = pbest_pos[gbest_idx].copy()
        gbest_r = deepcopy(pbest_r[gbest_idx])
        vmax = 0.15 * (vec_hi - vec_lo)
        yield make_event(0, gbest_r, scored, is_final=(generations == 0))
        for gen in range(1, generations + 1):
            w_in = 0.75 - 0.35 * ((gen - 1) / max(generations - 1, 1))
            r1 = rng.random(pos.shape)
            r2 = rng.random(pos.shape)
            vel = np.clip(w_in * vel + 1.5 * r1 * (pbest_pos - pos) + 1.5 * r2 * (gbest_pos - pos), -vmax, vmax)
            pos = np.clip(pos + vel, vec_lo, vec_hi)
            trials = []
            for i in range(pop_size):
                d = unpack_design(pos[i], rng, meta, vec_lo, vec_hi, scenario, spec)
                r = assess(d)
                trials.append(r)
                if rank(r) < rank(pbest_r[i]):
                    pbest_r[i] = r
                    pbest_pos[i] = pos[i].copy()
                    if rank(r) < rank(gbest_r):
                        gbest_r = r
                        gbest_pos = pos[i].copy()
            yield make_event(gen, gbest_r, trials, is_final=(gen == generations))
        return


def run_algorithm(
    algorithm: str,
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
    """Run any of the 5 optimization algorithms with callbacks, cancellation, snapshots, and economics."""
    algo_key = normalize_algorithm_key(algorithm)
    algo_label = ALGO_LABELS[algo_key]

    if algo_key == "structured_ga":
        res = run_ga(
            scenario=scenario,
            spec=spec,
            ga_config=ga_config,
            init_designs=init_designs,
            topology=topology,
            econ_model=econ_model,
            on_generation=on_generation,
            cancel_event=cancel_event,
            verbose=verbose,
            verify=verify,
        )
        res["algorithm_key"] = algo_key
        res["algorithm_label"] = algo_label
        return res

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
        for ev in iter_algorithm(
            algorithm=algo_key,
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
                        f"  >>> [{algo_label}] FIRST FEASIBLE at Gen {gen:3d} | mass {ev['best_mass_t']:,.1f} t "
                        f"| crown +{ev['road_crown_m']:.2f} m | {ev['elapsed_s']:.1f} s",
                        flush=True,
                    )
            if gen in milestone_gens:
                snapshot_map[gen] = deepcopy(ev["best_design"])

            if verbose and gen > 0 and (gen % 50 == 0 or gen == ga_config.generations):
                print(
                    f"  [{algo_label}] Gen {gen:3d} | feasible={str(ev['feasible']):5s} | "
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
        "algorithm_key": algo_key,
        "algorithm_label": algo_label,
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


def run_single_seed_benchmark(
    scenario: SiteScenario,
    spec: BridgeSpec,
    seed: int,
    bench_pop: int = 48,
    bench_budget: int = 7680,
    capture_snapshots: bool = False,
) -> dict[str, Any]:
    """Run all 5 algorithms from an identical neutral Gen-0 population and FEA budget."""
    topology = build_topology(spec)
    meta, vec_lo, vec_hi = vector_bounds(spec, topology)
    bench_iters = max(1, bench_budget // bench_pop - 1)
    milestone_its = {
        0,
        min(25, bench_iters),
        int(0.5 * bench_iters),
        int(0.75 * bench_iters),
        bench_iters,
    }

    with threadpool_limits(limits=1):
        rng0 = np.random.default_rng(seed)
        shared_designs = [neutral_box_design(rng0, scenario, spec, topology) for _ in range(bench_pop)]
        shared_scored = [_eval_compact(d, scenario, spec, topology) for d in shared_designs]

        histories: dict[str, pd.DataFrame] = {}
        rows: list[dict[str, Any]] = []
        showcase: dict[str, Any] = {}

        def _record_snap(snap_map: dict[int, tuple[int, dict[str, np.ndarray]]], it: int, ev: int, best_r: dict[str, Any], force: bool = False) -> None:
            if capture_snapshots and (force or it in milestone_its):
                snap_map[it] = (ev, deepcopy(best_r["design"]))

        # 1. Structured GA
        t1 = perf_counter()
        rng = np.random.default_rng(seed)
        sc = deepcopy(shared_scored)
        hist: list[dict[str, Any]] = []
        snap_map: dict[int, tuple[int, dict[str, np.ndarray]]] = {}
        init_best = min(sc, key=rank)
        start_design_0 = deepcopy(init_best["design"]) if capture_snapshots else None
        ff_it = 0 if init_best["feasible"] else None
        ff_ev: int | None = bench_pop if init_best["feasible"] else None
        _log_point(hist, bench_pop, init_best, scenario, spec, batch=sc, iteration=0)
        _record_snap(snap_map, 0, bench_pop, init_best, force=True)
        for it in range(1, bench_iters + 1):
            def parent() -> dict[str, Any]:
                return min((sc[int(j)] for j in rng.integers(bench_pop, size=3)), key=rank)

            ch = []
            for _ in range(bench_pop):
                p1 = parent()
                if rng.random() < 0.65:
                    p2 = parent()
                    c = crossover(p1["design"], p2["design"], rng, scenario, spec)
                    fp = bool(p1["feasible"] and p2["feasible"])
                else:
                    c = deepcopy(p1["design"])
                    fp = bool(p1["feasible"])
                ch.append(_eval_compact(mutate(c, rng, scenario, spec, feasible_parent=fp), scenario, spec, topology))
            sc = sorted(sc + ch, key=rank)[:bench_pop]
            b = sc[0]
            ev_count = (it + 1) * bench_pop
            is_ff = b["feasible"] and ff_ev is None
            if is_ff:
                ff_ev = ev_count
                ff_it = it
            _log_point(hist, ev_count, b, scenario, spec, batch=ch, iteration=it)
            _record_snap(snap_map, it, ev_count, b, force=is_ff)
        dt = perf_counter() - t1
        wb = analyze_design(sc[0]["design"], scenario, spec, topology)
        histories["Structured GA"] = pd.DataFrame(hist)
        rows.append(
            {
                "Seed": seed,
                "Algorithm": "Structured GA",
                "Feasible": bool(wb["feasible"]),
                "Final violation": float(wb["violation"]),
                "Best feasible mass (t)": float(wb["mass"] / 1000.0) if wb["feasible"] else float("nan"),
                "Final mass (t)": float(wb["mass"] / 1000.0),
                "First feasible eval": float(ff_ev) if ff_ev is not None else float("nan"),
                "Active members": int(len(wb["edges"])),
                "Seconds": float(dt),
            }
        )
        if capture_snapshots:
            showcase["structured_ga"] = {
                "key": "structured_ga",
                "algorithm": "Structured GA",
                "seed": seed,
                "bench_pop": bench_pop,
                "bench_budget": bench_budget,
                "bench_iters": bench_iters,
                "winner_design": deepcopy(sc[0]["design"]),
                "start_design": start_design_0,
                "snapshots": _select_snapshots(snap_map, ff_it, bench_iters),
                "history_df": histories["Structured GA"],
                "first_feasible_gen": ff_it,
                "first_feasible_eval": ff_ev,
                "seconds": float(dt),
            }

        # 2. (1+lambda)-ES (mutation-only ablation)
        t1 = perf_counter()
        rng = np.random.default_rng(seed)
        best = deepcopy(min(shared_scored, key=rank))
        snap_map = {}
        start_design_es = deepcopy(best["design"]) if capture_snapshots else None
        hist = []
        ff_it = 0 if best["feasible"] else None
        ff_ev = bench_pop if best["feasible"] else None
        _log_point(hist, bench_pop, best, scenario, spec, batch=shared_scored, iteration=0)
        _record_snap(snap_map, 0, bench_pop, best, force=True)
        for it in range(1, bench_iters + 1):
            ch = [
                _eval_compact(
                    mutate(best["design"], rng, scenario, spec, feasible_parent=best["feasible"]),
                    scenario,
                    spec,
                    topology,
                )
                for _ in range(bench_pop)
            ]
            best = min([best] + ch, key=rank)
            ev_count = (it + 1) * bench_pop
            is_ff = best["feasible"] and ff_ev is None
            if is_ff:
                ff_ev = ev_count
                ff_it = it
            _log_point(hist, ev_count, best, scenario, spec, batch=ch, iteration=it)
            _record_snap(snap_map, it, ev_count, best, force=is_ff)
        dt = perf_counter() - t1
        wb = analyze_design(best["design"], scenario, spec, topology)
        histories["(1+λ)-ES"] = pd.DataFrame(hist)
        rows.append(
            {
                "Seed": seed,
                "Algorithm": "(1+λ)-ES",
                "Feasible": bool(wb["feasible"]),
                "Final violation": float(wb["violation"]),
                "Best feasible mass (t)": float(wb["mass"] / 1000.0) if wb["feasible"] else float("nan"),
                "Final mass (t)": float(wb["mass"] / 1000.0),
                "First feasible eval": float(ff_ev) if ff_ev is not None else float("nan"),
                "Active members": int(len(wb["edges"])),
                "Seconds": float(dt),
            }
        )
        if capture_snapshots:
            showcase["es_1_plus_lambda"] = {
                "key": "es_1_plus_lambda",
                "algorithm": "(1+λ)-ES",
                "seed": seed,
                "bench_pop": bench_pop,
                "bench_budget": bench_budget,
                "bench_iters": bench_iters,
                "winner_design": deepcopy(best["design"]),
                "start_design": start_design_es,
                "snapshots": _select_snapshots(snap_map, ff_it, bench_iters),
                "history_df": histories["(1+λ)-ES"],
                "first_feasible_gen": ff_it,
                "first_feasible_eval": ff_ev,
                "seconds": float(dt),
            }

        # 3. DE/current-to-best/1
        t1 = perf_counter()
        rng = np.random.default_rng(seed)
        sc = deepcopy(shared_scored)
        vecs = np.array([pack_design(r["design"], meta) for r in sc])
        init_best = min(sc, key=rank)
        snap_map = {}
        start_design_de = deepcopy(init_best["design"]) if capture_snapshots else None
        hist = []
        ff_it = 0 if init_best["feasible"] else None
        ff_ev = bench_pop if init_best["feasible"] else None
        _log_point(hist, bench_pop, init_best, scenario, spec, batch=sc, iteration=0)
        _record_snap(snap_map, 0, bench_pop, init_best, force=True)
        for it in range(1, bench_iters + 1):
            best_idx = min(range(bench_pop), key=lambda i: rank(sc[i]))
            xbest = vecs[best_idx]
            trials = []
            for i in range(bench_pop):
                choices = [j for j in range(bench_pop) if j != i]
                idxs = rng.choice(choices, size=2, replace=False)
                f_mut = float(rng.uniform(0.4, 0.85))
                mutant = vecs[i] + f_mut * (xbest - vecs[i]) + f_mut * (vecs[idxs[0]] - vecs[idxs[1]])
                cr = rng.random(len(vec_lo)) < 0.08
                cr[int(rng.integers(len(vec_lo)))] = True
                trial_v = np.where(cr, mutant, vecs[i])
                trial_d = unpack_design(trial_v, rng, meta, vec_lo, vec_hi, scenario, spec)
                trial_r = _eval_compact(trial_d, scenario, spec, topology)
                trials.append(trial_r)
                if rank(trial_r) <= rank(sc[i]):
                    sc[i] = trial_r
                    vecs[i] = pack_design(trial_d, meta)
            b = min(sc, key=rank)
            ev_count = (it + 1) * bench_pop
            is_ff = b["feasible"] and ff_ev is None
            if is_ff:
                ff_ev = ev_count
                ff_it = it
            _log_point(hist, ev_count, b, scenario, spec, batch=trials, iteration=it)
            _record_snap(snap_map, it, ev_count, b, force=is_ff)
        dt = perf_counter() - t1
        de_best = min(sc, key=rank)
        wb = analyze_design(de_best["design"], scenario, spec, topology)
        histories["DE/current-to-best/1"] = pd.DataFrame(hist)
        rows.append(
            {
                "Seed": seed,
                "Algorithm": "DE/current-to-best/1",
                "Feasible": bool(wb["feasible"]),
                "Final violation": float(wb["violation"]),
                "Best feasible mass (t)": float(wb["mass"] / 1000.0) if wb["feasible"] else float("nan"),
                "Final mass (t)": float(wb["mass"] / 1000.0),
                "First feasible eval": float(ff_ev) if ff_ev is not None else float("nan"),
                "Active members": int(len(wb["edges"])),
                "Seconds": float(dt),
            }
        )
        if capture_snapshots:
            showcase["de_current_to_best"] = {
                "key": "de_current_to_best",
                "algorithm": "DE/current-to-best/1",
                "seed": seed,
                "bench_pop": bench_pop,
                "bench_budget": bench_budget,
                "bench_iters": bench_iters,
                "winner_design": deepcopy(de_best["design"]),
                "start_design": start_design_de,
                "snapshots": _select_snapshots(snap_map, ff_it, bench_iters),
                "history_df": histories["DE/current-to-best/1"],
                "first_feasible_gen": ff_it,
                "first_feasible_eval": ff_ev,
                "seconds": float(dt),
            }

        # 4. PSO
        t1 = perf_counter()
        rng = np.random.default_rng(seed)
        sc = deepcopy(shared_scored)
        pos = np.array([pack_design(r["design"], meta) for r in sc])
        vel = rng.uniform(-0.08, 0.08, size=pos.shape) * (vec_hi - vec_lo)
        pbest_pos = pos.copy()
        pbest_r = deepcopy(sc)
        gbest_idx = min(range(bench_pop), key=lambda i: rank(pbest_r[i]))
        gbest_pos = pbest_pos[gbest_idx].copy()
        gbest_r = deepcopy(pbest_r[gbest_idx])
        vmax = 0.15 * (vec_hi - vec_lo)
        snap_map = {}
        start_design_pso = deepcopy(gbest_r["design"]) if capture_snapshots else None
        hist = []
        ff_it = 0 if gbest_r["feasible"] else None
        ff_ev = bench_pop if gbest_r["feasible"] else None
        _log_point(hist, bench_pop, gbest_r, scenario, spec, batch=sc, iteration=0)
        _record_snap(snap_map, 0, bench_pop, gbest_r, force=True)
        for it in range(1, bench_iters + 1):
            w_in = 0.75 - 0.35 * ((it - 1) / max(bench_iters - 1, 1))
            r1 = rng.random(pos.shape)
            r2 = rng.random(pos.shape)
            vel = np.clip(w_in * vel + 1.5 * r1 * (pbest_pos - pos) + 1.5 * r2 * (gbest_pos - pos), -vmax, vmax)
            pos = np.clip(pos + vel, vec_lo, vec_hi)
            trials = []
            for i in range(bench_pop):
                d = unpack_design(pos[i], rng, meta, vec_lo, vec_hi, scenario, spec)
                r = _eval_compact(d, scenario, spec, topology)
                trials.append(r)
                if rank(r) < rank(pbest_r[i]):
                    pbest_r[i] = r
                    pbest_pos[i] = pos[i].copy()
                    if rank(r) < rank(gbest_r):
                        gbest_r = r
                        gbest_pos = pos[i].copy()
            ev_count = (it + 1) * bench_pop
            is_ff = gbest_r["feasible"] and ff_ev is None
            if is_ff:
                ff_ev = ev_count
                ff_it = it
            _log_point(hist, ev_count, gbest_r, scenario, spec, batch=trials, iteration=it)
            _record_snap(snap_map, it, ev_count, gbest_r, force=is_ff)
        dt = perf_counter() - t1
        wb = analyze_design(gbest_r["design"], scenario, spec, topology)
        histories["PSO"] = pd.DataFrame(hist)
        rows.append(
            {
                "Seed": seed,
                "Algorithm": "PSO",
                "Feasible": bool(wb["feasible"]),
                "Final violation": float(wb["violation"]),
                "Best feasible mass (t)": float(wb["mass"] / 1000.0) if wb["feasible"] else float("nan"),
                "Final mass (t)": float(wb["mass"] / 1000.0),
                "First feasible eval": float(ff_ev) if ff_ev is not None else float("nan"),
                "Active members": int(len(wb["edges"])),
                "Seconds": float(dt),
            }
        )
        if capture_snapshots:
            showcase["pso"] = {
                "key": "pso",
                "algorithm": "PSO",
                "seed": seed,
                "bench_pop": bench_pop,
                "bench_budget": bench_budget,
                "bench_iters": bench_iters,
                "winner_design": deepcopy(gbest_r["design"]),
                "start_design": start_design_pso,
                "snapshots": _select_snapshots(snap_map, ff_it, bench_iters),
                "history_df": histories["PSO"],
                "first_feasible_gen": ff_it,
                "first_feasible_eval": ff_ev,
                "seconds": float(dt),
            }

        # 5. Random Search
        t1 = perf_counter()
        rng = np.random.default_rng(seed)
        best = deepcopy(min(shared_scored, key=rank))
        snap_map = {}
        start_design_rs = deepcopy(best["design"]) if capture_snapshots else None
        hist = []
        ff_it = 0 if best["feasible"] else None
        ff_ev = bench_pop if best["feasible"] else None
        _log_point(hist, bench_pop, best, scenario, spec, batch=shared_scored, iteration=0)
        _record_snap(snap_map, 0, bench_pop, best, force=True)
        for it in range(1, bench_iters + 1):
            trials = []
            for _ in range(bench_pop):
                r = _eval_compact(neutral_box_design(rng, scenario, spec, topology), scenario, spec, topology)
                trials.append(r)
                if rank(r) < rank(best):
                    best = r
            ev_count = (it + 1) * bench_pop
            is_ff = best["feasible"] and ff_ev is None
            if is_ff:
                ff_ev = ev_count
                ff_it = it
            _log_point(hist, ev_count, best, scenario, spec, batch=trials, iteration=it)
            _record_snap(snap_map, it, ev_count, best, force=is_ff)
        dt = perf_counter() - t1
        wb = analyze_design(best["design"], scenario, spec, topology)
        histories["Random Search"] = pd.DataFrame(hist)
        rows.append(
            {
                "Seed": seed,
                "Algorithm": "Random Search",
                "Feasible": bool(wb["feasible"]),
                "Final violation": float(wb["violation"]),
                "Best feasible mass (t)": float(wb["mass"] / 1000.0) if wb["feasible"] else float("nan"),
                "Final mass (t)": float(wb["mass"] / 1000.0),
                "First feasible eval": float(ff_ev) if ff_ev is not None else float("nan"),
                "Active members": int(len(wb["edges"])),
                "Seconds": float(dt),
            }
        )
        if capture_snapshots:
            showcase["random_search"] = {
                "key": "random_search",
                "algorithm": "Random Search",
                "seed": seed,
                "bench_pop": bench_pop,
                "bench_budget": bench_budget,
                "bench_iters": bench_iters,
                "winner_design": deepcopy(best["design"]),
                "start_design": start_design_rs,
                "snapshots": _select_snapshots(snap_map, ff_it, bench_iters),
                "history_df": histories["Random Search"],
                "first_feasible_gen": ff_it,
                "first_feasible_eval": ff_ev,
                "seconds": float(dt),
            }

    out: dict[str, Any] = {"seed": seed, "rows": rows, "histories": histories}
    if capture_snapshots:
        out["showcase"] = showcase
    return out


def _bench_worker(args: tuple[SiteScenario, BridgeSpec, int, int, int, bool]) -> dict[str, Any]:
    scenario, spec, seed, bench_pop, bench_budget, capture_snapshots = args
    return run_single_seed_benchmark(
        scenario,
        spec,
        seed,
        bench_pop=bench_pop,
        bench_budget=bench_budget,
        capture_snapshots=capture_snapshots,
    )


def run_multiseed_benchmark(
    scenario: SiteScenario,
    spec: BridgeSpec | None = None,
    seeds: tuple[int, ...] = (2027, 2028, 2029, 2030, 2031),
    bench_pop: int = 48,
    bench_budget: int = 7680,
    max_workers: int | None = None,
) -> dict[str, Any]:
    """Run the 5-algorithm equal-budget benchmark across multiple seeds in parallel."""
    spec = spec or BridgeSpec()
    primary_seed = int(seeds[0])
    tasks = [
        (scenario, spec, int(s), bench_pop, bench_budget, int(s) == primary_seed)
        for s in seeds
    ]
    workers = max_workers or min(len(tasks), max(1, (os.cpu_count() or 2) - 1))

    if workers <= 1 or len(tasks) == 1:
        seed_outputs = [_bench_worker(t) for t in tasks]
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            seed_outputs = list(pool.map(_bench_worker, tasks))

    all_rows: list[dict[str, Any]] = []
    curves: dict[str, list[pd.DataFrame]] = {alg: [] for alg in ALGO_ORDER}
    showcase: dict[str, Any] | None = None
    for out in seed_outputs:
        all_rows.extend(out["rows"])
        for alg in ALGO_ORDER:
            curves[alg].append(out["histories"][alg])
        if "showcase" in out:
            showcase = out["showcase"]

    runs_df = pd.DataFrame(all_rows)
    summary_rows: list[dict[str, Any]] = []
    for alg in ALGO_ORDER:
        sub = runs_df[runs_df["Algorithm"] == alg]
        feas_sub = sub[sub["Feasible"]]
        summary_rows.append(
            {
                "Algorithm": alg,
                "Seeds": int(len(sub)),
                "Feasible Runs": int(len(feas_sub)),
                "Success Rate (%)": float(100.0 * len(feas_sub) / len(sub)),
                "Mean Final Violation": float(sub["Final violation"].mean()),
                "Std Final Violation": float(sub["Final violation"].std(ddof=1)) if len(sub) > 1 else 0.0,
                "Median Final Violation": float(sub["Final violation"].median()),
                "Mean Feasible Mass (t)": float(feas_sub["Best feasible mass (t)"].mean()) if len(feas_sub) else float("nan"),
                "Std Feasible Mass (t)": float(feas_sub["Best feasible mass (t)"].std(ddof=1)) if len(feas_sub) > 1 else (0.0 if len(feas_sub) == 1 else float("nan")),
                "Best Feasible Mass (t)": float(feas_sub["Best feasible mass (t)"].min()) if len(feas_sub) else float("nan"),
                "Median First Feasible Eval": float(feas_sub["First feasible eval"].median()) if len(feas_sub) else float("nan"),
                "Mean Seconds": float(sub["Seconds"].mean()),
            }
        )
    summary_df = pd.DataFrame(summary_rows)
    return {
        "scenario_key": scenario.key,
        "seeds": list(seeds),
        "showcase_seed": primary_seed,
        "bench_pop": bench_pop,
        "bench_budget": bench_budget,
        "runs_df": runs_df,
        "summary_df": summary_df,
        "curves": curves,
        "showcase": showcase,
    }
