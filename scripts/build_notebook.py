"""Build and execute the authoritative master notebook bridge_evo_case_study.ipynb."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import nbformat as nbf


ROOT = Path(__file__).resolve().parent.parent


def md(text: str) -> nbf.NotebookNode:
    return nbf.v4.new_markdown_cell(text.strip() + "\n")


def code(text: str) -> nbf.NotebookNode:
    return nbf.v4.new_code_cell(text.strip() + "\n")


def build_cells() -> list[nbf.NotebookNode]:
    cells: list[nbf.NotebookNode] = []

    cells.append(
        md(
            r"""
# BridgeEvo — Evolutionary Optimization of a 320 m Curved-Road Maritime Truss Bridge
### Case Study Suite, Unbiased Neutral-Start Discovery, Multi-Seed Benchmarking & Economic/Carbon Impact

This master notebook documents the polished **`bridge_evo`** optimization engine across three grounded site scenarios, featuring:
- **Modular Stateless Engine (`bridge_evo/`):** Zero mutable global state, ready for live streaming into an Interactive Web GUI (`iter_ga` / `run_ga`).
- **Neutral Starting Population (`Gen 0`):** The initial trusses have randomized chord depths, node positions, member sections and low-amplitude road curvature. The displayed frame is the highest-ranked initial candidate.
- **Three Case Studies:**
  1. **Selat Laut Maritime Crossing (*Pulau Laut Corridor Prototype*, Flagship):** 30 m → 30 m symmetric banks, 120 m shipping channel (`+25.0 m` clearance envelope).
  2. **Asymmetric Cliff-to-Port Crossing:** 32 m → 40 m uneven banks, taller 24 m + 2 m cargo clearance (`+29.0 m`).
  3. **Tight-Airspace & Storm-Surge Estuary:** `+1.5 m` climate storm surge (`HHWL +4.5 m`) and a horizontal airspace ceiling 12 m below the baseline.
- **Statistical Rigor & Business Case:** 5-seed flagship reliability check, 5-seed equal-budget comparison against 4 baselines (`(1+λ)-ES`, `DE/current-to-best/1`, `PSO`, `Random Search`), plus fabricated steel cost (USD / IDR) and embodied carbon ($\text{tCO}_2\text{e}$) savings.

> **Academic Prototype Disclaimer:** Model is a 2D linear-elastic pin-jointed truss plane under static load cases and simplified Euler buckling. Real-world projects such as the planned Tanah Bumbu–Pulau Laut Strait Bridge use distinct structural systems (multi-span cable-stayed, 350 m main span, 30 m KKJTJ clearance). No real-world bridge or marine-navigation certification is implied.
"""
        )
    )

    cells.append(
        md(
            r"""
## 0 · Executive Case Study Brief (Bilingual: English & Indonesian)

### English Executive Brief — Infrastructure & Optimization Problem
Long-span maritime crossings face a tight structural-geometric coupling: minimizing steel tonnage (cost and embodied $\text{CO}_2\text{e}$) while guaranteeing uninterrupted shipping clearance underneath and safe highway grades on top.
In the flagship **Selat Laut Maritime Crossing** (*Pulau Laut Corridor Prototype*), two +30 m coastal approaches must span **320 m** (32 panels × 10 m) without mid-channel piers over a **120 m** navigation lane (`x = 110–230 m`) requiring **22.0 m** clearance above **+3.0 m** high water (`+25.0 m` clearance roof). A flat 30 m deck with a minimum `6.0 m` lower truss soffit drops to `+24.0 m`, colliding with the shipping envelope. Therefore, the optimizer must **independently evolve** an upward curved roadway (`road crown >= 5.0 m`), an upper load-bearing arch, and lightweight tubular steel sizing across **543 mixed discrete+continuous genes** and **12 coupled constraints**.

---

