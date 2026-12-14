"""Structured CSV, JSON, NPZ, and PPT metrics manifest exporters."""

from __future__ import annotations

import json
import math
import platform
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import scipy

from .config import CASE_NAMES, CONSTRAINT_NAMES, BridgeSpec, SiteScenario, SustainabilityModel
from .constraints import analyze_design
from .economics import compute_economics, compute_savings_summary, format_violation, group_masses_tonnes
from .topology import TrussTopology, design_to_dict, geometry


def _sanitize_json(obj: Any) -> Any:
    """Convert NaN/Inf floats and Path/NumPy scalars into strict RFC 8259 JSON values."""
    if isinstance(obj, dict):
        return {k: _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(v) for v in obj]
    if isinstance(obj, Path):
        return obj.as_posix()
    if isinstance(obj, np.generic):
        return _sanitize_json(obj.item())
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def export_case_study_artifacts(
    case_key: str,
    exp: dict[str, Any],
    scenario: SiteScenario,
    spec: BridgeSpec,
    topology: TrussTopology,
    out_dir: str | Path,
) -> Path:
    """Export per-case-study chromosomes, schedules, constraints, and convergence logs."""
    folder = Path(out_dir) / case_key
    folder.mkdir(parents=True, exist_ok=True)
    r = exp["winner"]
    sr = exp["start_result"]
    ff = exp["first_feasible_result"]

    np.savez_compressed(folder / "chromosome.npz", **r["design"])
    (folder / "chromosome.json").write_text(json.dumps(design_to_dict(r["design"]), indent=2), encoding="utf-8")
    (folder / "start_chromosome.json").write_text(json.dumps(design_to_dict(sr["design"]), indent=2), encoding="utf-8")

    pd.DataFrame(r["nodes"], columns=["x (m)", "y (m)"]).to_csv(folder / "nodes.csv", index_label="node")
    pd.DataFrame(
        {
            "candidate member": r["member_ids"],
            "node i": r["edges"][:, 0],
            "node j": r["edges"][:, 1],
            "section state": r["states"][r["active"]],
            "length (m)": r["length"],
            "area (mm²)": r["area"] * 1e6,
            "stress ratio envelope": r["stress_u"].max(axis=1),
            "Euler ratio envelope": r["buckle_u"].max(axis=1),
        }
    ).to_csv(folder / "members.csv", index=False)

    pd.DataFrame({"constraint": CONSTRAINT_NAMES, "ratio": r["ratios"]}).to_csv(
        folder / "constraints.csv", index=False
    )
    pd.DataFrame(
        {
            "state": ["As built"] + list(CASE_NAMES),
            "available clearance above high water (m)": r["clearance_by_state"],
            "remaining margin above vessel plus buffer (m)": r["ship_margin_by_state"],
            "height envelope ratio": r["height_ratio_by_state"],
        }
    ).to_csv(folder / "clearance_states.csv", index=False)
    history_df = exp["search"]["history"] if "search" in exp else exp["history"]
    history_df.to_csv(folder / "convergence.csv", index=False)

    summary_payload = {
        "case_key": case_key,
        "scenario": scenario.to_dict(),
        "seed": exp["seed"],
        "requests": exp["requests"],
        "fea_calls": exp["fea_calls"],
        "seconds": exp["seconds"],
        "first_feasible_gen": exp["first_feasible_gen"],
        "start_mass_t": float(sr["mass"] / 1000.0),
        "start_violation": float(sr["violation"]),
        "first_feasible_mass_t": float(ff["mass"] / 1000.0) if ff is not None else None,
        "winner_mass_t": float(r["mass"] / 1000.0),
        "active_members": int(len(r["edges"])),
        "road_crown_m": float(r["road_crown_m"]),
        "max_grade_pct": float(100.0 * np.abs(r["grades"]).max()),
        "min_clearance_m": float(r["clearance_by_state"].min()),
        "min_ship_margin_m": float(r["ship_margin_by_state"].min()),
        "max_disp_mm": float(1000.0 * r["max_disp_by_case"].max()),
        "max_ratio": float(r["ratios"].max()),
        "economics": exp["economics"],
    }
    (folder / "summary.json").write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")
    return folder


def _enrich_scenario_for_export(scenario: SiteScenario, spec: BridgeSpec) -> dict[str, Any]:
    out = dict(scenario.to_dict())
    out["required_clearance"] = float(scenario.required_clearance)
    out["channel_roof"] = float(scenario.channel_roof)
    out["height_cap"] = [float(v) for v in scenario.height_cap(spec)]
    return out


