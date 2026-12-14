"""Background GA execution manager, strict input validation, and SSE telemetry streaming."""

from __future__ import annotations

from collections import OrderedDict
import math
import threading
from typing import Any, Iterator
import uuid

import numpy as np

from bridge_evo import (
    ALGO_LABELS,
    CASE_STUDIES,
    CONSTRAINT_NAMES,
    MEMBER_KEYS,
    BridgeSpec,
    GARunConfig,
    SiteScenario,
    SustainabilityModel,
    analyze_design,
    build_topology,
    compute_economics,
    format_violation,
    geometry,
    group_masses_tonnes,
    normalize_algorithm_key,
    precheck,
    run_algorithm,
)

from .artifacts_loader import sanitize_json

EDITABLE_SCENARIO_KEYS: tuple[str, ...] = (
    "entry",
    "exit",
    "high_water",
    "ship_height",
    "ship_margin",
    "channel",
    "ceiling_offset",
    "road_crown_min",
)

EDITABLE_GA_KEYS: tuple[str, ...] = (
    "seed",
    "population",
    "generations",
    "crossover_rate",
    "tournament_k",
)

TOP_LEVEL_RUN_KEYS: frozenset[str] = frozenset({"case_key", "scenario", "ga_config", "algorithm"})
MAX_RETAINED_RUNS = 20


class ValidationError(Exception):
    """Raised when POST /api/runs payload fails schema, range, or precheck validation."""

    def __init__(
        self,
        message: str,
        status_code: int = 400,
        precheck_failures: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.precheck_failures = precheck_failures


class RunConflictError(Exception):
    """Raised when a concurrent live GA run is already active."""


def _finite_float(value: Any, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"Field '{field_name}' must be a finite number.")
    f = float(value)
    if not math.isfinite(f):
        raise ValidationError(f"Field '{field_name}' must be finite (NaN/Inf rejected).")
    return f


def _finite_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"Field '{field_name}' must be an integer.")
    return int(value)


def _finite_or_none(value: Any, decimals: int | None = None) -> float | None:
    if value is None:
        return None
    f = float(value)
    if not math.isfinite(f):
        return None
    return round(f, decimals) if decimals is not None else f


def _group_masses_from_nodes(
    nodes: np.ndarray,
    states: np.ndarray,
    spec: BridgeSpec,
    topology: Any,
) -> dict[str, float]:
    out: dict[str, float] = {}
    for key in MEMBER_KEYS:
        sl = topology.slices[key]
        st = states[sl]
        active = st > 0
        if not np.any(active):
            out[key] = 0.0
            continue
        ed = topology.edges[sl][active]
        sec = st[active] - 1
        lengths = np.linalg.norm(nodes[ed[:, 1]] - nodes[ed[:, 0]], axis=1)
        out[key] = round(float(np.sum(spec.rho * spec.areas[sec] * lengths) / 1000.0), 1)
    return out


