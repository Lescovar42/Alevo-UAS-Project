"""Read-only loader and frame enrichment for pre-computed bridge_evo artifacts."""

from __future__ import annotations

import json
import math
from pathlib import Path
import threading
from typing import Any

import numpy as np
import pandas as pd

from bridge_evo import (
    ALGO_KEYS,
    CASE_STUDIES,
    CONSTRAINT_NAMES,
    BridgeSpec,
    GARunConfig,
    SiteScenario,
    SustainabilityModel,
    analyze_design,
    build_topology,
    compute_economics,
    design_from_dict,
    group_masses_tonnes,
    normalize_algorithm_key,
)

DEFAULT_ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "artifacts"


def sanitize_json(obj: Any) -> Any:
    """Recursively convert NaN/Inf floats, NumPy scalars/arrays, and Paths to RFC-8259 JSON values."""
    if isinstance(obj, dict):
        return {str(k): sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_json(v) for v in obj]
    if isinstance(obj, Path):
        return obj.as_posix()
    if isinstance(obj, np.ndarray):
        return sanitize_json(obj.tolist())
    if isinstance(obj, np.generic):
        return sanitize_json(obj.item())
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def _finite_or_none(value: Any) -> float | None:
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _extract_showcase_data(player_path: Path) -> dict[str, Any]:
    """Extract embedded `const DATA = {...};` JSON from bridge_evo_showcase_player.html."""
    html = player_path.read_text(encoding="utf-8")
    marker = "const DATA ="
    pos = html.find(marker)
    if pos < 0:
        raise ValueError(f"Could not locate '{marker}' in {player_path}")
    idx = pos + len(marker)
    while idx < len(html) and html[idx].isspace():
        idx += 1
    data, _ = json.JSONDecoder().raw_decode(html, idx)
    if not isinstance(data, dict) or "cases" not in data:
        raise ValueError(f"Invalid DATA payload in {player_path}")
    return data


def _enrich_scenario_dict(
    scenario_dict: dict[str, Any],
    spec: BridgeSpec,
) -> dict[str, Any]:
    sc = SiteScenario.from_dict(scenario_dict)
    out = dict(scenario_dict)
    out["required_clearance"] = float(sc.required_clearance)
    out["channel_roof"] = float(sc.channel_roof)
    out["height_cap"] = [float(v) for v in sc.height_cap(spec)]
    return out