### Ringkasan Eksekutif (Bahasa Indonesia) — Studi Kasus & Urgensi Masalah
Pembangunan jembatan bentang panjang melintasi alur pelayaran memerlukan kompromi ketat antara **efisiensi massa baja** (biaya material & emisi karbon konstruksi) dan **kendala geometris tapak**. Pada studi kasus utama **Jembatan Selat Laut (*Prototipe Koridor Pulau Laut*)**, bentang tunggal **320 m** menghubungkan jalan pendekatan elevasi **+30 m** tanpa pilar di tengah alur pelayaran (`x = 110–230 m`) yang mensyaratkan ruang bebas **22,0 m** di atas muka air tinggi **+3,0 m** (elevasi bebas minimum **+25,0 m**). Karena dek datar 30 m dengan kedalaman rangka bawah minimal 6 m menabrak batas kapal (`+24,0 m < +25,0 m`), **Algoritma Genetika** harus menemukan sendiri lengkung jalan ke atas (*road crown* $\ge 5{,}0\text{ m}$), profil busur atas, serta distribusi 10 ukuran penampang pipa baja secara otomatis dari kondisi awal kotak datar yang tidak layak (*infeasible*).
"""
        )
    )

    cells.append(
        md(
            """
## 1 · Setup, Specification & 10-Section Tubular Catalog
"""
        )
    )

    cells.append(
        code(
            """
from pathlib import Path
import json
import numpy as np
import pandas as pd
from IPython.display import display, Image, Markdown

import matplotlib
matplotlib.rcParams['figure.dpi'] = 120

from bridge_evo import (
    ALGO_KEYS,
    ALGO_LABELS,
    CASE_STUDIES,
    CONSTRAINT_NAMES,
    BridgeSpec,
    GARunConfig,
    SiteScenario,
    SustainabilityModel,
    analyze_design,
    build_topology,
    compute_economics,
    geometry,
    linear_truss,
    run_algorithm,
    neutral_box_design,
    precheck,
    roof_ratio,
    run_ga,
    window_bottom,
)
from bridge_evo.plotting import (
    plot_before_after,
    plot_chromosome_and_road,
    plot_constraints_and_convergence,
    plot_evolution_strip,
    plot_gen0_preview,
    plot_structural_response,
    plot_water_ship_sensitivity,
)

ARTIFACTS = Path('artifacts')
MANIFEST_PATH = ARTIFACTS / 'ppt_metrics_manifest.json'
spec = BridgeSpec()
topology = build_topology(spec)
econ_model = SustainabilityModel()

print(f"Span: {spec.span:.0f} m | Panels: {spec.panels} | Nodes: {topology.n_node} | Candidate members: {topology.n_members} | Genes: {topology.gene_count}")
display(spec.catalog_dataframe().round(4))
"""
        )
    )

    cells.append(
        md(
            """
## 2 · Physics & Geometry Verification Suite
Before running evolutionary search, we verify the stateless Cholesky FEA solver and continuous-segment geometry predicates on analytical benchmarks and extreme edge cases.
"""
        )
    )

    cells.append(
        code(
            """
# 1. Analytical 3-bar triangular truss & 2x multi-RHS linearity
L, P, A = 2.0, 10e3, 0.003
tri_xy = np.array([[0.0, 0.0], [L, 0.0], [L / 2.0, np.sqrt(3.0) * L / 2.0]])
tri_edges = np.array([[0, 1], [0, 2], [1, 2]])
force = np.zeros((6, 2))
force[5] = [-P, -2.0 * P]
tri = linear_truss(tri_xy, tri_edges, np.full(3, A), np.full(3, 1e-5), force, np.array([0, 1, 3]), spec=spec)
np.testing.assert_allclose(tri['axial'][:, 0], [P / (2.0 * np.sqrt(3.0)), -P / np.sqrt(3.0), -P / np.sqrt(3.0)], rtol=1e-10)
np.testing.assert_allclose(tri['u'][5, 0], -3.0 * P * L / (4.0 * spec.E * A), rtol=1e-10)
np.testing.assert_allclose(tri['u'][:, 1], 2.0 * tri['u'][:, 0], atol=1e-14)