def validate_run_request(
    payload: Any,
    spec: BridgeSpec | None = None,
) -> tuple[str, SiteScenario, GARunConfig]:
    """Validate POST /api/runs JSON payload and return (case_key, SiteScenario, GARunConfig)."""
    spec = spec or BridgeSpec()
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object.")

    unknown_top = set(payload.keys()) - TOP_LEVEL_RUN_KEYS
    if unknown_top:
        raise ValidationError(f"Unknown top-level field(s): {', '.join(sorted(unknown_top))}.")

    case_key = payload.get("case_key")
    if not isinstance(case_key, str) or not case_key.strip():
        raise ValidationError("Field 'case_key' must be a non-empty string.")
    if case_key not in CASE_STUDIES:
        raise ValidationError(f"Unknown case study '{case_key}'.", status_code=404)

    base_scenario = CASE_STUDIES[case_key]
    scenario_raw = payload.get("scenario")
    if scenario_raw is None:
        scenario_overrides: dict[str, Any] = {}
    elif not isinstance(scenario_raw, dict):
        raise ValidationError("Field 'scenario' must be a JSON object.")
    else:
        unknown_sc = set(scenario_raw.keys()) - set(EDITABLE_SCENARIO_KEYS)
        if unknown_sc:
            raise ValidationError(
                f"Non-editable or unknown scenario field(s): {', '.join(sorted(unknown_sc))}."
            )
        scenario_overrides = {}
        for key, val in scenario_raw.items():
            if key == "channel":
                if not isinstance(val, (list, tuple)) or len(val) != 2:
                    raise ValidationError("Field 'channel' must be a 2-element [start, end] array.")
                ch0 = _finite_float(val[0], "channel[0]")
                ch1 = _finite_float(val[1], "channel[1]")
                scenario_overrides["channel"] = (ch0, ch1)
            else:
                num = _finite_float(val, key)
                if key in ("ship_height", "ship_margin", "road_crown_min") and num < 0.0:
                    raise ValidationError(f"Field '{key}' must be >= 0.")
                scenario_overrides[key] = num

    scenario = SiteScenario.from_dict({**base_scenario.to_dict(), **scenario_overrides})

    ga_raw = payload.get("ga_config")
    if ga_raw is None:
        ga_overrides: dict[str, Any] = {}
    elif not isinstance(ga_raw, dict):
        raise ValidationError("Field 'ga_config' must be a JSON object.")
    else:
        unknown_ga = set(ga_raw.keys()) - set(EDITABLE_GA_KEYS)
        if unknown_ga:
            raise ValidationError(
                f"Unknown ga_config field(s): {', '.join(sorted(unknown_ga))}."
            )
        ga_overrides = {}
        for key, val in ga_raw.items():
            if key == "crossover_rate":
                ga_overrides[key] = _finite_float(val, key)
            else:
                ga_overrides[key] = _finite_int(val, key)

    ga_config = GARunConfig.from_dict({**GARunConfig().to_dict(), **ga_overrides})
    if ga_config.seed < 0:
        raise ValidationError("Field 'seed' must be >= 0.")
    if not (4 <= ga_config.population <= 256):
        raise ValidationError("Field 'population' must be in [4, 256].")
    if not (0 <= ga_config.generations <= 1000):
        raise ValidationError("Field 'generations' must be in [0, 1000].")
    if not (0.0 <= ga_config.crossover_rate <= 1.0):
        raise ValidationError("Field 'crossover_rate' must be in [0.0, 1.0].")
    if not (2 <= ga_config.tournament_k <= ga_config.population):
        raise ValidationError("Field 'tournament_k' must satisfy 2 <= tournament_k <= population.")

    failures = precheck(scenario, spec)
    if failures:
        raise ValidationError("; ".join(failures), status_code=400, precheck_failures=failures)

    return case_key, scenario, ga_config


def parse_run_request(
    payload: Any,
    spec: BridgeSpec | None = None,
) -> tuple[str, SiteScenario, GARunConfig, str]:
    """Validate POST /api/runs JSON payload and return (case_key, SiteScenario, GARunConfig, algorithm_key)."""
    case_key, scenario, ga_config = validate_run_request(payload, spec)
    raw_algo = payload.get("algorithm", "structured_ga")
    if raw_algo is None:
        raw_algo = "structured_ga"
    if not isinstance(raw_algo, str) or not raw_algo.strip():
        raise ValidationError("Field 'algorithm' must be a non-empty string.")
    try:
        algo_key = normalize_algorithm_key(raw_algo)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    return case_key, scenario, ga_config, algo_key


