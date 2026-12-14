## Proyek UAS Algoritma Evolusioner — BridgeEvo Studio

- **Nama:** Muhammad Farhan Abdul Azis
- **NIM:** `24060124140166`
- **Mata Kuliah:** Algoritma Evolusioner
- **Demo Video (YouTube):** https://youtu.be/Fr82_Il2U-w
- **Presentasi (PPTX):** `Muhammad_Farhan_Abdul_Azis_24060124140166_Presentasi-UAS-Alevo.pptx`

---

# BridgeEvo — 320 m Curved-Road Maritime Truss Bridge Optimization Suite

**BridgeEvo (`bridge_evo/`)** is a stateless, GUI-ready evolutionary structural optimization package and three-scenario engineering case study suite, built by polishing and modularizing the latest unbiased 320 m curved-road genetic algorithm prototype (legacy notebooks preserved under `archive/`).

---

## Architecture & Repository Layout

```text
outputs/
├── bridge_evo/                  # Stateless, GUI-ready optimization package
│   ├── config.py                # Frozen dataclasses: BridgeSpec, SiteScenario, GARunConfig, SustainabilityModel
│   ├── case_studies.py          # 3 curated Case Studies (EN technical + ID executive narratives)
│   ├── topology.py              # 99 nodes, 414 candidate tubular members, 543 mixed genes, honest repair()
│   ├── fea.py                   # Diagonally scaled Cholesky 4-case 2D linear truss FEA + verify_result()
│   ├── constraints.py           # Exact continuous-segment clearance, ceiling envelope, precheck(), 12 ratios
│   ├── economics.py             # Fabrication cost (USD/IDR), embodied CO2e, and violation formatting
│   ├── ga.py                    # Deb 3-tier rank(), iter_ga() streaming generator, run_ga(), run_multiseed_ga()
│   ├── benchmarks.py            # All 5 algorithms (iter_algorithm / run_algorithm) & parallel 5-seed benchmark
│   ├── plotting.py              # Presentation-grade 300-DPI PNG figures (incl. 5-algo bridge gallery)
│   ├── player.py                # Self-contained HTML5 Canvas evolution showcase player
│   └── export.py                # Strict JSON manifest + per-case & per-algorithm CSV/JSON/replay exports
├── scripts/
│   ├── run_case_studies.py      # Full CLI runner (3 case studies, 5-seed reliability, 5-algo benchmark)
│   └── build_notebook.py        # Builds & executes bridge_evo_case_study.ipynb + .html
├── tests/
│   └── test_bridge_evo.py       # Unit & physics verification suite
├── artifacts/                   # Verified 300-DPI PNGs, CSVs, HTML5 player, ppt_metrics_manifest.json
├── archive/                     # Earlier prototypes & legacy curved-road notebooks (01..04)
├── bridge_evo_case_study.ipynb  # Master executed Jupyter notebook (0 errors)
└── bridge_evo_case_study.html   # Synced HTML notebook preview
```

---

## Three Case Studies (`POP = 64`, `GEN = 250`, `SEED = 2027`)

All three scenarios use a horizontal airspace ceiling. The baseline extends the original `+96 m` midspan limit over the whole bridge. The existing site offsets give ceilings of `+96 m`, `+100 m`, and `+84 m` respectively.

Each run starts with a population of randomly varied box-like trusses. The Gen 0 replay shows the highest-ranked initial candidate. Variations in chord depth, node position, and road curvature explain its irregular outline. The final designs meet all 12 constraints and pass FEA equilibrium, virtual work, and stiffness eigenvalue checks.

| Case Study | Banks (`Entry -> Exit`) | Channel Roof | Gen 0 Start (Infeasible) | First Feasible | Final Winner (Gen 250) | Mass Saving vs FF | Est. Steel Cost (`\$3,500/t`) | Embodied Carbon (`1.85 tCO2e/t`) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Selat Laut Maritime Crossing** *(Pulau Laut Corridor Prototype, Flagship)* | `30 -> 30 m` | `+25.0 m` | `4,907.1 t` (`V=14.35`) | Gen `57` (`6,813.0 t`) | **`2,329.3 t`** (`279` members, crown `+5.97 m`, clr `23.47 m`) | **-65.8%** | **\$8.15M** (`-Rp 251B` saved) | **4,309 tCO2e** (`-8,295 tCO2e` avoided) |
| **Asymmetric Cliff-to-Port Crossing** | `32 -> 40 m` | `+29.0 m` | `4,909.6 t` (`V=13.37`) | Gen `57` (`6,164.9 t`) | **`2,180.0 t`** (`276` members, crown `+3.58 m`, clr `27.77 m`) | **-64.6%** | **\$7.63M** (`-Rp 223B` saved) | **4,033 tCO2e** (`-7,372 tCO2e` avoided) |
| **Tight-Airspace & Storm-Surge Estuary** | `30 -> 30 m` | `+26.5 m` (flat ceiling `+84 m` / `-12 m`) | `4,907.1 t` (`V=14.97`) | Gen `131` (`5,899.5 t`) | **`2,873.5 t`** (`284` members, crown `+5.64 m`, clr `23.07 m`) | **-51.3%** | **\$10.06M** (`-Rp 169B` saved) | **5,316 tCO2e** (`-5,598 tCO2e` avoided) |

