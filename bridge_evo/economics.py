"""Steel mass breakdown, cost & embodied carbon economics, and formatting helpers."""

from __future__ import annotations

from typing import Any

import numpy as np

from .config import MEMBER_KEYS, BridgeSpec, SustainabilityModel
from .topology import TrussTopology


def format_violation(v: float) -> str:
    """Format constraint violation cleanly without rounding tiny positive values to 0.00."""
    if not np.isfinite(v):
        return "inf"
    if v <= 0.0:
        return "0"
    if v < 0.01:
        return f"{v:.2e}"
    return f"{v:.2f}"


def group_masses_tonnes(
    result: dict[str, Any],
    spec: BridgeSpec,
    topology: TrussTopology,
) -> dict[str, float]:
    """Compute steel mass (tonnes) per structural member group."""
    out: dict[str, float] = {}
    states = result["states"]
    nodes = result["nodes"]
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
        out[key] = float(np.sum(spec.rho * spec.areas[sec] * lengths) / 1000.0)
    return out


def compute_economics(
    mass_kg: float,
    model: SustainabilityModel | None = None,
) -> dict[str, float]:
    """Convert total structural steel mass (kg) into cost (USD, IDR) and embodied CO2e."""
    model = model or SustainabilityModel()
    mass_t = float(mass_kg) / 1000.0
    cost_usd = mass_t * model.steel_usd_per_tonne
    cost_usd_m = cost_usd / 1e6
    cost_idr_billion = (cost_usd * model.idr_per_usd) / 1e9
    co2_t = mass_t * model.co2_tonnes_per_steel_tonne
    car_years = co2_t / model.car_co2_tonnes_per_year
    return {
        "mass_tonnes": mass_t,
        "cost_usd": cost_usd,
        "cost_usd_m": cost_usd_m,
        "cost_idr_billion": cost_idr_billion,
        "co2_tonnes": co2_t,
        "car_years_equiv": car_years,
    }


def compute_savings_summary(
    start_result: dict[str, Any],
    first_feasible_result: dict[str, Any] | None,
    winner_result: dict[str, Any],
    model: SustainabilityModel | None = None,
) -> dict[str, Any]:
    """Compute mass, fabrication cost, and CO2e savings from First Feasible to Final Winner."""
    model = model or SustainabilityModel()
    start_econ = compute_economics(start_result["mass"], model)
    winner_econ = compute_economics(winner_result["mass"], model)
    ff_econ = (
        compute_economics(first_feasible_result["mass"], model)
        if first_feasible_result is not None
        else None
    )

    if ff_econ is not None and ff_econ["mass_tonnes"] > 0.0:
        tonnes_saved = ff_econ["mass_tonnes"] - winner_econ["mass_tonnes"]
        pct_saved = 100.0 * (1.0 - winner_econ["mass_tonnes"] / ff_econ["mass_tonnes"])
        usd_saved = ff_econ["cost_usd"] - winner_econ["cost_usd"]
        idr_b_saved = ff_econ["cost_idr_billion"] - winner_econ["cost_idr_billion"]
        co2_avoided = ff_econ["co2_tonnes"] - winner_econ["co2_tonnes"]
        car_years_avoided = co2_avoided / model.car_co2_tonnes_per_year
    else:
        tonnes_saved = 0.0
        pct_saved = 0.0
        usd_saved = 0.0
        idr_b_saved = 0.0
        co2_avoided = 0.0
        car_years_avoided = 0.0

    return {
        "model": model.to_dict(),
        "start": start_econ,
        "first_feasible": ff_econ,
        "winner": winner_econ,
        "tonnes_saved_vs_ff": tonnes_saved,
        "pct_saved_vs_ff": pct_saved,
        "cost_usd_saved_vs_ff": usd_saved,
        "cost_usd_m_saved_vs_ff": usd_saved / 1e6,
        "cost_idr_billion_saved_vs_ff": idr_b_saved,
        "co2_tonnes_avoided_vs_ff": co2_avoided,
        "car_years_avoided_vs_ff": car_years_avoided,
    }