def _build_generation_event(
    run_id: str,
    ev: dict[str, Any],
    scenario: SiteScenario,
    spec: BridgeSpec,
    topology: Any,
    econ_model: SustainabilityModel,
) -> dict[str, Any]:
    res = analyze_design(ev["best_design"], scenario, spec, topology, keep_stiffness=False)
    econ = compute_economics(float(res["mass"]), econ_model)

    if res["stable"]:
        nodes = np.round(res["nodes"], 3)
        edges = res["edges"]
        diam_mm = (spec.outer[res["states"][res["active"]] - 1] * 1000.0).round(0).astype(int)
        util = np.round(np.maximum(res["stress_u"], res["buckle_u"]).max(axis=1), 3)
        deck = nodes[: spec.n_deck]
        constraints = [
            {"name": name, "ratio": _finite_or_none(r, 4)}
            for name, r in zip(CONSTRAINT_NAMES, res["ratios"])
        ]
        group_masses = {
            k: round(float(v), 1)
            for k, v in group_masses_tonnes(res, spec, topology).items()
        }
        max_ratio = _finite_or_none(res["ratios"].max(), 3)
        max_disp_mm = _finite_or_none(1000.0 * res["max_disp_by_case"].max(), 1)
        max_grade_pct = _finite_or_none(100.0 * np.abs(res["grades"]).max(), 2)
        min_clearance_m = _finite_or_none(res["clearance_by_state"].min(), 2)
        ship_margin_m = _finite_or_none(res["ship_margin_by_state"].min(), 2)
    else:
        nodes = np.round(geometry(ev["best_design"], scenario, spec), 3)
        edges = topology.edges[res["active"]]
        diam_mm = (spec.outer[res["states"][res["active"]] - 1] * 1000.0).round(0).astype(int)
        util = np.zeros(len(edges), dtype=np.float64)
        deck = nodes[: spec.n_deck]
        constraints = [{"name": name, "ratio": None} for name in CONSTRAINT_NAMES]
        group_masses = _group_masses_from_nodes(nodes, res["states"], spec, topology)
        max_ratio = None
        max_disp_mm = None
        max_grade_pct = None
        min_clearance_m = None
        ship_margin_m = None

    return sanitize_json(
        {
            "run_id": run_id,
            "algorithm": ev.get("algorithm_key", "structured_ga"),
            "algorithm_label": ev.get("algorithm_label", ALGO_LABELS.get("structured_ga", "Structured GA")),
            "generation": int(ev["generation"]),
            "total_generations": int(ev["total_generations"]),
            "requests": int(ev["requests"]),
            "fea_calls": int(ev["fea_calls"]),
            "elapsed_s": _finite_or_none(ev["elapsed_s"], 2),
            "feasible": bool(ev["feasible"]),
            "violation": _finite_or_none(ev["violation"]),
            "violation_str": format_violation(float(ev["violation"])),
            "mass_t": _finite_or_none(ev["best_mass_t"], 1),
            "best_feasible_mass_t": _finite_or_none(ev["best_feasible_mass_t"], 1),
            "cost_usd_m": _finite_or_none(econ["cost_usd_m"], 2),
            "cost_idr_billion": _finite_or_none(econ["cost_idr_billion"], 1),
            "co2_t": _finite_or_none(econ["co2_tonnes"], 0),
            "crown_m": _finite_or_none(ev["road_crown_m"], 2),
            "min_clearance_m": min_clearance_m,
            "ship_margin_m": ship_margin_m,
            "max_disp_mm": max_disp_mm,
            "max_grade_pct": max_grade_pct,
            "max_ratio": max_ratio,
            "active_members": int(len(edges)),
            "new_feasible_pct": _finite_or_none(ev["new_feasible_pct"], 2),
            "just_found_first_feasible": bool(ev["just_found_first_feasible"]),
            "first_feasible_gen": ev["first_feasible_gen"],
            "is_final": bool(ev["is_final"]),
            "constraints": constraints,
            "group_masses_t": group_masses,
            "frame": {
                "nodes": nodes.tolist(),
                "edges": edges.tolist(),
                "diam_mm": diam_mm.tolist(),
                "util": util.tolist(),
                "deck": deck.tolist(),
            },
        }
    )


