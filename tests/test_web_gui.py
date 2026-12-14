"""API, SSE streaming, cancellation, and Playwright E2E tests for bridge_evo_gui."""

from __future__ import annotations

import contextlib
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from bridge_evo import ALGO_KEYS, CASE_STUDIES, CONSTRAINT_NAMES, BridgeSpec


ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "artifacts" / "ppt_metrics_manifest.json"
_DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _reject_non_finite(token: str) -> Any:
    raise ValueError(f"Non-finite JSON constant encountered: {token}")


def _loads_strict(text: str) -> Any:
    return json.loads(text, parse_constant=_reject_non_finite)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _http_request(
    url: str,
    *,
    method: str = "GET",
    payload: Any = None,
    raw_body: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 15.0,
) -> tuple[int, dict[str, str], str]:
    body: bytes | None = raw_body
    req_headers = dict(headers or {})
    if payload is not None:
        body = json.dumps(payload, allow_nan=False).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=body, headers=req_headers, method=method)
    try:
        with _DIRECT_OPENER.open(req, timeout=timeout) as resp:
            return int(resp.status), {k.lower(): v for k, v in resp.headers.items()}, resp.read().decode("utf-8")
    except urllib.error.HTTPError as err:
        try:
            return int(err.code), {k.lower(): v for k, v in err.headers.items()}, err.read().decode("utf-8")
        finally:
            err.close()


def _http_json(
    url: str,
    *,
    method: str = "GET",
    payload: Any = None,
    raw_body: bytes | None = None,
    timeout: float = 15.0,
) -> tuple[int, dict[str, str], Any]:
    status, hdrs, text = _http_request(
        url, method=method, payload=payload, raw_body=raw_body, timeout=timeout
    )
    return status, hdrs, _loads_strict(text) if text.strip() else None


def _read_sse_events(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: float = 45.0,
    on_event: Any = None,
) -> list[tuple[str, str | None, Any]]:
    req = urllib.request.Request(url, headers=dict(headers or {}), method="GET")
    events: list[tuple[str, str | None, Any]] = []
    with _DIRECT_OPENER.open(req, timeout=timeout) as resp:
        assert resp.status == 200
        ctype = (resp.headers.get("Content-Type") or "").lower()
        assert "text/event-stream" in ctype, f"Unexpected Content-Type: {ctype}"

        ev_name = "message"
        ev_id: str | None = None
        data_lines: list[str] = []

        while True:
            raw_line = resp.readline()
            if not raw_line:
                break
            line = raw_line.decode("utf-8").rstrip("\r\n")
            if line == "":
                if data_lines:
                    payload_text = "\n".join(data_lines)
                    parsed = _loads_strict(payload_text)
                    item = (ev_name, ev_id, parsed)
                    events.append(item)
                    if on_event is not None:
                        on_event(*item)
                    if ev_name == "done":
                        break
                ev_name = "message"
                ev_id = None
                data_lines = []
                continue
            if line.startswith(":"):
                continue
            if line.startswith("event:"):
                ev_name = line[6:].strip()
            elif line.startswith("id:"):
                ev_id = line[3:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].lstrip())
    return events


class _EphemeralGuiServer:
    """Context helper running bridge_evo_gui.create_server on an ephemeral port."""

    def __init__(self) -> None:
        from bridge_evo_gui import create_server

        self.server = create_server(host="127.0.0.1", port=0)
        self.port = int(self.server.server_address[1])
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self) -> "_EphemeralGuiServer":
        self.thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5.0)


def _launch_playwright_browser(pw: Any) -> Any:
    last_err: Exception | None = None
    for channel in ("msedge", "chrome"):
        try:
            return pw.chromium.launch(headless=True, channel=channel)
        except Exception as exc:  # pragma: no cover - fallback branch
            last_err = exc
    raise RuntimeError(f"Could not launch headless msedge or chrome via Playwright: {last_err}")


class TestWebGuiServerAndApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        cls.ctx = _EphemeralGuiServer()
        cls.ctx.__enter__()
        cls.base_url = cls.ctx.base_url

    @classmethod
    def tearDownClass(cls) -> None:
        cls.ctx.__exit__(None, None, None)

    def test_subprocess_launch_health_and_static_serving(self) -> None:
        port = _find_free_port()
        proc = subprocess.Popen(
            [sys.executable, "-m", "bridge_evo_gui", "--host", "127.0.0.1", "--port", str(port), "--no-browser"],
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            deadline = time.monotonic() + 8.0
            health = None
            while time.monotonic() < deadline:
                try:
                    status, _, body = _http_json(f"http://127.0.0.1:{port}/api/health", timeout=1.5)
                    if status == 200:
                        health = body
                        break
                except Exception:
                    time.sleep(0.1)
            self.assertIsNotNone(health, "Subprocess server did not become healthy in time")
            self.assertEqual(health["status"], "ok")
            self.assertEqual(health["package"], "bridge_evo_gui")
            self.assertEqual(set(health["cases"]), set(CASE_STUDIES.keys()))

            idx_status, idx_hdrs, idx_html = _http_request(f"http://127.0.0.1:{port}/")
            self.assertEqual(idx_status, 200)
            self.assertIn("text/html", idx_hdrs.get("content-type", ""))
            self.assertIn("BridgeEvo", idx_html)

            for asset in ("/static/styles.css", "/static/app.js"):
                st, _, txt = _http_request(f"http://127.0.0.1:{port}{asset}")
                self.assertEqual(st, 200, msg=f"Missing static asset {asset}")
                self.assertTrue(len(txt) > 100)

            for bad_path in ("/static/../server.py", "/static/%2e%2e/server.py"):
                st, _, _ = _http_request(f"http://127.0.0.1:{port}{bad_path}")
                self.assertEqual(st, 404, msg=f"Path traversal not rejected for {bad_path}")
        finally:
            proc.terminate()
            try:
                _, stderr_text = proc.communicate(timeout=5.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                _, stderr_text = proc.communicate(timeout=5.0)
        self.assertNotIn("Traceback", stderr_text)

    def test_cases_and_replay_parity_against_manifest(self) -> None:
        status, _, cases_payload = _http_json(f"{self.base_url}/api/cases")
        self.assertEqual(status, 200)
        self.assertEqual(cases_payload["constraint_names"], list(CONSTRAINT_NAMES))
        self.assertEqual(len(cases_payload["cases"]), 3)
        self.assertEqual(BridgeSpec.from_dict(cases_payload["spec"]), BridgeSpec())

        by_key = {c["scenario"]["key"]: c for c in cases_payload["cases"]}
        self.assertEqual(set(by_key.keys()), set(CASE_STUDIES.keys()))
        for key, sc in CASE_STUDIES.items():
            entry = by_key[key]["scenario"]
            self.assertEqual(entry["height_cap"], sc.height_cap(BridgeSpec()).tolist())
            self.assertEqual(entry["narrative_en"], sc.narrative_en)
            self.assertEqual(entry["narrative_id"], sc.narrative_id)
            self.assertEqual(entry["disclaimer_en"], sc.disclaimer_en)
            self.assertEqual(entry["disclaimer_id"], sc.disclaimer_id)

        for key, expected_case in self.manifest["case_studies"].items():
            exp_metrics = expected_case["metrics"]
            exp_econ = expected_case["economics"]
            st, _, replay = _http_json(f"{self.base_url}/api/cases/{key}/replay")
            self.assertEqual(st, 200, msg=f"Replay endpoint failed for {key}")
            self.assertEqual(len(replay["frames"]), 6)
            self.assertEqual(len(replay["convergence"]), 251)
            self.assertEqual(replay["scenario"]["height_cap"], by_key[key]["scenario"]["height_cap"])
            self.assertEqual([c["name"] for c in replay["winner_constraints"]], list(CONSTRAINT_NAMES))
            self.assertEqual([c["name"] for c in replay["start_constraints"]], list(CONSTRAINT_NAMES))
            self.assertEqual(len(replay["clearance_states"]), 5)
            self.assertIn("start", replay["group_masses_t"])
            self.assertIn("winner", replay["group_masses_t"])

            gen0 = replay["frames"][0]
            winner = replay["frames"][-1]
            self.assertEqual(gen0["generation"], 0)
            self.assertFalse(gen0["feasible"])
            self.assertAlmostEqual(gen0["mass_t"], exp_metrics["gen0_mass (t)"], delta=0.2)

            self.assertEqual(winner["generation"], 250)
            self.assertTrue(winner["feasible"])
            self.assertAlmostEqual(winner["mass_t"], exp_metrics["winner_mass (t)"], delta=0.2)
            self.assertAlmostEqual(winner["cost_usd_m"], exp_econ["winner"]["cost_usd_m"], delta=0.05)
            self.assertAlmostEqual(winner["cost_idr_billion"], exp_econ["winner"]["cost_idr_billion"], delta=0.5)
            self.assertAlmostEqual(winner["co2_t"], exp_econ["winner"]["co2_tonnes"], delta=2.0)
            self.assertEqual(winner["active_members"], exp_metrics["active_members"])
            self.assertAlmostEqual(winner["crown_m"], exp_metrics["road_crown (m)"], delta=0.02)
            self.assertAlmostEqual(winner["min_clearance_m"], exp_metrics["min_clearance (m)"], delta=0.02)
            self.assertAlmostEqual(winner["max_ratio"], exp_metrics["max_ratio"], delta=0.002)

        st_404, _, _ = _http_json(f"{self.base_url}/api/cases/unknown_bridge_case/replay")
        self.assertEqual(st_404, 404)

    def test_algorithm_replay_bundles_and_live_pso_run(self) -> None:
        st, _, cases_payload = _http_json(f"{self.base_url}/api/cases")
        self.assertEqual(st, 200)
        algos = cases_payload.get("algorithms") or []
        self.assertEqual([a["key"] for a in algos], list(ALGO_KEYS))

        for key in ALGO_KEYS:
            ast, _, bundle = _http_json(f"{self.base_url}/api/algorithms/{key}/replay")
            self.assertEqual(ast, 200, msg=f"Algorithm replay failed for {key}")
            self.assertEqual(bundle["algorithm_key"], key)
            self.assertGreaterEqual(len(bundle["frames"]), 2)
            self.assertEqual(len(bundle["frames"][-1]["constraints"]), 12)
            self.assertIn("nodes", bundle["frames"][-1])

        st_alg_404, _, _ = _http_json(f"{self.base_url}/api/algorithms/not_an_algo/replay")
        self.assertEqual(st_alg_404, 404)

        st_bad_alg, _, _ = _http_json(
            f"{self.base_url}/api/runs",
            method="POST",
            payload={"case_key": "pulau_laut_crossing", "algorithm": "not_an_algo"},
        )
        self.assertEqual(st_bad_alg, 400)

        st_pso, _, created = _http_json(
            f"{self.base_url}/api/runs",
            method="POST",
            payload={
                "case_key": "pulau_laut_crossing",
                "algorithm": "pso",
                "ga_config": {"seed": 2027, "population": 8, "generations": 3},
            },
        )
        self.assertEqual(st_pso, 201, msg=created)
        self.assertEqual(created["algorithm"], "pso")
        self.assertEqual(created["algorithm_label"], "PSO")
        events = _read_sse_events(f"{self.base_url}{created['stream_url']}", timeout=30.0)
        gen_events = [p for name, _, p in events if name == "generation"]
        done_events = [p for name, _, p in events if name == "done"]
        self.assertEqual(len(gen_events), 4)
        self.assertEqual(gen_events[-1]["algorithm"], "pso")
        self.assertEqual(done_events[0]["algorithm"], "pso")
        self.assertEqual(done_events[0]["status"], "completed")

    def test_post_runs_validation_and_precheck(self) -> None:
        bad_cases: list[tuple[str, Any, bytes | None, int]] = [
            ("malformed_json", None, b"{bad json", 400),
            ("non_object_json", [1, 2, 3], None, 400),
            ("missing_case_key", {"ga_config": {"population": 10}}, None, 400),
            ("unknown_case_key", {"case_key": "no_such_case"}, None, 404),
            ("unknown_top_field", {"case_key": "pulau_laut_crossing", "bogus": 1}, None, 400),
            ("unknown_scenario_field", {"case_key": "pulau_laut_crossing", "scenario": {"bogus": 1}}, None, 400),
            ("unknown_ga_field", {"case_key": "pulau_laut_crossing", "ga_config": {"bogus": 1}}, None, 400),
            ("bool_population", {"case_key": "pulau_laut_crossing", "ga_config": {"population": True}}, None, 400),
            ("bool_entry", {"case_key": "pulau_laut_crossing", "scenario": {"entry": False}}, None, 400),
            ("nan_raw_body", None, b'{"case_key":"pulau_laut_crossing","scenario":{"entry":NaN}}', 400),
            ("bad_population_bounds", {"case_key": "pulau_laut_crossing", "ga_config": {"population": 2}}, None, 400),
            ("bad_tournament_k", {"case_key": "pulau_laut_crossing", "ga_config": {"population": 8, "tournament_k": 10}}, None, 400),
            (
                "precheck_impossible_rise",
                {"case_key": "pulau_laut_crossing", "scenario": {"entry": 36.0, "exit": 62.0}},
                None,
                400,
            ),
        ]
        for label, payload, raw, expected_code in bad_cases:
            with self.subTest(label=label):
                st, _, body = _http_json(
                    f"{self.base_url}/api/runs",
                    method="POST",
                    payload=payload,
                    raw_body=raw,
                )
                self.assertEqual(st, expected_code, msg=f"Case {label} returned {st}: {body}")

    def test_live_ga_sse_streaming_and_cancel_and_rerun(self) -> None:
        create_payload = {
            "case_key": "pulau_laut_crossing",
            "scenario": {"high_water": 3.2, "road_crown_min": 5.2},
            "ga_config": {"seed": 2027, "population": 12, "generations": 10, "crossover_rate": 0.65, "tournament_k": 3},
        }
        st, _, created = _http_json(f"{self.base_url}/api/runs", method="POST", payload=create_payload)
        self.assertEqual(st, 201, msg=f"Run creation failed: {created}")
        run_id = created["run_id"]
        self.assertEqual(created["scenario"]["high_water"], 3.2)
        self.assertEqual(created["scenario"]["height_cap"], CASE_STUDIES["pulau_laut_crossing"].height_cap(BridgeSpec()).tolist())
        self.assertEqual(created["ga_config"]["generations"], 10)

        events = _read_sse_events(
            f"{self.base_url}{created['stream_url']}",
            headers={"Last-Event-ID": "not-an-integer"},
            timeout=45.0,
        )
        gen_events = [p for name, _, p in events if name == "generation"]
        done_events = [p for name, _, p in events if name == "done"]
        self.assertEqual([g["generation"] for g in gen_events], list(range(11)))
        self.assertEqual(len(done_events), 1)
        self.assertEqual(done_events[0]["status"], "completed")
        self.assertFalse(done_events[0]["cancelled"])
        self.assertTrue(gen_events[-1]["is_final"])
        self.assertEqual(len(gen_events[-1]["constraints"]), 12)
        self.assertIn("nodes", gen_events[-1]["frame"])

        snap_st, _, snap = _http_json(f"{self.base_url}/api/runs/{run_id}")
        self.assertEqual(snap_st, 200)
        self.assertEqual(snap["status"], "completed")

        long_payload = {
            "case_key": "asymmetric_port_cliff",
            "ga_config": {"seed": 2027, "population": 14, "generations": 60},
        }
        st2, _, created2 = _http_json(f"{self.base_url}/api/runs", method="POST", payload=long_payload)
        self.assertEqual(st2, 201)
        run_id_2 = created2["run_id"]
        cancel_sent = False

        def _cancel_after_gen2(ev_name: str, _ev_id: str | None, payload: dict[str, Any]) -> None:
            nonlocal cancel_sent
            if not cancel_sent and ev_name == "generation" and payload.get("generation", 0) >= 2:
                cancel_sent = True
                cst, _, cbody = _http_json(
                    f"{self.base_url}/api/runs/{run_id_2}/cancel", method="POST", payload={}
                )
                self.assertEqual(cst, 200, msg=f"Cancel failed: {cbody}")

        events2 = _read_sse_events(
            f"{self.base_url}{created2['stream_url']}",
            timeout=45.0,
            on_event=_cancel_after_gen2,
        )
        self.assertTrue(cancel_sent, "Did not reach generation 2 to trigger cancel")
        done2 = [p for name, _, p in events2 if name == "done"]
        self.assertEqual(len(done2), 1)
        self.assertTrue(done2[0]["cancelled"])
        self.assertEqual(done2[0]["status"], "cancelled")
        self.assertLess(done2[0]["final_generation"], 60)

        st3, _, created3 = _http_json(
            f"{self.base_url}/api/runs",
            method="POST",
            payload={"case_key": "airport_storm_surge", "ga_config": {"population": 8, "generations": 4}},
        )
        self.assertEqual(st3, 201, msg=f"Subsequent run after cancel failed: {created3}")
        events3 = _read_sse_events(f"{self.base_url}{created3['stream_url']}", timeout=30.0)
        done3 = [p for name, _, p in events3 if name == "done"]
        self.assertEqual(len(done3), 1)
        self.assertEqual(done3[0]["status"], "completed")
        self.assertFalse(done3[0]["cancelled"])

    def test_cancel_non_empty_body_and_oversized_body_regression(self) -> None:
        import httpx

        with httpx.Client(trust_env=False, timeout=15.0) as client:
            for i in range(3):
                resp = client.post(
                    f"{self.base_url}/api/runs",
                    json={"case_key": "pulau_laut_crossing", "ga_config": {"population": 12, "generations": 40}},
                )
                self.assertEqual(resp.status_code, 201, msg=resp.text)
                run_id = resp.json()["run_id"]

                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline:
                    snap = client.get(f"{self.base_url}/api/runs/{run_id}").json()
                    if snap.get("latest_event") is not None or snap.get("finished"):
                        break
                    time.sleep(0.05)

                cancel_resp = client.post(
                    f"{self.base_url}/api/runs/{run_id}/cancel",
                    json={"reason": "regression_test", "iteration": i},
                )
                self.assertEqual(cancel_resp.status_code, 200, msg=cancel_resp.text)
                self.assertIn(cancel_resp.json()["status"], ("cancelling", "cancelled", "completed"))

                deadline = time.monotonic() + 10.0
                final_snap = None
                while time.monotonic() < deadline:
                    final_snap = client.get(f"{self.base_url}/api/runs/{run_id}").json()
                    if final_snap.get("finished"):
                        break
                    time.sleep(0.05)
                self.assertIsNotNone(final_snap)
                self.assertTrue(final_snap["finished"])
                self.assertTrue(final_snap["cancelled"])
                self.assertEqual(final_snap["status"], "cancelled")

            oversized = client.post(
                f"{self.base_url}/api/runs/nonexistent_run/cancel",
                content=b"x" * (65 * 1024),
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(oversized.status_code, 400, msg=oversized.text)


class TestWebGuiPlaywrightE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from playwright.sync_api import sync_playwright

        cls.ctx = _EphemeralGuiServer()
        cls.ctx.__enter__()
        cls.base_url = cls.ctx.base_url
        cls.pw = sync_playwright().start()
        cls.browser = _launch_playwright_browser(cls.pw)

        shot_override = os.environ.get("BRIDGE_EVO_SCREENSHOT_DIR")
        if shot_override:
            cls.shot_dir = Path(shot_override)
            cls.shot_dir.mkdir(parents=True, exist_ok=True)
            cls._temp_dir = None
        else:
            cls._temp_dir = tempfile.TemporaryDirectory(prefix="bridge_evo_gui_shots_")
            cls.shot_dir = Path(cls._temp_dir.name)

    @classmethod
    def tearDownClass(cls) -> None:
        with contextlib.suppress(Exception):
            cls.browser.close()
        with contextlib.suppress(Exception):
            cls.pw.stop()
        cls.ctx.__exit__(None, None, None)
        if cls._temp_dir is not None:
            cls._temp_dir.cleanup()

    def _audit_layout_and_visuals(self, page: Any, tag: str) -> None:
        audit = page.evaluate(
            r"""() => {
                const doc = document.documentElement;
                const overflowX = doc.scrollWidth > doc.clientWidth + 1;

                const rectsOverlap = (a, b, tol = 2) => {
                    const ix = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
                    const iy = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
                    return ix > tol && iy > tol;
                };

                const kpiCards = Array.from(document.querySelectorAll('#kpiStrip > *'));
                const kpiRects = kpiCards.map((el) => {
                    const r = el.getBoundingClientRect();
                    return {
                        text: (el.innerText || '').trim().slice(0, 40),
                        left: r.left, right: r.right, top: r.top, bottom: r.bottom,
                        clipped: el.scrollWidth > el.clientWidth + 2,
                    };
                });
                const kpiOverlaps = [];
                for (let i = 0; i < kpiRects.length; i++) {
                    for (let j = i + 1; j < kpiRects.length; j++) {
                        if (rectsOverlap(kpiRects[i], kpiRects[j])) kpiOverlaps.push([i, j]);
                    }
                }

                // Major dashboard panels should not overlap one another
                const panelSelectors = [
                    '#trussStage', '#convergenceCard', '#constraintsCard',
                    '#narrativeCard', '#paramsCard', '#breakdownCard'
                ];
                const panelRects = panelSelectors
                    .map((sel) => {
                        const el = document.querySelector(sel);
                        if (!el) return null;
                        const r = el.getBoundingClientRect();
                        return { sel, left: r.left, right: r.right, top: r.top, bottom: r.bottom };
                    })
                    .filter(Boolean);
                const panelOverlaps = [];
                for (let i = 0; i < panelRects.length; i++) {
                    for (let j = i + 1; j < panelRects.length; j++) {
                        if (rectsOverlap(panelRects[i], panelRects[j], 3)) {
                            panelOverlaps.push([panelRects[i].sel, panelRects[j].sel]);
                        }
                    }
                }

                // Canvas rendered pixels
                const canvas = document.querySelector('#trussCanvas') || document.querySelector('#trussStage canvas');
                let canvasVariance = 0;
                let canvasW = 0, canvasH = 0;
                if (canvas) {
                    canvasW = canvas.width;
                    canvasH = canvas.height;
                    const ctx = canvas.getContext('2d');
                    const data = ctx.getImageData(0, 0, Math.min(canvas.width, 500), Math.min(canvas.height, 250)).data;
                    let minV = 765, maxV = 0;
                    for (let i = 0; i < data.length; i += 16) {
                        const lum = data[i] + data[i+1] + data[i+2];
                        if (lum < minV) minV = lum;
                        if (lum > maxV) maxV = lum;
                    }
                    canvasVariance = maxV - minV;
                }

                // SVG validity & text clipping check
                const svgs = Array.from(document.querySelectorAll('svg'));
                const badSvgAttrs = [];
                const clippedSvgTexts = [];
                for (const svg of svgs) {
                    if (/\bNaN\b/i.test(svg.outerHTML)) {
                        badSvgAttrs.push(svg.id || 'unnamed-svg');
                    }
                    const sRect = svg.getBoundingClientRect();
                    for (const t of svg.querySelectorAll('text')) {
                        const tr = t.getBoundingClientRect();
                        if (tr.width > 0 && (tr.left < sRect.left - 3 || tr.right > sRect.right + 3)) {
                            clippedSvgTexts.push({ svg: svg.id, text: (t.textContent || '').trim() });
                        }
                    }
                }

                const constraintRowCount = document.querySelectorAll('#constraintsSvg .constraint-row').length;

                return {
                    scrollWidth: doc.scrollWidth,
                    clientWidth: doc.clientWidth,
                    overflowX,
                    kpiCount: kpiCards.length,
                    kpiClipped: kpiRects.filter(k => k.clipped),
                    kpiOverlaps,
                    panelOverlaps,
                    canvasW,
                    canvasH,
                    canvasVariance,
                    svgCount: svgs.length,
                    badSvgAttrs,
                    clippedSvgTexts,
                    constraintRowCount,
                };
            }"""
        )
        self.assertFalse(
            audit["overflowX"],
            msg=f"[{tag}] Horizontal overflow: scrollWidth={audit['scrollWidth']} > clientWidth={audit['clientWidth']}",
        )
        self.assertEqual(audit["kpiCount"], 6, msg=f"[{tag}] Expected 6 KPI cards")
        self.assertEqual(audit["kpiClipped"], [], msg=f"[{tag}] Clipped KPI cards: {audit['kpiClipped']}")
        self.assertEqual(audit["kpiOverlaps"], [], msg=f"[{tag}] Overlapping KPI cards: {audit['kpiOverlaps']}")
        self.assertEqual(audit["panelOverlaps"], [], msg=f"[{tag}] Overlapping panels: {audit['panelOverlaps']}")
        self.assertGreater(audit["canvasW"], 600, msg=f"[{tag}] Canvas too narrow")
        self.assertGreater(audit["canvasVariance"], 20, msg=f"[{tag}] Canvas appears blank")
        self.assertGreaterEqual(audit["svgCount"], 2, msg=f"[{tag}] Expected >= 2 SVG charts")
        self.assertEqual(audit["badSvgAttrs"], [], msg=f"[{tag}] NaN attributes in SVG")
        self.assertEqual(audit["clippedSvgTexts"], [], msg=f"[{tag}] Clipped SVG labels: {audit['clippedSvgTexts']}")
        self.assertEqual(audit["constraintRowCount"], 12, msg=f"[{tag}] Expected 12 constraint rows")

        page.screenshot(path=str(self.shot_dir / f"{tag}.png"), full_page=True)

    def _set_param_input(self, page: Any, field_name: str, value: str) -> None:
        inp = page.locator(f"#paramsCard input[name='{field_name}']")
        if inp.count() == 0:
            inp = page.locator(f"#param_{field_name}")
        self.assertGreater(inp.count(), 0, msg=f"Missing parameter input for {field_name}")
        inp.first.fill(value)
        inp.first.dispatch_event("change")

    def test_e2e_viewports_replay_narrative_toggle_and_live_ga_cancel_rerun(self) -> None:
        cases = _loads_strict(MANIFEST_PATH.read_text(encoding="utf-8"))["case_studies"]
        flagship_metrics = cases["pulau_laut_crossing"]["metrics"]
        flagship_economics = cases["pulau_laut_crossing"]["economics"]["winner"]
        flagship_mass = f"{flagship_metrics['winner_mass (t)']:,.1f}"
        start_mass = f"{flagship_metrics['gen0_mass (t)']:,.1f}"
        for vw, vh in ((1920, 1080), (1280, 720)):
            with self.subTest(viewport=f"{vw}x{vh}"):
                context = self.browser.new_context(viewport={"width": vw, "height": vh})
                page = context.new_page()
                console_errors: list[str] = []
                page_errors: list[str] = []
                http_failures: list[tuple[int, str]] = []

                page.on(
                    "console",
                    lambda msg: console_errors.append(msg.text) if msg.type == "error" else None,
                )
                page.on("pageerror", lambda err: page_errors.append(str(err)))
                page.on(
                    "response",
                    lambda resp: http_failures.append((resp.status, resp.url)) if resp.status >= 400 else None,
                )

                try:
                    page.goto(self.base_url, wait_until="networkidle")
                    page.locator("#kpiStrip").wait_for(state="visible", timeout=5000)

                    # 1. Flagship Replay KPIs immediately visible (Gen 250 winner)
                    kpi_text = page.locator("#kpiStrip").inner_text()
                    for expected in (
                        flagship_mass,
                        f"${flagship_economics['cost_usd_m']:.2f}M",
                        f"Rp {flagship_economics['cost_idr_billion']:.1f}B",
                        f"{flagship_economics['co2_tonnes']:,.0f}",
                        "FEASIBLE (12/12)",
                    ):
                        self.assertIn(expected, kpi_text, msg=f"Missing flagship KPI '{expected}' in: {kpi_text}")

                    self._audit_layout_and_visuals(page, f"flagship_replay_{vw}x{vh}")

                    # 2. Switch through all 3 case studies in Replay mode
                    for key, case in cases.items():
                        expected_mass = f"{case['metrics']['winner_mass (t)']:,.1f}"
                        page.locator(f"#caseTabs [data-case-key='{key}']").click()
                        page.wait_for_function(
                            "(m) => document.querySelector('#kpiStrip').innerText.includes(m)",
                            arg=expected_mass,
                            timeout=5000,
                        )

                    # Return to Flagship, cycle color modes, and exercise Replay milestone & Play/Pause
                    page.locator("#caseTabs [data-case-key='pulau_laut_crossing']").click()
                    page.wait_for_function(
                        "(mass) => document.querySelector('#kpiStrip').innerText.includes(mass)",
                        arg=flagship_mass,
                        timeout=5000,
                    )
                    for mode in ("utilization", "diameter", "structure"):
                        page.locator(f"#colorModeGroup [data-color-mode='{mode}']").click()

                    page.locator("#milestonePills [data-frame-idx='0']").click()
                    page.wait_for_function(
                        "(mass) => document.querySelector('#kpiStrip').innerText.includes(mass)",
                        arg=start_mass,
                        timeout=3000,
                    )
                    page.locator("#nextFrameBtn").click()
                    page.locator("#playPauseBtn").click()
                    page.wait_for_function(
                        "() => /Pause/i.test(document.querySelector('#playPauseBtn').innerText)",
                        timeout=3000,
                    )
                    page.wait_for_timeout(300)
                    page.locator("#playPauseBtn").click()
                    page.locator("#milestonePills [data-frame-idx='5']").click()

                    # 3. Verify EN / ID Narrative Toggle isolation
                    flagship = CASE_STUDIES["pulau_laut_crossing"]
                    narrative_el = page.locator("#narrativeCard")
                    self.assertIn(flagship.narrative_en[:60], narrative_el.inner_text())

                    page.locator("#langIdBtn").click()
                    page.wait_for_function(
                        "(snippet) => document.querySelector('#narrativeCard').innerText.includes(snippet)",
                        arg=flagship.narrative_id[:50],
                        timeout=3000,
                    )
                    self.assertIn(flagship.disclaimer_id[:40], narrative_el.inner_text())
                    # Technical KPI labels, params, and chart headers stay strictly English
                    kpi_after_id = page.locator("#kpiStrip").inner_text().lower()
                    params_after_id = page.locator("#paramsCard").inner_text().lower()
                    self.assertIn("steel mass", kpi_after_id)
                    self.assertIn("channel clearance", kpi_after_id)
                    self.assertIn("entry elev", params_after_id)
                    self.assertIn("Stress", page.locator("#constraintsSvg").text_content() or "")

                    page.locator("#langEnBtn").click()
                    page.wait_for_function(
                        "(snippet) => document.querySelector('#narrativeCard').innerText.includes(snippet)",
                        arg=flagship.narrative_en[:50],
                        timeout=3000,
                    )

                    # 4. Live GA mode: edit params, start run, cancel mid-flight, then complete quick rerun
                    page.locator("#modeLiveBtn").click()
                    self._set_param_input(page, "population", "12")
                    self._set_param_input(page, "generations", "60")

                    page.locator("#startLiveBtn").click()
                    page.wait_for_function(
                        "() => /RUNNING/i.test(document.querySelector('#runStatusBadge').innerText)",
                        timeout=5000,
                    )
                    page.wait_for_function(
                        r"() => /Gen\s+([2-9]|[1-9]\d+)\s*\/\s*60/i.test(document.querySelector('#liveProgressText').innerText)",
                        timeout=20000,
                    )
                    page.locator("#cancelLiveBtn").click()
                    page.wait_for_function(
                        "() => /CANCELLED/i.test(document.querySelector('#runStatusBadge').innerText)",
                        timeout=10000,
                    )

                    # Subsequent quick run completes cleanly
                    self._set_param_input(page, "generations", "5")
                    page.locator("#startLiveBtn").click()
                    page.wait_for_function(
                        "() => /COMPLETED/i.test(document.querySelector('#runStatusBadge').innerText)",
                        timeout=20000,
                    )
                    self._audit_layout_and_visuals(page, f"live_completed_{vw}x{vh}")

                    # 5. Compare -> Algorithms: all 5 algorithms viewable + Inspect bridge + Run live PSO
                    page.locator("#comparisonModes [data-comparison='algorithms']").click()
                    page.locator("#algorithmComparison .comparison-algo-card").first.wait_for(state="visible", timeout=5000)
                    page.wait_for_function(
                        "() => document.querySelectorAll('#algorithmComparison .comparison-algo-card canvas').length === 5",
                        timeout=10000,
                    )
                    self.assertEqual(
                        page.locator("#algorithmComparison .comparison-algo-card").count(),
                        5,
                        msg=f"[{vw}x{vh}] Expected 5 algorithm comparison cards",
                    )
                    self.assertEqual(
                        page.locator("#algorithmComparison [data-inspect-algo]").count(),
                        5,
                        msg=f"[{vw}x{vh}] Expected 5 Inspect bridge buttons",
                    )
                    page.locator("#algorithmComparison [data-inspect-algo='pso']").click()
                    page.wait_for_function(
                        "() => !document.querySelector('#algoReplayBar').classList.contains('hidden') && document.querySelector('#telemetryTitle').innerText.includes('PSO')",
                        timeout=5000,
                    )
                    self._audit_layout_and_visuals(page, f"algo_replay_pso_{vw}x{vh}")

                    page.locator("#algorithmComparison [data-algo-live='pso']").click()
                    page.wait_for_function(
                        "() => document.querySelector('#param_algorithm').value === 'pso' && /READY/i.test(document.querySelector('#runStatusBadge').innerText)",
                        timeout=5000,
                    )
                    self._set_param_input(page, "population", "8")
                    self._set_param_input(page, "generations", "3")
                    page.locator("#startLiveBtn").click()
                    page.wait_for_function(
                        "() => /COMPLETED/i.test(document.querySelector('#runStatusBadge').innerText) && document.querySelector('#liveProgressText').innerText.includes('PSO')",
                        timeout=20000,
                    )

                    self.assertEqual(console_errors, [], msg=f"[{vw}x{vh}] Console errors: {console_errors}")
                    self.assertEqual(page_errors, [], msg=f"[{vw}x{vh}] Uncaught page errors: {page_errors}")
                    self.assertEqual(http_failures, [], msg=f"[{vw}x{vh}] HTTP >= 400 responses: {http_failures}")
                finally:
                    context.close()

    def test_e2e_mode_and_case_tab_state_sync_regressions(self) -> None:
        context = self.browser.new_context(viewport={"width": 1280, "height": 720})
        page = context.new_page()
        console_errors: list[str] = []
        page_errors: list[str] = []
        http_failures: list[tuple[int, str]] = []

        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda err: page_errors.append(str(err)))
        page.on("response", lambda resp: http_failures.append((resp.status, resp.url)) if resp.status >= 400 else None)

        try:
            page.goto(self.base_url, wait_until="networkidle")
            page.locator("#kpiStrip").wait_for(state="visible", timeout=5000)

            # Scenario A: Switch Live GA -> Replay while short run completes in background, then return to Live GA
            page.locator("#modeLiveBtn").click()
            self._set_param_input(page, "population", "8")
            self._set_param_input(page, "generations", "6")
            page.locator("#startLiveBtn").click()
            page.wait_for_function(
                "() => /RUNNING/i.test(document.querySelector('#runStatusBadge').innerText)",
                timeout=5000,
            )

            page.locator("#modeReplayBtn").click()
            page.wait_for_function(
                "() => /REPLAY/i.test(document.querySelector('#runStatusBadge').innerText)",
                timeout=3000,
            )

            deadline = time.monotonic() + 15.0
            while time.monotonic() < deadline:
                _, _, health = _http_json(f"{self.base_url}/api/health")
                if health.get("active_run_id") is None:
                    break
                time.sleep(0.1)

            page.locator("#modeLiveBtn").click()
            page.wait_for_function(
                "() => /COMPLETED/i.test(document.querySelector('#runStatusBadge').innerText)",
                timeout=5000,
            )
            self.assertFalse(page.locator("#startLiveBtn").is_disabled())
            self.assertFalse(page.locator("#param_population").is_disabled())

            # Scenario B: Start Live GA on Case A, switch to Case B tab -> REPLAY, switch back to Live GA -> re-attach Case A
            self._set_param_input(page, "population", "10")
            self._set_param_input(page, "generations", "40")
            page.locator("#startLiveBtn").click()
            page.wait_for_function(
                "() => /RUNNING/i.test(document.querySelector('#runStatusBadge').innerText)",
                timeout=5000,
            )

            page.locator("#caseTabs [data-case-key='asymmetric_port_cliff']").click()
            page.wait_for_function(
                "() => /REPLAY/i.test(document.querySelector('#runStatusBadge').innerText)",
                timeout=5000,
            )
            self.assertIn("active", page.locator("#modeReplayBtn").get_attribute("class") or "")
            self.assertIn(
                "active",
                page.locator("#caseTabs [data-case-key='asymmetric_port_cliff']").get_attribute("class") or "",
            )

            page.locator("#modeLiveBtn").click()
            page.wait_for_function(
                "() => /RUNNING/i.test(document.querySelector('#runStatusBadge').innerText)",
                timeout=5000,
            )
            self.assertIn(
                "active",
                page.locator("#caseTabs [data-case-key='pulau_laut_crossing']").get_attribute("class") or "",
            )
            self.assertFalse(page.locator("#cancelLiveBtn").is_disabled())

            page.locator("#cancelLiveBtn").click()
            page.wait_for_function(
                "() => /CANCELLED/i.test(document.querySelector('#runStatusBadge').innerText)",
                timeout=10000,
            )
            self.assertFalse(page.locator("#startLiveBtn").is_disabled())

            self.assertEqual(console_errors, [], msg=f"Console errors: {console_errors}")
            self.assertEqual(page_errors, [], msg=f"Uncaught page errors: {page_errors}")
            self.assertEqual(http_failures, [], msg=f"HTTP >= 400 responses: {http_failures}")
        finally:
            context.close()


if __name__ == "__main__":
    unittest.main()