- **Flagship 5-Seed Reliability (`2027–2031`):** **5/5 (100%)** feasible runs; mean winner mass **2,581.5 ± 339.7 t** (`min = 2,206.9 t`); mean first feasible generation **87.2**.
- **5-Seed × 5-Algorithm Equal-Budget Benchmark (`48` pop, `7,680` FEA evals/seed):**
  - **Structured GA:** **5/5 (100%)** feasible (`median FF eval = 4,608`, mean feasible mass `3,991.4 ± 708.2 t`).
  - **(1+λ)-ES:** `4/5 (80%)` feasible (`mean 3,314.8 ± 772.1 t`, `median FF eval = 4,560`, 1 seed infeasible at `V = 8.67e-5`).
  - **PSO:** `0/5 (0%)` feasible (`median V = 3.82`).
  - **DE/current-to-best/1:** `0/5 (0%)` feasible (`median V = 9.84`).
  - **Random Search:** `0/5 (0%)` feasible (`median V = 12.78`).

---

## Quick Start

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python scripts/run_case_studies.py
python scripts/build_notebook.py
```

Open [artifacts/bridge_evo_showcase_player.html](file:///d:/Codex/2026-11-13/make-a-quick-protoype-program-in/outputs/artifacts/bridge_evo_showcase_player.html) in any browser to scrub through all 3 Case Studies interactively.

---

## Interactive Web GUI (Step 2)

Launch the self-contained engineering dashboard (`bridge_evo_gui/`) locally with zero extra dependencies beyond `requirements.txt`:

```sh
python -m bridge_evo_gui --host 127.0.0.1 --port 8080
```

Or using the convenience wrapper script (add `--no-browser` to skip auto-opening the browser):

```sh
python scripts/run_web_gui.py --host 127.0.0.1 --port 8080
```

Then open `http://127.0.0.1:8080` in any modern desktop browser to:
- **Replay** all three curated case studies (`Selat Laut`, `Asymmetric Port-Cliff`, `Tight-Airspace & Surge`) against pre-computed `artifacts/` metrics, structural milestones, convergence history, and 12 constraint ratios.
- **Inspect All 5 Algorithms:** Open **Compare → Algorithms** to compare Seed-2027 final bridges side by side at a shared scale (`Structured GA`, `(1+λ)-ES`, `DE/current-to-best/1`, `PSO`, `Random Search`) and click **Inspect bridge** / **Open replay** to scrub any algorithm's 6 evolution milestones in 2D or 3D.
- **Run Live Optimizations (Any of 5 Algorithms):** Switch to **Live GA**, choose an algorithm (`Structured GA`, `(1+λ)-ES`, `DE/current-to-best/1`, `PSO`, or `Random Search`) under **Optimizer Configuration**, edit `SiteScenario` / `GARunConfig` parameters (validated via `precheck()`), stream real-time SSE telemetry, and cancel mid-flight (`Cancel Run`).
- **Switch Narrative Language (`EN` / `ID`)** between English and Indonesian executive narratives while keeping all technical controls, KPIs, and chart axes in English.

---

## Code Integration Hooks (All 5 Algorithms)

`bridge_evo` exposes stateless streaming & batch runners for all five algorithms (`structured_ga`, `es_1_plus_lambda`, `de_current_to_best`, `pso`, `random_search`):

```python
from bridge_evo import CASE_STUDIES, BridgeSpec, GARunConfig, iter_algorithm, run_algorithm

for event in iter_algorithm("pso", CASE_STUDIES["pulau_laut_crossing"], BridgeSpec(), GARunConfig()):
    # JSON-ready live telemetry: algorithm_key, generation, feasible, violation, best_mass_t,
    # best_cost_usd_m, best_co2_t, road_crown_m, min_clearance_m, max_ratio
    print(event["algorithm_label"], event["generation"], event["feasible"], event["best_mass_t"])

result = run_algorithm("de_current_to_best", CASE_STUDIES["pulau_laut_crossing"])
```

---

## Academic Disclaimer

Academic 2D prototype only. Real-world projects such as the planned Tanah Bumbu–Pulau Laut Strait Bridge use distinct structural systems (multi-span cable-stayed bridge, 350 m main span, 30 m KKJTJ clearance). Material unit rates (`\$3,500/t` fabricated steel, `1.85 tCO2e/t`), tubular catalog sections, loads, and site parameters are illustrative. Out-of-plane stability, local/system buckling, nonlinear geometry, vessel collision dynamics, connection detailing, and design-code certification are omitted.