class RunRecord:
    """Thread-safe state and buffered SSE event log for a single live GA execution."""

    def __init__(
        self,
        run_id: str,
        case_key: str,
        scenario: SiteScenario,
        ga_config: GARunConfig,
        algorithm: str = "structured_ga",
    ) -> None:
        self.run_id = run_id
        self.case_key = case_key
        self.scenario = scenario
        self.ga_config = ga_config
        self.algorithm = algorithm
        self.algorithm_label = ALGO_LABELS.get(algorithm, algorithm)
        self.cancel_event = threading.Event()
        self.cond = threading.Condition()
        self.status: str = "running"
        self.cancelled: bool = False
        self.finished: bool = False
        self.error: str | None = None
        self.events: list[dict[str, Any]] = []
        self.convergence_history: list[dict[str, Any]] = []
        self.latest_event: dict[str, Any] | None = None
        self.done_payload: dict[str, Any] | None = None
        self.thread: threading.Thread | None = None


def _parse_last_event_id(raw_value: str | None) -> int | None:
    if raw_value is None:
        return None
    text = raw_value.strip()
    if not text:
        return None
    try:
        parsed = int(text)
    except (ValueError, TypeError):
        return None
    if parsed < 0:
        return None
    return parsed


class RunManager:
    """Coordinates single active live GA run, clean cancellation, and SSE fan-out."""

    def __init__(
        self,
        spec: BridgeSpec | None = None,
        econ_model: SustainabilityModel | None = None,
    ) -> None:
        self.spec = spec or BridgeSpec()
        self.econ_model = econ_model or SustainabilityModel()
        self.topology = build_topology(self.spec)
        self._lock = threading.Lock()
        self._runs: OrderedDict[str, RunRecord] = OrderedDict()
        self._active_run_id: str | None = None

    def active_run_id(self) -> str | None:
        with self._lock:
            if self._active_run_id is None:
                return None
            rec = self._runs.get(self._active_run_id)
            if rec is None:
                self._active_run_id = None
                return None
            with rec.cond:
                if rec.finished:
                    self._active_run_id = None
                    return None
                return rec.run_id

    def start_run(self, payload: Any) -> dict[str, Any]:
        case_key, scenario, ga_config, algo_key = parse_run_request(payload, self.spec)

        with self._lock:
            active_rec = self._runs.get(self._active_run_id) if self._active_run_id else None
            if active_rec is not None:
                with active_rec.cond:
                    is_finished = active_rec.finished
                    active_status = active_rec.status
                    active_thread = active_rec.thread
                if not is_finished:
                    if active_status == "cancelling" and active_thread is not None:
                        self._lock.release()
                        try:
                            active_thread.join(timeout=2.0)
                        finally:
                            self._lock.acquire()
                        # Re-check active state after re-acquiring lock.
                        active_rec = (
                            self._runs.get(self._active_run_id)
                            if self._active_run_id
                            else None
                        )
                        if active_rec is not None:
                            with active_rec.cond:
                                still_running = not active_rec.finished
                            if still_running:
                                raise RunConflictError(
                                    f"Previous run '{active_rec.run_id}' is still shutting down."
                                )
                    else:
                        raise RunConflictError(
                            f"Run '{active_rec.run_id}' is already active."
                        )

            run_id = f"run_{uuid.uuid4().hex[:12]}"
            record = RunRecord(
                run_id=run_id,
                case_key=case_key,
                scenario=scenario,
                ga_config=ga_config,
                algorithm=algo_key,
            )

            # Evict oldest finished runs when exceeding retention cap.
            while len(self._runs) >= MAX_RETAINED_RUNS:
                evict_id = None
                for candidate_id, candidate_rec in self._runs.items():
                    if candidate_id == self._active_run_id:
                        continue
                    with candidate_rec.cond:
                        if candidate_rec.finished:
                            evict_id = candidate_id
                            break
                if evict_id is None:
                    break
                del self._runs[evict_id]

            self._runs[run_id] = record
            self._active_run_id = run_id

            worker = threading.Thread(
                target=self._run_worker,
                args=(record,),
                name=f"bridge-evo-{run_id}",
                daemon=True,
            )
            record.thread = worker
            worker.start()

        scenario_dict = dict(scenario.to_dict())
        scenario_dict["required_clearance"] = float(scenario.required_clearance)
        scenario_dict["channel_roof"] = float(scenario.channel_roof)
        scenario_dict["height_cap"] = [float(v) for v in scenario.height_cap(self.spec)]

        return sanitize_json(
            {
                "run_id": run_id,
                "status": "running",
                "case_key": case_key,
                "algorithm": record.algorithm,
                "algorithm_label": record.algorithm_label,
                "scenario": scenario_dict,
                "ga_config": ga_config.to_dict(),
                "stream_url": f"/api/runs/{run_id}/stream",
            }
        )

    def _run_worker(self, record: RunRecord) -> None:
        try:
            def on_gen(ev: dict[str, Any]) -> None:
                event_payload = _build_generation_event(
                    run_id=record.run_id,
                    ev=ev,
                    scenario=record.scenario,
                    spec=self.spec,
                    topology=self.topology,
                    econ_model=self.econ_model,
                )
                conv_row = {
                    "generation": event_payload["generation"],
                    "requests": event_payload["requests"],
                    "fea_calls": event_payload["fea_calls"],
                    "violation": event_payload["violation"],
                    "mass_t": event_payload["mass_t"],
                    "best_feasible_mass_t": event_payload["best_feasible_mass_t"],
                    "feasible": event_payload["feasible"],
                    "new_feasible_pct": event_payload["new_feasible_pct"],
                    "crown_m": event_payload["crown_m"],
                }
                with record.cond:
                    record.events.append(event_payload)
                    record.convergence_history.append(conv_row)
                    record.latest_event = event_payload
                    record.cond.notify_all()

            res = run_algorithm(
                record.algorithm,
                record.scenario,
                spec=self.spec,
                ga_config=record.ga_config,
                topology=self.topology,
                econ_model=self.econ_model,
                on_generation=on_gen,
                cancel_event=record.cancel_event,
                verbose=False,
                verify=True,
            )
            cancelled = bool(res.get("cancelled", False) or record.cancel_event.is_set())
            status = "cancelled" if cancelled else "completed"
            with record.cond:
                final_gen = record.latest_event["generation"] if record.latest_event else None
                record.status = status
                record.cancelled = cancelled
                record.done_payload = sanitize_json(
                    {
                        "run_id": record.run_id,
                        "algorithm": record.algorithm,
                        "algorithm_label": record.algorithm_label,
                        "status": status,
                        "cancelled": cancelled,
                        "final_generation": final_gen,
                        "seconds": _finite_or_none(res.get("seconds", 0.0), 3) or 0.0,
                        "economics": res.get("economics"),
                        "error": None,
                    }
                )
                record.finished = True
                record.cond.notify_all()
        except Exception as exc:
            with record.cond:
                final_gen = record.latest_event["generation"] if record.latest_event else None
                elapsed = (
                    float(record.latest_event["elapsed_s"])
                    if record.latest_event and record.latest_event.get("elapsed_s") is not None
                    else 0.0
                )
                record.status = "error"
                record.error = str(exc)
                record.done_payload = sanitize_json(
                    {
                        "run_id": record.run_id,
                        "status": "error",
                        "cancelled": bool(record.cancel_event.is_set()),
                        "final_generation": final_gen,
                        "seconds": elapsed,
                        "economics": None,
                        "error": str(exc),
                    }
                )
                record.finished = True
                record.cond.notify_all()
        finally:
            with record.cond:
                if not record.finished:
                    record.status = "error"
                    record.error = record.error or "Worker exited unexpectedly."
                    record.done_payload = sanitize_json(
                        {
                            "run_id": record.run_id,
                            "status": "error",
                            "cancelled": bool(record.cancel_event.is_set()),
                            "final_generation": (
                                record.latest_event["generation"]
                                if record.latest_event
                                else None
                            ),
                            "seconds": 0.0,
                            "economics": None,
                            "error": record.error,
                        }
                    )
                    record.finished = True
                record.cond.notify_all()
            with self._lock:
                if self._active_run_id == record.run_id:
                    self._active_run_id = None

    def get_run_record(self, run_id: str) -> RunRecord | None:
        with self._lock:
            return self._runs.get(run_id)

    def get_run_snapshot(self, run_id: str) -> dict[str, Any] | None:
        rec = self.get_run_record(run_id)
        if rec is None:
            return None
        with rec.cond:
            scenario_dict = dict(rec.scenario.to_dict())
            scenario_dict["required_clearance"] = float(rec.scenario.required_clearance)
            scenario_dict["channel_roof"] = float(rec.scenario.channel_roof)
            scenario_dict["height_cap"] = [float(v) for v in rec.scenario.height_cap(self.spec)]
            return sanitize_json(
                {
                    "run_id": rec.run_id,
                    "case_key": rec.case_key,
                    "algorithm": rec.algorithm,
                    "algorithm_label": rec.algorithm_label,
                    "status": rec.status,
                    "cancelled": rec.cancelled,
                    "finished": rec.finished,
                    "scenario": scenario_dict,
                    "ga_config": rec.ga_config.to_dict(),
                    "latest_event": rec.latest_event,
                    "convergence_history": list(rec.convergence_history),
                    "done_payload": rec.done_payload,
                    "error": rec.error,
                }
            )

    def cancel_run(self, run_id: str) -> dict[str, Any] | None:
        rec = self.get_run_record(run_id)
        if rec is None:
            return None
        rec.cancel_event.set()
        with rec.cond:
            if not rec.finished and rec.status == "running":
                rec.status = "cancelling"
            return {
                "run_id": rec.run_id,
                "status": rec.status,
            }

    def iter_sse_chunks(
        self,
        run_id: str,
        last_event_id: str | None = None,
        keepalive_s: float = 15.0,
    ) -> Iterator[bytes] | None:
        rec = self.get_run_record(run_id)
        if rec is None:
            return None

        parsed_last_id = _parse_last_event_id(last_event_id)

        def _generate() -> Iterator[bytes]:
            cursor = 0
            with rec.cond:
                if parsed_last_id is not None:
                    while cursor < len(rec.events) and rec.events[cursor]["generation"] <= parsed_last_id:
                        cursor += 1

            while True:
                batch: list[dict[str, Any]] = []
                done_payload: dict[str, Any] | None = None
                send_keepalive = False

                with rec.cond:
                    if cursor < len(rec.events):
                        batch = rec.events[cursor:]
                        cursor = len(rec.events)
                    elif rec.finished:
                        done_payload = rec.done_payload
                    else:
                        notified = rec.cond.wait(timeout=keepalive_s)
                        if cursor < len(rec.events):
                            batch = rec.events[cursor:]
                            cursor = len(rec.events)
                        elif rec.finished:
                            done_payload = rec.done_payload
                        elif not notified:
                            send_keepalive = True

                for ev in batch:
                    ev_json = json_dumps_strict(ev)
                    msg = f"id: {ev['generation']}\nevent: generation\ndata: {ev_json}\n\n"
                    yield msg.encode("utf-8")

                if done_payload is not None:
                    done_json = json_dumps_strict(done_payload)
                    yield f"event: done\ndata: {done_json}\n\n".encode("utf-8")
                    return

                if send_keepalive:
                    yield b": keepalive\n\n"

        return _generate()

    def shutdown(self, timeout: float = 2.0) -> None:
        with self._lock:
            records = list(self._runs.values())
        for rec in records:
            rec.cancel_event.set()
            with rec.cond:
                rec.cond.notify_all()
        for rec in records:
            if rec.thread is not None and rec.thread.is_alive():
                rec.thread.join(timeout=timeout)


def json_dumps_strict(obj: Any) -> str:
    """Serialize sanitized JSON with allow_nan=False."""
    import json

    return json.dumps(sanitize_json(obj), allow_nan=False, separators=(",", ":"))