# 2. Mechanism rejection
mech = linear_truss(
    np.array([[0.0, 0.0], [2.0, 0.0], [2.0, 2.0], [0.0, 2.0]]),
    np.array([[0, 1], [1, 2], [2, 3], [3, 0]]),
    np.full(4, A), np.full(4, 1e-5), np.zeros((8, 2)), np.array([0, 1, 3]), spec=spec
)
assert not mech['stable']

# 3. Continuous-segment clipping, tube radii, vertical members, ceiling valleys, & impossible approach precheck
seg = np.array([[[0.0, 10.0], [10.0, 20.0]]])
np.testing.assert_allclose(window_bottom(seg, np.array([[0, 1]]), np.array([0.5]), (4.0, 6.0)), [[13.0]])
np.testing.assert_allclose(
    roof_ratio(np.array([[[0.0, 15.0], [10.0, 15.0]]]), np.array([[0, 1]]), np.array([0.0]),
               np.array([0.0, 5.0, 10.0]), np.array([30.0, 10.0, 30.0]), 4.0),
    [1.5],
)
impossible = SiteScenario.from_dict({**CASE_STUDIES['pulau_laut_crossing'].to_dict(), 'entry': 36.0, 'exit': 62.0})
rej = precheck(impossible, spec)
assert any('rise' in r for r in rej)

for k, sc in CASE_STUDIES.items():
    assert precheck(sc, spec) == []
    d0 = neutral_box_design(np.random.default_rng(2027), sc, spec, topology)
    r0 = analyze_design(d0, sc, spec, topology)
    assert not r0['feasible'], f"{k} Gen-0 must start infeasible"

print("PASS: All FEA analytical, mechanism, segment-clipping, ceiling-valley, precheck, and Gen-0 infeasibility tests passed.")
"""
        )
    )

    cells.append(
        md(
            """
## 3 · Curated Three-Case-Study Matrix
"""
        )
    )

    cells.append(
        code(
            """
case_overview = pd.DataFrame([
    {
        'Key': sc.key,
        'Title': sc.title,
        'Role': 'Flagship' if sc.is_flagship else 'Comparative',
        'Entry -> Exit (m)': f"{sc.entry:.0f} -> {sc.exit:.0f}",
        'HHWL (m)': sc.high_water,
        'Req. Clearance (m)': sc.required_clearance,
        'Channel Roof (+m)': sc.channel_roof,
        'Airspace Ceiling (+m)': float(sc.height_cap(spec)[0]),
        'Min Crown (m)': sc.road_crown_min,
    }
    for sc in CASE_STUDIES.values()
])
display(case_overview)
"""
        )
    )

    cells.append(
        md(
            """
## 4 · Live Flagship Execution: Selat Laut Maritime Crossing (`SEED = 2027`)
We run the complete `Structured GA` live (`POPULATION = 64`, `GENERATIONS = 250`) from an unbiased neutral boxy start (`Gen 0`), verify all physics invariants on the winner, and inspect every milestone.
"""
        )
    )

    cells.append(
        code(
            """
flagship_sc = CASE_STUDIES['pulau_laut_crossing']
ga_cfg = GARunConfig(seed=2027, population=64, generations=250)
flagship_run = run_ga(
    flagship_sc,
    spec=spec,
    ga_config=ga_cfg,
    topology=topology,
    econ_model=econ_model,
    verbose=True,
    verify=True,
)
winner = flagship_run['winner']
start_res = flagship_run['start_result']
ff_res = flagship_run['first_feasible_result']
econ = flagship_run['economics']

print(
    f"\\nFlagship Summary: Start={start_res['mass']/1000:,.1f} t (V={start_res['violation']:.2f}) -> "
    f"First Feasible Gen {flagship_run['first_feasible_gen']} ({ff_res['mass']/1000:,.1f} t) -> "
    f"Winner={winner['mass']/1000:,.1f} t ({len(winner['edges'])} members, -{econ['pct_saved_vs_ff']:.2f}%)"
)
print(
    f"Economics & Carbon: Cost=${econ['winner']['cost_usd_m']:.2f}M (Rp {econ['winner']['cost_idr_billion']:.1f}B) | "
    f"CO2e={econ['winner']['co2_tonnes']:,.0f} t | Saved vs FF: ${econ['cost_usd_m_saved_vs_ff']:.2f}M & {econ['co2_tonnes_avoided_vs_ff']:,.0f} tCO2e"
)
"""
        )
    )

    cells.append(
        md(
            """
