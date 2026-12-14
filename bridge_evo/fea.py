"""Stateless 2D linear-elastic pin-jointed truss FEA solver and physics verification."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import numpy as np
from scipy.linalg import cho_factor, cho_solve

from .config import BridgeSpec, SiteScenario
from .topology import TrussTopology, flattened_states, geometry


def linear_truss(
    nodes: np.ndarray,
    edges: np.ndarray,
    area: np.ndarray,
    inertia: np.ndarray,
    applied: np.ndarray,
    fixed: np.ndarray,
    spec: BridgeSpec | None = None,
    keep_stiffness: bool = False,
) -> dict[str, Any]:
    """Solve multiple static load cases using one diagonally scaled Cholesky factorization."""
    spec = spec or BridgeSpec()
    ndof = 2 * len(nodes)
    delta = nodes[edges[:, 1]] - nodes[edges[:, 0]]
    length = np.linalg.norm(delta, axis=1)
    if np.any(length < 1e-6) or not np.all(np.isfinite(length)):
        return {"stable": False, "reason": "invalid member lengths"}

    direction = delta / length[:, None]
    b = np.column_stack((-direction, direction))
    dofs = np.column_stack(
        (2 * edges[:, 0], 2 * edges[:, 0] + 1, 2 * edges[:, 1], 2 * edges[:, 1] + 1)
    )
    stiffness = spec.E * area / length
    ke = stiffness[:, None, None] * b[:, :, None] * b[:, None, :]
    K = np.zeros((ndof, ndof), dtype=np.float64)
    np.add.at(K, (dofs[:, :, None], dofs[:, None, :]), ke)

    force = np.asarray(applied, dtype=np.float64).reshape(ndof, -1)
    free = np.setdiff1d(np.arange(ndof, dtype=np.int64), fixed)
    Kff = K[np.ix_(free, free)]

    diagonal = np.diag(Kff)
    if np.any(diagonal <= 0.0):
        return {"stable": False, "reason": "unrestrained degree of freedom"}
    scale = 1.0 / np.sqrt(diagonal)
    scaled = scale[:, None] * Kff * scale[None, :]
    try:
        factor = cho_factor(scaled, lower=True, check_finite=True)
        if np.min(np.diag(factor[0])) < 1e-6:
            return {"stable": False, "reason": "near-zero Cholesky pivot"}
        u = np.zeros_like(force)
        u[free] = scale[:, None] * cho_solve(factor, scale[:, None] * force[free], check_finite=True)
    except np.linalg.LinAlgError:
        return {"stable": False, "reason": "non-positive definite stiffness"}

    reactions = K @ u - force
    residual = np.linalg.norm(reactions[free], axis=0) / np.maximum(np.linalg.norm(force, axis=0), 1.0)
    if not np.all(np.isfinite(u)) or np.max(residual) > 1e-7:
        return {"stable": False, "reason": "equilibrium residual"}

    extension = np.einsum("mi,mic->mc", b, u[dofs])
    axial = stiffness[:, None] * extension
    result: dict[str, Any] = dict(
        stable=True,
        nodes=nodes,
        edges=edges,
        length=length,
        area=area,
        inertia=inertia,
        u=u,
        axial=axial,
        stress=axial / area[:, None],
        euler=(np.pi**2) * spec.E * inertia / (spec.ke * length) ** 2,
        force=force,
        reactions=reactions,
        residual=residual,
    )
    if keep_stiffness:
        result["Kff"] = Kff
    return result


def analyze_structure(
    design: dict[str, np.ndarray],
    scenario: SiteScenario,
    spec: BridgeSpec,
    topology: TrussTopology,
    keep_stiffness: bool = False,
) -> dict[str, Any]:
    """Assemble self-weight + 4-case loads and evaluate structural utilization ratios."""
    states = flattened_states(design)
    active = states > 0
    section = states[active] - 1
    nodes = geometry(design, scenario, spec)
    edges = topology.edges[active]
    lengths = np.linalg.norm(nodes[edges[:, 1]] - nodes[edges[:, 0]], axis=1)
    mass = spec.rho * spec.areas[section] * lengths
    weight = np.zeros(2 * topology.n_node, dtype=np.float64)
    for end in (0, 1):
        np.add.at(weight, 2 * edges[:, end] + 1, -mass * spec.gravity / 2.0)
    force = topology.external + weight[:, None]

    result = linear_truss(
        nodes,
        edges,
        spec.areas[section],
        spec.inertias[section],
        force,
        topology.fixed,
        spec=spec,
        keep_stiffness=keep_stiffness,
    )
    result.update(
        design=deepcopy(design),
        mass=float(mass.sum()),
        states=states,
        active=active,
        member_ids=np.flatnonzero(active),
    )
    if not result["stable"]:
        result.update(feasible=False, violation=float(np.inf))
        return result

    stress_u = np.abs(result["stress"]) / (spec.fy / spec.safety)
    buckle_u = np.maximum(-result["axial"], 0.0) / (result["euler"][:, None] / spec.safety)
    displacements = result["u"].reshape(topology.n_node, 2, -1)
    max_disp_by_case = np.linalg.norm(displacements, axis=1).max(axis=0)
    ratios_by_case = np.vstack((stress_u.max(axis=0), buckle_u.max(axis=0), max_disp_by_case / spec.disp_limit))
    ratios = ratios_by_case.max(axis=1)
    excess = np.maximum(ratios - 1.0, 0.0)
    result.update(
        stress_u=stress_u,
        buckle_u=buckle_u,
        ratios_by_case=ratios_by_case,
        ratios=ratios,
        max_disp_by_case=max_disp_by_case,
        feasible=bool(np.all(ratios <= 1.0 + 1e-9)),
        violation=float(excess @ excess),
    )
    return result


def verify_result(
    result: dict[str, Any],
    spec: BridgeSpec,
    topology: TrussTopology,
    eigen_check: bool = True,
) -> None:
    """Run independent physics sanity assertions (equilibrium, virtual work, supports, eigenvalues)."""
    assert result["stable"], f"Unstable structure: {result.get('reason')}"
    total = (result["force"] + result["reactions"]).reshape(len(result["nodes"]), 2, -1)
    force_scale = np.maximum(np.abs(result["force"]).sum(axis=0), 1.0)
    assert np.max(np.linalg.norm(total.sum(axis=0), axis=0) / force_scale) < 1e-8
    moment = np.sum(
        result["nodes"][:, 0, None] * total[:, 1] - result["nodes"][:, 1, None] * total[:, 0],
        axis=0,
    )
    assert np.max(np.abs(moment) / (force_scale * spec.span)) < 1e-8
    work = np.sum(result["force"] * result["u"], axis=0)
    member_work = np.sum(
        result["axial"] ** 2 * result["length"][:, None] / (spec.E * result["area"][:, None]),
        axis=0,
    )
    np.testing.assert_allclose(work, member_work, rtol=1e-7)
    np.testing.assert_allclose(result["u"][topology.fixed], 0.0, atol=1e-12)
    if eigen_check and "Kff" in result:
        assert np.linalg.eigvalsh(result["Kff"]).min() > 0.0
