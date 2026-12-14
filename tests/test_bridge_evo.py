"""Unit and physics verification tests for the bridge_evo package."""

from __future__ import annotations

import threading
import unittest

import numpy as np

from bridge_evo import (
    ALGO_KEYS,
    CASE_STUDIES,
    BridgeSpec,
    GARunConfig,
    SiteScenario,
    SustainabilityModel,
    analyze_design,
    build_topology,
    compute_economics,
    design_from_dict,
    design_to_dict,
    format_violation,
    geometry,
    iter_ga,
    linear_truss,
    midpoint_road_crown,
    neutral_box_design,
    normalize_algorithm_key,
    precheck,
    roof_ratio,
    run_algorithm,
    run_ga,
    run_single_seed_benchmark,
    window_bottom,
)


class TestBridgeEvo(unittest.TestCase):
    def setUp(self) -> None:
        self.spec = BridgeSpec()
        self.topology = build_topology(self.spec)

    def test_analytical_triangle_truss_and_linearity(self) -> None:
        L, P, A = 2.0, 10e3, 0.003
        tri_xy = np.array([[0.0, 0.0], [L, 0.0], [L / 2.0, np.sqrt(3.0) * L / 2.0]])
        tri_edges = np.array([[0, 1], [0, 2], [1, 2]])
        force = np.zeros((6, 2))
        force[5] = [-P, -2.0 * P]
        tri = linear_truss(
            tri_xy,
            tri_edges,
            np.full(3, A),
            np.full(3, 1e-5),
            force,
            np.array([0, 1, 3]),
            spec=self.spec,
        )
        self.assertTrue(tri["stable"])
        np.testing.assert_allclose(
            tri["axial"][:, 0],
            [P / (2.0 * np.sqrt(3.0)), -P / np.sqrt(3.0), -P / np.sqrt(3.0)],
            rtol=1e-10,
        )
        np.testing.assert_allclose(tri["u"][5, 0], -3.0 * P * L / (4.0 * self.spec.E * A), rtol=1e-10)
        np.testing.assert_allclose(tri["reactions"][[1, 3], 0], P / 2.0, rtol=1e-10)
        np.testing.assert_allclose(tri["u"][:, 1], 2.0 * tri["u"][:, 0], atol=1e-14)

    def test_mechanism_rejection(self) -> None:
        mech = linear_truss(
            np.array([[0.0, 0.0], [2.0, 0.0], [2.0, 2.0], [0.0, 2.0]]),
            np.array([[0, 1], [1, 2], [2, 3], [3, 0]]),
            np.full(4, 0.003),
            np.full(4, 1e-5),
            np.zeros((8, 2)),
            np.array([0, 1, 3]),
            spec=self.spec,
        )
        self.assertFalse(mech["stable"])

    def test_window_bottom_and_roof_valley(self) -> None:
        segment = np.array([[[0.0, 10.0], [10.0, 20.0]]])
        one_edge = np.array([[0, 1]])
        np.testing.assert_allclose(window_bottom(segment, one_edge, np.array([0.5]), (4.0, 6.0)), [[13.0]])
        np.testing.assert_allclose(
            window_bottom(segment - np.array([0.0, 2.0]), one_edge, np.array([0.5]), (4.0, 6.0)),
            [[11.0]],
        )
        vertical = np.array([[[5.0, 8.0], [5.0, 15.0]]])
        np.testing.assert_allclose(window_bottom(vertical, one_edge, np.array([0.5]), (4.0, 6.0)), [[7.5]])

        hx = np.array([0.0, 5.0, 10.0])
        hcap = np.array([30.0, 10.0, 30.0])
        np.testing.assert_allclose(
            roof_ratio(np.array([[[0.0, 15.0], [10.0, 15.0]]]), one_edge, np.array([0.0]), hx, hcap, 4.0),
            [1.5],
        )

    def test_precheck_accepts_all_case_studies_and_rejects_impossible(self) -> None:
        for key, sc in CASE_STUDIES.items():
            self.assertEqual(precheck(sc, self.spec), [], msg=f"Precheck failed for {key}")

        base = CASE_STUDIES["pulau_laut_crossing"]
        impossible = SiteScenario.from_dict({**base.to_dict(), "entry": 36.0, "exit": 62.0})
        rejection = precheck(impossible, self.spec)
        self.assertTrue(any("rise" in msg for msg in rejection))

    def test_default_height_envelope_is_horizontal_with_site_offsets(self) -> None:
        for scenario in CASE_STUDIES.values():
            with self.subTest(scenario=scenario.key):
                expected = np.full(len(self.spec.height_x), 96.0 + scenario.ceiling_offset)
                np.testing.assert_array_equal(scenario.height_cap(self.spec), expected)
                self.assertEqual(scenario.roof_slope(self.spec), 0.0)

    def test_all_case_studies_start_infeasible_and_preserve_endpoints(self) -> None:
        for key, sc in CASE_STUDIES.items():
            rng = np.random.default_rng(2027)
            design = neutral_box_design(rng, sc, self.spec, self.topology)
            xy = geometry(design, sc, self.spec)
            np.testing.assert_allclose(xy[[0, self.spec.panels], 1], [sc.entry, sc.exit], atol=1e-12)
            res = analyze_design(design, sc, self.spec, self.topology)
            self.assertTrue(res["stable"], msg=f"Gen-0 unstable for {key}")
            self.assertFalse(res["feasible"], msg=f"Gen-0 should start infeasible for {key}")

    def test_stateless_isolation(self) -> None:
        s1 = CASE_STUDIES["pulau_laut_crossing"]
        s2 = CASE_STUDIES["asymmetric_port_cliff"]
        s3 = CASE_STUDIES["airport_storm_surge"]
        d1 = neutral_box_design(np.random.default_rng(11), s1, self.spec, self.topology)
        d2 = neutral_box_design(np.random.default_rng(22), s2, self.spec, self.topology)
        d3 = neutral_box_design(np.random.default_rng(33), s3, self.spec, self.topology)

        r1_a = analyze_design(d1, s1, self.spec, self.topology)
        _ = analyze_design(d2, s2, self.spec, self.topology)
        _ = analyze_design(d3, s3, self.spec, self.topology)
        r1_b = analyze_design(d1, s1, self.spec, self.topology)

        self.assertEqual(r1_a["mass"], r1_b["mass"])
        self.assertEqual(r1_a["violation"], r1_b["violation"])
        np.testing.assert_allclose(r1_a["ratios"], r1_b["ratios"], rtol=0.0, atol=0.0)

    def test_midpoint_road_crown_asymmetric(self) -> None:
        sc = CASE_STUDIES["asymmetric_port_cliff"]
        d = neutral_box_design(np.random.default_rng(7), sc, self.spec, self.topology)
        d["deck_warp"] = np.array([3.5, 0.0, 0.0, 0.0, 0.0])
        crown = midpoint_road_crown(d, sc, self.spec)
        self.assertAlmostEqual(crown, 3.5, places=10)

    def test_streaming_iter_ga_callback_and_cancel(self) -> None:
        sc = CASE_STUDIES["pulau_laut_crossing"]
        cfg = GARunConfig(seed=2027, population=10, generations=6)
        events = list(iter_ga(sc, spec=self.spec, ga_config=cfg, topology=self.topology))
        self.assertEqual(len(events), 7)
        self.assertEqual(events[0]["generation"], 0)
        self.assertTrue(events[-1]["is_final"])

        cancel = threading.Event()
        seen_gens = []

        def on_gen(ev: dict) -> None:
            seen_gens.append(ev["generation"])
            if ev["generation"] >= 2:
                cancel.set()

        res = run_ga(
            sc,
            spec=self.spec,
            ga_config=cfg,
            topology=self.topology,
            on_generation=on_gen,
            cancel_event=cancel,
            verbose=False,
            verify=False,
        )
        self.assertTrue(res["cancelled"])
        self.assertEqual(seen_gens, [0, 1, 2])

    def test_serialization_and_economics_and_violation_format(self) -> None:
        spec_rt = BridgeSpec.from_dict(self.spec.to_dict())
        self.assertEqual(spec_rt, self.spec)
        sc = CASE_STUDIES["pulau_laut_crossing"]
        sc_rt = SiteScenario.from_dict(sc.to_dict())
        self.assertEqual(sc_rt, sc)

        d = neutral_box_design(np.random.default_rng(123), sc, self.spec, self.topology)
        d_rt = design_from_dict(design_to_dict(d))
        for k in d:
            np.testing.assert_array_equal(d[k], d_rt[k])

        econ = compute_economics(2_000_000.0, SustainabilityModel(steel_usd_per_tonne=3500.0, idr_per_usd=16000.0, co2_tonnes_per_steel_tonne=1.85))
        self.assertAlmostEqual(econ["mass_tonnes"], 2000.0)
        self.assertAlmostEqual(econ["cost_usd_m"], 7.0)
        self.assertAlmostEqual(econ["cost_idr_billion"], 112.0)
        self.assertAlmostEqual(econ["co2_tonnes"], 3700.0)

        self.assertEqual(format_violation(0.0), "0")
        self.assertEqual(format_violation(8.67e-5), "8.67e-05")
        self.assertEqual(format_violation(14.354), "14.35")

    def test_all_five_algorithms_run_and_cancel(self) -> None:
        sc = CASE_STUDIES["pulau_laut_crossing"]
        cfg = GARunConfig(seed=2027, population=8, generations=3)
        for key in ALGO_KEYS:
            with self.subTest(algorithm=key):
                self.assertEqual(normalize_algorithm_key(key), key)
                res = run_algorithm(
                    key,
                    sc,
                    spec=self.spec,
                    ga_config=cfg,
                    topology=self.topology,
                    verbose=False,
                    verify=False,
                )
                self.assertEqual(res["algorithm_key"], key)
                self.assertEqual(len(res["history"]), 4)
                self.assertTrue(len(res["snapshots"]) >= 2)
                self.assertTrue(np.isfinite(res["winner"]["mass"]))

        cancel = threading.Event()
        seen: list[int] = []

        def on_gen(ev: dict) -> None:
            seen.append(ev["generation"])
            if ev["generation"] >= 1:
                cancel.set()

        cancelled_res = run_algorithm(
            "pso",
            sc,
            spec=self.spec,
            ga_config=GARunConfig(seed=2027, population=8, generations=10),
            topology=self.topology,
            on_generation=on_gen,
            cancel_event=cancel,
            verbose=False,
            verify=False,
        )
        self.assertTrue(cancelled_res["cancelled"])
        self.assertEqual(seen, [0, 1])

    def test_benchmark_snapshot_capture_all_five(self) -> None:
        sc = CASE_STUDIES["pulau_laut_crossing"]
        out = run_single_seed_benchmark(
            sc,
            self.spec,
            seed=2027,
            bench_pop=8,
            bench_budget=24,
            capture_snapshots=True,
        )
        self.assertIn("showcase", out)
        self.assertEqual(set(out["showcase"].keys()), set(ALGO_KEYS))
        for key in ALGO_KEYS:
            entry = out["showcase"][key]
            self.assertGreaterEqual(len(entry["snapshots"]), 2)
            self.assertIn("chords", entry["winner_design"])
            self.assertIn("chords", entry["start_design"])


if __name__ == "__main__":
    unittest.main()