## 5 · Visual Walkthrough: Gen 0 Boxy Start → Final Evolved Structure & Engineering Response
"""
        )
    )

    cells.append(
        code(
            """
plot_gen0_preview(flagship_run['init_results'], start_res, flagship_sc, spec, show=True)
plot_before_after(
    start_res, ff_res, winner, flagship_run['first_feasible_gen'], ga_cfg.generations,
    flagship_sc, spec, topology, show=True
)
plot_structural_response(winner, flagship_sc, spec, show=True)
"""
        )
    )

    cells.append(
        md(
            """
## 6 · All 12 Constraint Ratios, Two-Phase Convergence, Chromosome & Sensitivity
"""
        )
    )

    cells.append(
        code(
            """
plot_constraints_and_convergence(winner, flagship_run, flagship_sc, spec, show=True)
plot_chromosome_and_road(start_res, winner, flagship_sc, spec, topology, show=True)
plot_water_ship_sensitivity(winner, flagship_sc, show=True)
snaps_analyzed = [(g, analyze_design(d, flagship_sc, spec, topology)) for g, d in flagship_run['snapshots']]
plot_evolution_strip(snaps_analyzed, flagship_sc, spec, show=True)
"""
        )
    )

    cells.append(
        md(
            """
## 7 · Three-Case-Study Comparison & Economic / Carbon Business Case
Below are the verified results across all three Case Studies (`Selat Laut Flagship`, `Asymmetric Cliff-to-Port`, and `Tight-Airspace & Storm-Surge Estuary`) exported by `scripts/run_case_studies.py`.
"""
        )
    )

    cells.append(
        code(
            """
summary_csv = ARTIFACTS / 'case_studies_summary.csv'
assert summary_csv.exists(), "Run `python scripts/run_case_studies.py` first to populate artifacts/."
display(pd.read_csv(summary_csv).round(3))

display(Image(filename=str(ARTIFACTS / 'case_studies_comparison.png')))
display(Image(filename=str(ARTIFACTS / 'sustainability_cost_impact.png')))
"""
        )
    )

    cells.append(
        md(
            """
## 8 · Multi-Seed Reliability & 5-Algorithm Equal-Budget Benchmark
To verify statistical consistency beyond a single lucky seed, we evaluate **5 independent seeds** (`2027–2031`) for both Flagship GA reliability (`POP = 64, GEN = 250`) and a head-to-head equal-budget benchmark (`48` pop, `7,680` FEA evals/seed) against `(1+λ)-ES`, `DE/current-to-best/1`, `PSO`, and `Random Search`.
"""
        )
    )

    cells.append(
        code(
            """
ms_ga_csv = ARTIFACTS / 'flagship_multiseed_ga.csv'
ms_bench_csv = ARTIFACTS / 'multiseed_benchmark_summary.csv'
algo_manifest_path = ARTIFACTS / 'benchmark_algorithms' / 'manifest.json'
print("=== Flagship 5-Seed GA Reliability ===")
display(pd.read_csv(ms_ga_csv).round(3))
print("=== 5-Seed x 5-Algorithm Equal-Budget Benchmark ===")
display(pd.read_csv(ms_bench_csv).round(5))

if algo_manifest_path.exists():
    print("=== Seed 2027 Equal-Budget Final Bridges (All 5 Algorithms) ===")
    algo_manifest = json.loads(algo_manifest_path.read_text(encoding='utf-8'))
    algo_df = pd.DataFrame(algo_manifest['algorithms'])[[
        'label', 'feasible', 'final_mass_t', 'violation_str', 'crown_m',
        'min_clearance_m', 'max_disp_mm', 'active_members', 'cost_usd_m', 'co2_t'
    ]]
    display(algo_df.round(3))