def _serialize_analyzed_frame(
    gen: int,
    evals: int,
    res: dict[str, Any],
    design: dict[str, np.ndarray],
    scenario: SiteScenario,
    spec: BridgeSpec,
    topology: TrussTopology,
    econ_model: SustainabilityModel,
) -> dict[str, Any]:
    econ = compute_economics(float(res["mass"]), econ_model)
    if res["stable"]:
        xy = np.round(res["nodes"], 3)
        edges = res["edges"]
        diam_mm = (spec.outer[res["states"][res["active"]] - 1] * 1000.0).round(0).astype(int)
        util = np.round(np.maximum(res["stress_u"], res["buckle_u"]).max(axis=1), 3)
        constraints = [
            {"name": name, "ratio": float(r) if math.isfinite(float(r)) else None}
            for name, r in zip(CONSTRAINT_NAMES, res["ratios"])
        ]
        group_masses = {
            k: round(float(v), 1)
            for k, v in group_masses_tonnes(res, spec, topology).items()
        }
        min_clr = round(float(res["clearance_by_state"].min()), 2)
        ship_margin = round(float(res["ship_margin_by_state"].min()), 2)
        max_ratio = round(float(res["ratios"].max()), 3)
        max_disp = round(1000.0 * float(res["max_disp_by_case"].max()), 1)
        max_grade = round(100.0 * float(np.abs(res["grades"]).max()), 2)
    else:
        xy = np.round(geometry(design, scenario, spec), 3)
        active = res["active"]
        edges = topology.edges[active]
        diam_mm = (spec.outer[res["states"][active] - 1] * 1000.0).round(0).astype(int)
        util = np.zeros(len(edges), dtype=np.float64)
        constraints = [{"name": name, "ratio": None} for name in CONSTRAINT_NAMES]
        group_masses = {"chords": 0.0, "verticals": 0.0, "local_braces": 0.0, "long_braces": 0.0}
        min_clr = None
        ship_margin = None
        max_ratio = None
        max_disp = None
        max_grade = None

    return {
        "generation": int(gen),
        "evals": int(evals),
        "feasible": bool(res["feasible"]),
        "violation": float(res["violation"]) if math.isfinite(float(res["violation"])) else None,
        "violation_str": format_violation(float(res["violation"])),
        "mass_t": round(float(res["mass"] / 1000.0), 1),
        "cost_usd_m": round(float(econ["cost_usd_m"]), 2),
        "cost_idr_billion": round(float(econ["cost_idr_billion"]), 2),
        "co2_t": round(float(econ["co2_tonnes"]), 0),
        "active_members": int(len(edges)),
        "crown_m": round(float(res.get("road_crown_m", 0.0)), 2),
        "min_clearance_m": min_clr,
        "ship_margin_m": ship_margin,
        "max_ratio": max_ratio,
        "max_disp_mm": max_disp,
        "max_grade_pct": max_grade,
        "constraints": constraints,
        "group_masses_t": group_masses,
        "nodes": xy.tolist(),
        "edges": edges.tolist(),
        "diam_mm": diam_mm.tolist(),
        "util": util.tolist(),
        "deck": xy[: spec.n_deck].tolist(),
    }


