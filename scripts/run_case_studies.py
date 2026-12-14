"""CLI pipeline to run all 3 Case Studies, multi-seed reliability, 5-algo benchmark, and export all artifacts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from time import perf_counter

import matplotlib

matplotlib.use("Agg")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bridge_evo import (  # noqa: E402
    CASE_STUDIES,
    BridgeSpec,
    GARunConfig,
    SustainabilityModel,
    analyze_design,
    build_topology,
    export_algorithm_showcase_artifacts,
    export_master_artifacts,
    plot_algorithm_bridges,
    run_ga,
    run_multiseed_benchmark,
    run_multiseed_ga,
    run_single_seed_benchmark,
    write_showcase_player,
)
from bridge_evo.plotting import (  # noqa: E402
    plot_before_after,
    plot_case_studies_comparison,
    plot_chromosome_and_road,
    plot_constraints_and_convergence,
    plot_evolution_strip,
    plot_gen0_preview,
    plot_multiseed_benchmark,
    plot_structural_response,
    plot_sustainability_impact,
    plot_water_ship_sensitivity,
)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Run BridgeEvo 3-case-study polish & benchmark suite.")
    p.add_argument("--quick", action="store_true", help="Fast smoke-test settings (pop=24, gen=30, 2 seeds).")
    p.add_argument("--population", type=int, default=64, help="GA population size (default: 64).")
    p.add_argument("--generations", type=int, default=250, help="GA generations (default: 250).")
    p.add_argument("--seed", type=int, default=2027, help="Primary random seed (default: 2027).")
    p.add_argument("--seeds", type=int, nargs="+", default=[2027, 2028, 2029, 2030, 2031], help="Seeds for multi-seed studies.")
    p.add_argument("--bench-pop", type=int, default=48, help="Benchmark population size (default: 48).")
    p.add_argument("--bench-budget", type=int, default=7680, help="Benchmark FEA budget per seed (default: 7680).")
    p.add_argument("--workers", type=int, default=None, help="Parallel worker count for multi-seed runs.")
    p.add_argument("--skip-benchmark", action="store_true", help="Skip 5-algorithm multi-seed benchmark.")
    p.add_argument("--skip-multiseed-ga", action="store_true", help="Skip flagship 5-seed GA reliability check.")
    p.add_argument(
        "--algorithms-only",
        action="store_true",
        help="Generate only the 5-algorithm showcase replay bundles & bridge comparison plot on flagship seed.",
    )
    p.add_argument("--out", type=str, default="artifacts", help="Output artifacts directory (default: artifacts).")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    t_total = perf_counter()

    if args.quick:
        pop, gens = 24, 30
        seeds = (2027, 2028)
        bench_pop, bench_budget = 24, 480
    else:
        pop, gens = args.population, args.generations
        seeds = tuple(args.seeds)
        bench_pop, bench_budget = args.bench_pop, args.bench_budget

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    spec = BridgeSpec()
    topology = build_topology(spec)
    econ_model = SustainabilityModel()
    ga_cfg = GARunConfig(seed=args.seed, population=pop, generations=gens)
    flagship_sc = CASE_STUDIES["pulau_laut_crossing"]

    if args.algorithms_only:
        print(
            f"=== BridgeEvo 5-Algorithm Showcase | seed={args.seed}, pop={bench_pop}, budget={bench_budget:,}, out={out_dir} ===",
            flush=True,
        )
        single = run_single_seed_benchmark(
            flagship_sc,
            spec=spec,
            seed=args.seed,
            bench_pop=bench_pop,
            bench_budget=bench_budget,
            capture_snapshots=True,
        )
        showcase = single["showcase"]
        analyzed_showcase = {
            k: {
                **entry,
                "winner_result": analyze_design(entry["winner_design"], flagship_sc, spec, topology),
            }
            for k, entry in showcase.items()
        }
        p_alg_bridges = out_dir / "algorithm_bridges_comparison.png"
        plot_algorithm_bridges(analyzed_showcase, flagship_sc, spec, save_path=p_alg_bridges)
        algo_meta = export_algorithm_showcase_artifacts(
            showcase=showcase,
            scenario=flagship_sc,
            spec=spec,
            topology=topology,
            econ_model=econ_model,
            out_dir=out_dir,
        )
        manifest_path = out_dir / "ppt_metrics_manifest.json"
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["algorithm_showcase"] = algo_meta
            manifest.setdefault("figures", {})["algorithm_bridges_comparison"] = str(p_alg_bridges.as_posix())
            manifest_path.write_text(json.dumps(manifest, indent=2, allow_nan=False), encoding="utf-8")
        print(f"Exported 5 algorithm replay bundles & {p_alg_bridges} in {perf_counter() - t_total:.1f} s.", flush=True)
        return

    print(f"=== BridgeEvo Suite | pop={pop}, gen={gens}, seed={args.seed}, out={out_dir} ===", flush=True)

    case_results = {}
    figure_paths: dict[str, dict[str, str] | str] = {"cases": {}}

    for key, scenario in CASE_STUDIES.items():
        print(f"\n--- Running Case Study: {scenario.title} ({key}) ---", flush=True)
        res = run_ga(
            scenario,
            spec=spec,
            ga_config=ga_cfg,
            topology=topology,
            econ_model=econ_model,
            verbose=True,
            verify=True,
        )
        assert not res["start_result"]["feasible"], f"{key}: Gen-0 start must be infeasible."
        assert res["winner"]["feasible"], f"{key}: GA did not reach a feasible design!"
        case_results[key] = res

        cdir = out_dir / key
        cdir.mkdir(parents=True, exist_ok=True)
        case_figs: dict[str, str] = {}

        p_gen0 = cdir / "gen0_neutral_init.png"
        plot_gen0_preview(res["init_results"], res["start_result"], scenario, spec, save_path=p_gen0)
        case_figs["gen0_neutral_init"] = str(p_gen0.as_posix())

        p_ba = cdir / "before_after.png"
        plot_before_after(
            res["start_result"],
            res["first_feasible_result"],
            res["winner"],
            res["first_feasible_gen"],
            gens,
            scenario,
            spec,
            topology,
            save_path=p_ba,
        )
        case_figs["before_after"] = str(p_ba.as_posix())

        p_sr = cdir / "structural_response.png"
        plot_structural_response(res["winner"], scenario, spec, save_path=p_sr)
        case_figs["structural_response"] = str(p_sr.as_posix())

        p_cc = cdir / "constraints_and_convergence.png"
        plot_constraints_and_convergence(res["winner"], res, scenario, spec, save_path=p_cc)
        case_figs["constraints_and_convergence"] = str(p_cc.as_posix())

        snaps_analyzed = [(g, analyze_design(d, scenario, spec, topology)) for g, d in res["snapshots"]]
        p_strip = cdir / "evolution_strip.png"
        plot_evolution_strip(snaps_analyzed, scenario, spec, save_path=p_strip)
        case_figs["evolution_strip"] = str(p_strip.as_posix())

        if scenario.is_flagship:
            p_heat = cdir / "chromosome_heatmap.png"
            p_road = cdir / "road_encoding.png"
            plot_chromosome_and_road(
                res["start_result"],
                res["winner"],
                scenario,
                spec,
                topology,
                save_heatmap_path=p_heat,
                save_road_path=p_road,
            )
            case_figs["chromosome_heatmap"] = str(p_heat.as_posix())
            case_figs["road_encoding"] = str(p_road.as_posix())

            p_sens = cdir / "water_ship_sensitivity.png"
            plot_water_ship_sensitivity(res["winner"], scenario, save_path=p_sens)
            case_figs["water_ship_sensitivity"] = str(p_sens.as_posix())

        figure_paths["cases"][key] = case_figs
        w = res["winner"]
        ec = res["economics"]
        print(
            f"  [DONE {key}] Start={res['start_result']['mass']/1000:,.1f} t (infeasible) -> "
            f"FF Gen {res['first_feasible_gen']} ({res['first_feasible_result']['mass']/1000:,.1f} t) -> "
            f"Winner={w['mass']/1000:,.1f} t (-{ec['pct_saved_vs_ff']:.1f}%, ${ec['winner']['cost_usd_m']:.2f}M, "
            f"{ec['winner']['co2_tonnes']:,.0f} tCO2e), crown=+{w['road_crown_m']:.2f} m, "
            f"clr={w['clearance_by_state'].min():.2f} m, max_ratio={w['ratios'].max():.4f}",
            flush=True,
        )

    flagship_sc = CASE_STUDIES["pulau_laut_crossing"]
    flagship_multiseed = None
    if not args.skip_multiseed_ga:
        print(f"\n--- Running Flagship Multi-Seed GA Reliability ({len(seeds)} seeds) ---", flush=True)
        ms_df, ms_sum = run_multiseed_ga(
            flagship_sc,
            spec=spec,
            seeds=seeds,
            population=pop,
            generations=gens,
            max_workers=args.workers,
        )
        flagship_multiseed = (ms_df, ms_sum)
        print(
            f"  Flagship Multi-Seed: {ms_sum['feasible_runs']}/{ms_sum['n_seeds']} feasible | "
            f"mean mass={ms_sum['mean_mass_t']:,.1f} +/- {ms_sum['std_mass_t']:,.1f} t | "
            f"mean FF gen={ms_sum['mean_ff_gen']:.1f}",
            flush=True,
        )

    bench_bundle = None
    algo_meta = None
    if not args.skip_benchmark:
        print(
            f"\n--- Running {len(seeds)}-Seed x 5-Algorithm Benchmark (pop={bench_pop}, budget={bench_budget:,}) ---",
            flush=True,
        )
        bench_bundle = run_multiseed_benchmark(
            flagship_sc,
            spec=spec,
            seeds=seeds,
            bench_pop=bench_pop,
            bench_budget=bench_budget,
            max_workers=args.workers,
        )
        p_bench = out_dir / "multiseed_algorithm_comparison.png"
        plot_multiseed_benchmark(bench_bundle, save_path=p_bench)
        figure_paths["multiseed_algorithm_comparison"] = str(p_bench.as_posix())

        showcase = bench_bundle.get("showcase")
        if showcase:
            analyzed_showcase = {
                k: {
                    **entry,
                    "winner_result": analyze_design(entry["winner_design"], flagship_sc, spec, topology),
                }
                for k, entry in showcase.items()
            }
            p_alg_bridges = out_dir / "algorithm_bridges_comparison.png"
            plot_algorithm_bridges(analyzed_showcase, flagship_sc, spec, save_path=p_alg_bridges)
            figure_paths["algorithm_bridges_comparison"] = str(p_alg_bridges.as_posix())
            algo_meta = export_algorithm_showcase_artifacts(
                showcase=showcase,
                scenario=flagship_sc,
                spec=spec,
                topology=topology,
                econ_model=econ_model,
                out_dir=out_dir,
            )

        report = bench_bundle["summary_df"].to_string(index=False)
        output_encoding = sys.stdout.encoding or "utf-8"
        print(report.encode(output_encoding, errors="backslashreplace").decode(output_encoding), flush=True)

    p_cmp = out_dir / "case_studies_comparison.png"
    plot_case_studies_comparison(case_results, CASE_STUDIES, spec, save_path=p_cmp)
    figure_paths["case_studies_comparison"] = str(p_cmp.as_posix())

    p_sust = out_dir / "sustainability_cost_impact.png"
    plot_sustainability_impact(case_results, CASE_STUDIES, econ_model, save_path=p_sust)
    figure_paths["sustainability_cost_impact"] = str(p_sust.as_posix())

    p_player = write_showcase_player(
        case_results,
        CASE_STUDIES,
        spec,
        topology,
        econ_model,
        save_path=out_dir / "bridge_evo_showcase_player.html",
    )

    manifest_path = export_master_artifacts(
        case_results=case_results,
        scenarios=CASE_STUDIES,
        flagship_multiseed=flagship_multiseed,
        bench_bundle=bench_bundle,
        spec=spec,
        topology=topology,
        econ_model=econ_model,
        out_dir=out_dir,
        figure_paths=figure_paths,
        player_path=p_player,
        algorithm_showcase_meta=algo_meta,
    )
    print(f"\nAll done in {perf_counter() - t_total:.1f} s. Manifest: {manifest_path.resolve()}", flush=True)


if __name__ == "__main__":
    main()