class ArtifactsRepository:
    """Thread-safe, read-only cache of pre-computed case study manifests and replay bundles."""

    def __init__(self, artifacts_dir: str | Path | None = None) -> None:
        self.artifacts_dir = Path(artifacts_dir) if artifacts_dir is not None else DEFAULT_ARTIFACTS_DIR
        self._lock = threading.Lock()
        self._manifest: dict[str, Any] | None = None
        self._cases_payload: dict[str, Any] | None = None
        self._showcase_cases: dict[str, dict[str, Any]] | None = None
        self._replay_cache: dict[str, dict[str, Any]] = {}
        self._algo_replay_cache: dict[str, dict[str, Any]] = {}

    def _load_manifest_and_showcase(self) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
        if self._manifest is not None and self._showcase_cases is not None:
            return self._manifest, self._showcase_cases

        manifest_path = self.artifacts_dir / "ppt_metrics_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        player_path = self.artifacts_dir / "bridge_evo_showcase_player.html"
        showcase = _extract_showcase_data(player_path)
        showcase_by_key = {c["key"]: c for c in showcase.get("cases", [])}

        self._manifest = manifest
        self._showcase_cases = showcase_by_key
        return manifest, showcase_by_key

    def list_case_keys(self) -> list[str]:
        with self._lock:
            manifest, _ = self._load_manifest_and_showcase()
            manifest_cases = manifest.get("case_studies", {})
            ordered = [k for k in CASE_STUDIES if k in manifest_cases]
            for k in manifest_cases:
                if k not in ordered:
                    ordered.append(k)
            return ordered

    def get_cases_payload(self) -> dict[str, Any]:
        with self._lock:
            if self._cases_payload is not None:
                return self._cases_payload

            manifest, _ = self._load_manifest_and_showcase()
            spec = BridgeSpec.from_dict(manifest["spec"])
            case_studies = manifest["case_studies"]
            ordered_keys = [k for k in CASE_STUDIES if k in case_studies]
            for k in case_studies:
                if k not in ordered_keys:
                    ordered_keys.append(k)

            cases_list: list[dict[str, Any]] = []
            for key in ordered_keys:
                entry = case_studies[key]
                cases_list.append(
                    {
                        "key": key,
                        "scenario": _enrich_scenario_dict(entry["scenario"], spec),
                        "metrics": entry["metrics"],
                        "economics": entry["economics"],
                    }
                )

            bench_manifest_path = self.artifacts_dir / "benchmark_algorithms" / "manifest.json"
            if bench_manifest_path.is_file():
                bench_manifest = json.loads(bench_manifest_path.read_text(encoding="utf-8"))
                algo_entries = bench_manifest.get("algorithms", [])
            else:
                algo_entries = manifest.get("algorithm_showcase") or []
            algo_by_key = {a["key"]: a for a in algo_entries if isinstance(a, dict) and "key" in a}
            algorithms_list = [algo_by_key[k] for k in ALGO_KEYS if k in algo_by_key]
            for k, entry in algo_by_key.items():
                if k not in ALGO_KEYS:
                    algorithms_list.append(entry)

            payload = sanitize_json(
                {
                    "spec": manifest["spec"],
                    "economics_model": manifest["economics_model"],
                    "default_ga_config": GARunConfig().to_dict(),
                    "constraint_names": list(CONSTRAINT_NAMES),
                    "flagship_multiseed_ga": manifest.get("flagship_multiseed_ga"),
                    "multiseed_benchmark": manifest.get("multiseed_benchmark"),
                    "algorithms": algorithms_list,
                    "cases": cases_list,
                }
            )
            self._cases_payload = payload
            return payload

    def list_algorithm_keys(self) -> list[str]:
        with self._lock:
            bench_dir = self.artifacts_dir / "benchmark_algorithms"
            return [k for k in ALGO_KEYS if (bench_dir / k / "replay_bundle.json").is_file()]

    def get_algorithm_replay_bundle(self, algo_key: str) -> dict[str, Any] | None:
        try:
            canonical = normalize_algorithm_key(algo_key)
        except ValueError:
            return None
        with self._lock:
            if canonical in self._algo_replay_cache:
                return self._algo_replay_cache[canonical]
            bundle_path = self.artifacts_dir / "benchmark_algorithms" / canonical / "replay_bundle.json"
            if not bundle_path.is_file():
                return None
            bundle = sanitize_json(json.loads(bundle_path.read_text(encoding="utf-8")))
            self._algo_replay_cache[canonical] = bundle
            return bundle

    def get_replay_bundle(self, case_key: str) -> dict[str, Any] | None:
        with self._lock:
            if case_key in self._replay_cache:
                return self._replay_cache[case_key]

            manifest, showcase_by_key = self._load_manifest_and_showcase()
            case_studies = manifest.get("case_studies", {})
            if case_key not in case_studies:
                return None

            case_entry = case_studies[case_key]
            case_dir = self.artifacts_dir / case_key
            spec = BridgeSpec.from_dict(manifest["spec"])
            econ_model = SustainabilityModel.from_dict(manifest["economics_model"])
            topology = build_topology(spec)
            scenario_obj = SiteScenario.from_dict(case_entry["scenario"])
            enriched_scenario = _enrich_scenario_dict(case_entry["scenario"], spec)

            summary = json.loads((case_dir / "summary.json").read_text(encoding="utf-8"))
            conv_df = pd.read_csv(case_dir / "convergence.csv")
            cons_df = pd.read_csv(case_dir / "constraints.csv")
            clr_df = pd.read_csv(case_dir / "clearance_states.csv")
            start_chrom = json.loads((case_dir / "start_chromosome.json").read_text(encoding="utf-8"))
            winner_chrom = json.loads((case_dir / "chromosome.json").read_text(encoding="utf-8"))

            start_res = analyze_design(design_from_dict(start_chrom), scenario_obj, spec, topology)
            winner_res = analyze_design(design_from_dict(winner_chrom), scenario_obj, spec, topology)

            if start_res["stable"]:
                start_constraints = [
                    {"name": name, "ratio": _finite_or_none(r)}
                    for name, r in zip(CONSTRAINT_NAMES, start_res["ratios"])
                ]
                start_group_masses = {
                    k: round(float(v), 1)
                    for k, v in group_masses_tonnes(start_res, spec, topology).items()
                }
            else:
                start_constraints = [{"name": name, "ratio": None} for name in CONSTRAINT_NAMES]
                start_group_masses = {"chords": 0.0, "verticals": 0.0, "local_braces": 0.0, "long_braces": 0.0}

            winner_constraints = [
                {"name": str(row["constraint"]), "ratio": _finite_or_none(row["ratio"])}
                for _, row in cons_df.iterrows()
            ]
            winner_group_masses = {
                k: round(float(v), 1)
                for k, v in group_masses_tonnes(winner_res, spec, topology).items()
            }

            convergence = []
            for _, row in conv_df.iterrows():
                convergence.append(
                    {
                        "generation": int(row["generation"]),
                        "requests": int(row["requests"]),
                        "fea_calls": int(row["FEA calls"]),
                        "violation": _finite_or_none(row["best violation"]),
                        "mass_t": _finite_or_none(row["best mass (t)"]),
                        "best_feasible_mass_t": _finite_or_none(row["best feasible mass (t)"]),
                        "feasible": bool(row["feasible"]),
                        "new_feasible_pct": _finite_or_none(row["new candidates feasible (%)"]),
                        "crown_m": _finite_or_none(row["road crown (m)"]),
                    }
                )

            clearance_states = []
            for _, row in clr_df.iterrows():
                clearance_states.append(
                    {
                        "state": str(row["state"]),
                        "clearance_m": _finite_or_none(row["available clearance above high water (m)"]),
                        "ship_margin_m": _finite_or_none(row["remaining margin above vessel plus buffer (m)"]),
                        "height_ratio": _finite_or_none(row["height envelope ratio"]),
                    }
                )

            raw_frames = showcase_by_key.get(case_key, {}).get("frames", [])
            frames: list[dict[str, Any]] = []
            for raw in raw_frames:
                frame = dict(raw)
                econ = compute_economics(float(frame["mass_t"]) * 1000.0, econ_model)
                frame["cost_idr_billion"] = round(float(econ["cost_idr_billion"]), 2)
                frames.append(frame)

            bundle = sanitize_json(
                {
                    "case_key": case_key,
                    "scenario": enriched_scenario,
                    "spec": {
                        "span": float(spec.span),
                        "deck_thickness": float(spec.deck_thickness),
                        "height_x": [float(v) for v in spec.height_x],
                        "height_cap": enriched_scenario["height_cap"],
                        "disp_limit_mm": float(spec.disp_limit * 1000.0),
                    },
                    "metrics": case_entry["metrics"],
                    "economics": case_entry["economics"],
                    "summary": summary,
                    "frames": frames,
                    "convergence": convergence,
                    "winner_constraints": winner_constraints,
                    "start_constraints": start_constraints,
                    "clearance_states": clearance_states,
                    "group_masses_t": {
                        "start": start_group_masses,
                        "winner": winner_group_masses,
                    },
                }
            )
            self._replay_cache[case_key] = bundle
            return bundle