def export_algorithm_showcase_artifacts(
    showcase: dict[str, Any],
    scenario: SiteScenario,
    spec: BridgeSpec,
    topology: TrussTopology,
    econ_model: SustainabilityModel,
    out_dir: str | Path,
) -> list[dict[str, Any]]:
    """Export per-algorithm chromosomes, CSVs, and GUI replay_bundle.json under benchmark_algorithms/."""
    from .benchmarks import ALGO_KEYS

    bench_root = Path(out_dir) / "benchmark_algorithms"
    bench_root.mkdir(parents=True, exist_ok=True)
    enriched_scenario = _enrich_scenario_for_export(scenario, spec)
    ordered_keys = [k for k in ALGO_KEYS if k in showcase]
    for k in showcase:
        if k not in ordered_keys:
            ordered_keys.append(k)

    manifest_entries: list[dict[str, Any]] = []
    seed_val = None
    bench_pop = None
    bench_budget = None

    for algo_key in ordered_keys:
        entry = showcase[algo_key]
        algo_label = entry["algorithm"]
        seed_val = int(entry["seed"])
        bench_pop = int(entry["bench_pop"])
        bench_budget = int(entry["bench_budget"])
        folder = bench_root / algo_key
        folder.mkdir(parents=True, exist_ok=True)

        start_design = entry["start_design"]
        winner_design = entry["winner_design"]
        sr = analyze_design(start_design, scenario, spec, topology)
        wr = analyze_design(winner_design, scenario, spec, topology)
        ff_gen = entry.get("first_feasible_gen")
        ff_eval = entry.get("first_feasible_eval")
        ff_res = None
        if ff_gen is not None:
            for snap_it, _, snap_d in entry["snapshots"]:
                if snap_it == ff_gen:
                    ff_res = analyze_design(snap_d, scenario, spec, topology)
                    break

        econ_summary = compute_savings_summary(sr, ff_res, wr, econ_model)
        (folder / "chromosome.json").write_text(json.dumps(design_to_dict(winner_design), indent=2), encoding="utf-8")
        (folder / "start_chromosome.json").write_text(json.dumps(design_to_dict(start_design), indent=2), encoding="utf-8")

        pd.DataFrame(wr["nodes"], columns=["x (m)", "y (m)"]).to_csv(folder / "nodes.csv", index_label="node")
        if wr["stable"]:
            pd.DataFrame(
                {
                    "candidate member": wr["member_ids"],
                    "node i": wr["edges"][:, 0],
                    "node j": wr["edges"][:, 1],
                    "section state": wr["states"][wr["active"]],
                    "length (m)": wr["length"],
                    "area (mm²)": wr["area"] * 1e6,
                    "stress ratio envelope": wr["stress_u"].max(axis=1),
                    "Euler ratio envelope": wr["buckle_u"].max(axis=1),
                }
            ).to_csv(folder / "members.csv", index=False)
            pd.DataFrame({"constraint": CONSTRAINT_NAMES, "ratio": wr["ratios"]}).to_csv(
                folder / "constraints.csv", index=False
            )
            pd.DataFrame(
                {
                    "state": ["As built"] + list(CASE_NAMES),
                    "available clearance above high water (m)": wr["clearance_by_state"],
                    "remaining margin above vessel plus buffer (m)": wr["ship_margin_by_state"],
                    "height envelope ratio": wr["height_ratio_by_state"],
                }
            ).to_csv(folder / "clearance_states.csv", index=False)

        hist_df: pd.DataFrame = entry["history_df"]
        hist_df.to_csv(folder / "convergence.csv", index=False)

        frames: list[dict[str, Any]] = []
        for snap_it, snap_ev, snap_design in entry["snapshots"]:
            snap_res = wr if snap_it == entry["bench_iters"] else analyze_design(snap_design, scenario, spec, topology)
            frames.append(
                _serialize_analyzed_frame(
                    gen=snap_it,
                    evals=snap_ev,
                    res=snap_res,
                    design=snap_design,
                    scenario=scenario,
                    spec=spec,
                    topology=topology,
                    econ_model=econ_model,
                )
            )

        winner_frame = frames[-1]
        start_frame = frames[0]
        convergence = [
            {
                "generation": int(row["generation"]),
                "requests": int(row["evals"]),
                "evals": int(row["evals"]),
                "violation": float(row["violation"]) if math.isfinite(float(row["violation"])) else None,
                "mass_t": float(row["mass_t"]) if math.isfinite(float(row["mass_t"])) else None,
                "best_feasible_mass_t": (
                    float(row["feasible_mass_t"])
                    if pd.notna(row["feasible_mass_t"]) and math.isfinite(float(row["feasible_mass_t"]))
                    else None
                ),
                "feasible": bool(row["feasible"]),
                "new_feasible_pct": (
                    float(row["new_feasible_pct"])
                    if "new_feasible_pct" in row and pd.notna(row["new_feasible_pct"])
                    else None
                ),
                "crown_m": float(row["crown_m"]) if "crown_m" in row and pd.notna(row["crown_m"]) else None,
            }
            for _, row in hist_df.iterrows()
        ]

        clearance_states = (
            [
                {
                    "state": st_name,
                    "clearance_m": float(clr),
                    "ship_margin_m": float(marg),
                    "height_ratio": float(hr),
                }
                for st_name, clr, marg, hr in zip(
                    ["As built"] + list(CASE_NAMES),
                    wr["clearance_by_state"],
                    wr["ship_margin_by_state"],
                    wr["height_ratio_by_state"],
                )
            ]
            if wr["stable"]
            else []
        )

        meta_entry = {
            "key": algo_key,
            "label": algo_label,
            "case_key": scenario.key,
            "seed": seed_val,
            "bench_pop": bench_pop,
            "bench_budget": bench_budget,
            "total_iterations": int(entry["bench_iters"]),
            "feasible": bool(wr["feasible"]),
            "final_mass_t": float(wr["mass"] / 1000.0),
            "final_violation": float(wr["violation"]) if math.isfinite(float(wr["violation"])) else None,
            "violation_str": format_violation(float(wr["violation"])),
            "first_feasible_gen": int(ff_gen) if ff_gen is not None else None,
            "first_feasible_eval": int(ff_eval) if ff_eval is not None else None,
            "crown_m": float(wr.get("road_crown_m", 0.0)),
            "min_clearance_m": float(wr["clearance_by_state"].min()) if wr["stable"] else None,
            "ship_margin_m": float(wr["ship_margin_by_state"].min()) if wr["stable"] else None,
            "max_ratio": float(wr["ratios"].max()) if wr["stable"] else None,
            "max_disp_mm": float(1000.0 * wr["max_disp_by_case"].max()) if wr["stable"] else None,
            "max_grade_pct": float(100.0 * np.abs(wr["grades"]).max()) if wr["stable"] else None,
            "cost_usd_m": float(econ_summary["winner"]["cost_usd_m"]),
            "cost_idr_billion": float(econ_summary["winner"]["cost_idr_billion"]),
            "co2_t": float(econ_summary["winner"]["co2_tonnes"]),
            "active_members": int(len(wr["edges"])),
            "seconds": float(entry["seconds"]),
        }
        manifest_entries.append(meta_entry)

        (folder / "summary.json").write_text(
            json.dumps(_sanitize_json({**meta_entry, "economics": econ_summary}), indent=2, allow_nan=False),
            encoding="utf-8",
        )

        replay_bundle = {
            "case_key": scenario.key,
            "algorithm_key": algo_key,
            "algorithm_label": algo_label,
            "seed": seed_val,
            "bench_pop": bench_pop,
            "bench_budget": bench_budget,
            "scenario": enriched_scenario,
            "spec": {
                "span": float(spec.span),
                "deck_thickness": float(spec.deck_thickness),
                "height_x": [float(v) for v in spec.height_x],
                "height_cap": enriched_scenario["height_cap"],
                "disp_limit_mm": float(spec.disp_limit * 1000.0),
            },
            "metrics": {
                "winner_mass (t)": meta_entry["final_mass_t"],
                "first_feasible_gen": meta_entry["first_feasible_gen"],
                "first_feasible_eval": meta_entry["first_feasible_eval"],
                "min_clearance (m)": meta_entry["min_clearance_m"],
                "ship_margin (m)": meta_entry["ship_margin_m"],
                "max_disp (mm)": meta_entry["max_disp_mm"],
                "max_grade (%)": meta_entry["max_grade_pct"],
                "saving_vs_ff (%)": econ_summary["pct_saved_vs_ff"],
            },
            "economics": econ_summary,
            "summary": meta_entry,
            "frames": frames,
            "convergence": convergence,
            "winner_constraints": winner_frame["constraints"],
            "start_constraints": start_frame["constraints"],
            "clearance_states": clearance_states,
            "group_masses_t": {
                "start": start_frame["group_masses_t"],
                "winner": winner_frame["group_masses_t"],
            },
        }
        (folder / "replay_bundle.json").write_text(
            json.dumps(_sanitize_json(replay_bundle), indent=2, allow_nan=False),
            encoding="utf-8",
        )

    bench_manifest = {
        "scenario_key": scenario.key,
        "seed": seed_val,
        "bench_pop": bench_pop,
        "bench_budget": bench_budget,
        "algorithms": manifest_entries,
    }
    (bench_root / "manifest.json").write_text(
        json.dumps(_sanitize_json(bench_manifest), indent=2, allow_nan=False),
        encoding="utf-8",
    )
    return manifest_entries