# Unified 5-algorithm code API demo (run any solver via `run_algorithm`)
pso_demo = run_algorithm('pso', flagship_sc, spec=spec, ga_config=GARunConfig(seed=2027, population=12, generations=4), verbose=False, verify=False)
print(f"Live `run_algorithm('pso', ...)` smoke check: mass={pso_demo['winner']['mass']/1000:,.1f} t, V={pso_demo['winner']['violation']:.3f}")

display(Image(filename=str(ARTIFACTS / 'multiseed_algorithm_comparison.png')))
if (ARTIFACTS / 'algorithm_bridges_comparison.png').exists():
    display(Image(filename=str(ARTIFACTS / 'algorithm_bridges_comparison.png')))
"""
        )
    )

    cells.append(
        md(
            """
## 9 · Executive Conclusions & Next Steps (English & Indonesian)

### Key Takeaways for Presentation & Demo Video
1. **Feasibility:** The three case-study replays show how the optimizer reaches designs that satisfy all 12 constraints. The independent flagship runs quantify how often it reaches a feasible design.
2. **Material, Cost & Carbon Impact:** Compare each case's final mass with its first feasible design to estimate steel, fabrication cost, and embodied carbon savings.
3. **Algorithm Benchmark:** Compare feasible runs first. Mass statistics summarize the runs that reached feasibility under the shared FEA evaluation budget.
4. **GUI & Presentation Readiness:** All core routines reside in the stateless `bridge_evo` package with streaming `iter_ga` hooks (`artifacts/ppt_metrics_manifest.json` + interactive `artifacts/bridge_evo_showcase_player.html`), ready for **Step 2 (Interactive Web GUI)**, **Step 3 (Demo Video)**, and **Step 4 (10–20 Page PPT)**.

---

### Kesimpulan Eksekutif (Bahasa Indonesia)
1. **Kelayakan:** Tiga replay menunjukkan proses pencarian desain yang memenuhi 12 batasan. Hasil beberapa seed Selat Laut menunjukkan seberapa sering metode mencapai desain layak.
2. **Dampak Biaya & Keberlanjutan:** Bandingkan massa akhir dengan solusi layak pertama untuk mengestimasi penghematan baja, biaya fabrikasi, dan emisi.
3. **Benchmark Algoritma:** Bandingkan dulu jumlah run yang layak. Statistik massa dihitung dari run yang mencapai kelayakan dengan anggaran evaluasi FEA yang sama.
4. **Kesiapan Tahap Berikutnya:** Arsitektur modular `bridge_evo/` siap diintegrasikan ke **Web GUI Interaktif (Tahap 2)**, perekaman **Demo Video (Tahap 3)**, dan penyusunan **Presentasi PPT 10–20 Halaman (Tahap 4)**.
"""
        )
    )

    return cells


def main() -> None:
    nb = nbf.v4.new_notebook()
    nb.metadata["kernelspec"] = {
        "display_name": "Python 3",
        "language": "python",
        "name": "python3",
    }
    nb["cells"] = build_cells()

    nb_path = ROOT / "bridge_evo_case_study.ipynb"
    nbf.write(nb, nb_path)
    print(f"Wrote {nb_path}", flush=True)

    print("Executing notebook via nbconvert...", flush=True)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "nbconvert",
            "--to",
            "notebook",
            "--execute",
            "--inplace",
            str(nb_path),
        ],
        cwd=str(ROOT),
        check=True,
    )

    executed = nbf.read(nb_path, as_version=4)
    errors = []
    for idx, cell in enumerate(executed.cells):
        if cell.cell_type == "code":
            for out in cell.get("outputs", []):
                if out.get("output_type") == "error":
                    errors.append((idx, out.get("ename"), out.get("evalue")))
    assert not errors, f"Notebook execution errors: {errors}"

    subprocess.run(
        [
            sys.executable,
            "-m",
            "nbconvert",
            "--to",
            "html",
            str(nb_path),
        ],
        cwd=str(ROOT),
        check=True,
    )
    print(f"Verified 0 errors and exported {nb_path.with_suffix('.html')}", flush=True)


if __name__ == "__main__":
    main()