def export_master_artifacts(
    case_results: dict[str, dict[str, Any]],
    scenarios: dict[str, SiteScenario],
    flagship_multiseed: tuple[pd.DataFrame, dict[str, Any]] | None,
    bench_bundle: dict[str, Any] | None,
    spec: BridgeSpec,
    topology: TrussTopology,
    econ_model: SustainabilityModel,
    out_dir: str | Path,
    figure_paths: dict[str, Any],
    player_path: str | Path | None = None,
    algorithm_showcase_meta: list[dict[str, Any]] | None = None,
) -> Path:
    """Export master summary tables and the unified ppt_metrics_manifest.json."""
    root = Path(out_dir)
    root.mkdir(parents=True, exist_ok=True)
    spec.catalog_dataframe().to_csv(root / "section_catalog.csv", index=False)

    summary_rows = []
    for key, exp in case_results.items():
        sc = scenarios[key]
        r = exp["winner"]
        sr = exp["start_result"]
        ff = exp["first_feasible_result"]
        econ = exp["economics"]
        export_case_study_artifacts(key, exp, sc, spec, topology, root)
        summary_rows.append(
            {
                "case_key": key,
                "title": sc.title,
                "is_flagship": sc.is_flagship,
                "entry (m)": sc.entry,
                "exit (m)": sc.exit,
                "high_water (m)": sc.high_water,
                "required_clearance (m)": sc.required_clearance,
                "ceiling_offset (m)": sc.ceiling_offset,
                "feasible": bool(r["feasible"]),
                "gen0_mass (t)": sr["mass"] / 1000.0,
                "gen0_violation": sr["violation"],
                "first_feasible_gen": exp["first_feasible_gen"],
                "first_feasible_mass (t)": ff["mass"] / 1000.0 if ff is not None else float("nan"),
                "winner_mass (t)": r["mass"] / 1000.0,
                "saving_vs_ff (%)": econ["pct_saved_vs_ff"],
                "winner_cost_usd_m": econ["winner"]["cost_usd_m"],
                "cost_usd_m_saved": econ["cost_usd_m_saved_vs_ff"],
                "winner_co2_t": econ["winner"]["co2_tonnes"],
                "co2_t_avoided": econ["co2_tonnes_avoided_vs_ff"],
                "active_members": int(len(r["edges"])),
                "road_crown (m)": r["road_crown_m"],
                "max_grade (%)": 100.0 * float(np.abs(r["grades"]).max()),
                "min_clearance (m)": float(r["clearance_by_state"].min()),
                "ship_margin (m)": float(r["ship_margin_by_state"].min()),
                "max_disp (mm)": 1000.0 * float(r["max_disp_by_case"].max()),
                "max_ratio": float(r["ratios"].max()),
                "GA_requests": exp["requests"],
                "GA_unique_FEA": exp["fea_calls"],
                "GA_seconds": exp["seconds"],
            }
        )

    summary_df = pd.DataFrame(summary_rows)
    summary_df.to_csv(root / "case_studies_summary.csv", index=False)

    flagship_ms_summary: dict[str, Any] | None = None
    if flagship_multiseed is not None:
        ms_df, ms_sum = flagship_multiseed
        ms_df.to_csv(root / "flagship_multiseed_ga.csv", index=False)
        flagship_ms_summary = ms_sum

    bench_summary_records: list[dict[str, Any]] | None = None
    if bench_bundle is not None:
        bench_bundle["runs_df"].to_csv(root / "multiseed_benchmark_runs.csv", index=False)
        bench_bundle["summary_df"].to_csv(root / "multiseed_benchmark_summary.csv", index=False)
        bench_summary_records = bench_bundle["summary_df"].to_dict(orient="records")

    manifest = {
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "pandas": pd.__version__,
        },
        "spec": spec.to_dict(),
        "topology": {
            "nodes": topology.n_node,
            "candidate_members": topology.n_members,
            "scalar_genes": topology.gene_count,
        },
        "economics_model": econ_model.to_dict(),
        "case_studies": {
            key: {
                "scenario": scenarios[key].to_dict(),
                "metrics": summary_rows[idx],
                "economics": case_results[key]["economics"],
            }
            for idx, key in enumerate(case_results.keys())
        },
        "flagship_multiseed_ga": flagship_ms_summary,
        "multiseed_benchmark": bench_summary_records,
        "algorithm_showcase": algorithm_showcase_meta,
        "figures": figure_paths,
        "player_html": Path(player_path).as_posix() if player_path is not None else None,
    }
    manifest_path = root / "ppt_metrics_manifest.json"
    manifest_path.write_text(json.dumps(_sanitize_json(manifest), indent=2, allow_nan=False), encoding="utf-8")
    return manifest_path
