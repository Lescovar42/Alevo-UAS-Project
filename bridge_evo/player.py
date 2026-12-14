"""Self-contained interactive HTML5 Canvas evolution showcase player."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from .config import BridgeSpec, SiteScenario, SustainabilityModel
from .constraints import analyze_design
from .economics import compute_economics, format_violation
from .topology import TrussTopology


def _serialize_milestone(
    gen: int,
    design: dict[str, np.ndarray],
    scenario: SiteScenario,
    spec: BridgeSpec,
    topology: TrussTopology,
    econ_model: SustainabilityModel,
) -> dict[str, Any]:
    res = analyze_design(design, scenario, spec, topology)
    xy = np.round(res["nodes"], 3)
    edges = res["edges"]
    diam_mm = (spec.outer[res["states"][res["active"]] - 1] * 1000.0).round(0).astype(int)
    util = np.maximum(res["stress_u"], res["buckle_u"]).max(axis=1) if res["stable"] else np.zeros(len(edges))
    econ = compute_economics(res["mass"], econ_model)
    return {
        "generation": int(gen),
        "feasible": bool(res["feasible"]),
        "violation": float(res["violation"]) if np.isfinite(res["violation"]) else 1e9,
        "violation_str": format_violation(float(res["violation"])),
        "mass_t": round(float(res["mass"] / 1000.0), 1),
        "cost_usd_m": round(float(econ["cost_usd_m"]), 2),
        "co2_t": round(float(econ["co2_tonnes"]), 0),
        "active_members": int(len(edges)),
        "crown_m": round(float(res["road_crown_m"]), 2),
        "min_clearance_m": round(float(res["clearance_by_state"].min()), 2),
        "max_ratio": round(float(res["ratios"].max()), 3),
        "nodes": xy.tolist(),
        "edges": edges.tolist(),
        "diam_mm": diam_mm.tolist(),
        "util": np.round(util, 3).tolist(),
        "deck": xy[: spec.n_deck].tolist(),
    }


def write_showcase_player(
    case_results: dict[str, dict[str, Any]],
    scenarios: dict[str, SiteScenario],
    spec: BridgeSpec,
    topology: TrussTopology,
    econ_model: SustainabilityModel,
    save_path: str | Path,
) -> Path:
    """Build a crisp interactive HTML5 Canvas evolution player covering all Case Studies."""
    payload: dict[str, Any] = {
        "span": spec.span,
        "deck_thickness": spec.deck_thickness,
        "height_x": list(spec.height_x),
        "cases": [],
    }
    for key, exp in case_results.items():
        sc = scenarios[key]
        frames = [
            _serialize_milestone(g, d, sc, spec, topology, econ_model)
            for g, d in exp["snapshots"]
        ]
        payload["cases"].append(
            {
                "key": sc.key,
                "title": sc.title,
                "subtitle": sc.subtitle,
                "location_tag": sc.location_tag,
                "entry": sc.entry,
                "exit": sc.exit,
                "high_water": sc.high_water,
                "channel": list(sc.channel),
                "channel_roof": sc.channel_roof,
                "required_clearance": sc.required_clearance,
                "height_cap": sc.height_cap(spec).tolist(),
                "frames": frames,
            }
        )

    data_json = json.dumps(payload)
    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>BridgeEvo — Interactive Structural Evolution Player</title>
<style>
  :root {{
    --bg: #0f172a;
    --panel: #1e293b;
    --card: #0b1220;
    --border: #334155;
    --text: #f8fafc;
    --muted: #94a3b8;
    --accent: #f97316;
    --ok: #22c55e;
    --bad: #ef4444;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; font-family: Inter, Segoe UI, system-ui, sans-serif;
    background: var(--bg); color: var(--text); padding: 20px;
  }}
  .wrap {{ max-width: 1280px; margin: 0 auto; }}
  .header {{
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
    gap: 12px; margin-bottom: 14px;
  }}
  .title h1 {{ margin: 0; font-size: 20px; letter-spacing: -0.02em; }}
  .title p {{ margin: 4px 0 0; color: var(--muted); font-size: 13px; }}
  .tabs {{ display: flex; flex-wrap: wrap; gap: 8px; }}
  .tab {{
    background: var(--panel); color: var(--text); border: 1px solid var(--border);
    padding: 8px 14px; border-radius: 8px; cursor: pointer; font-size: 13px; font-weight: 600;
  }}
  .tab.active {{ background: var(--accent); border-color: var(--accent); color: #0f172a; }}
  .kpis {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 10px; margin-bottom: 14px;
  }}
  .kpi {{
    background: var(--panel); border: 1px solid var(--border); border-radius: 10px;
    padding: 10px 12px;
  }}
  .kpi .lbl {{ font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
  .kpi .val {{ font-size: 18px; font-weight: 700; margin-top: 3px; }}
  .badge-ok {{ color: var(--ok); }}
  .badge-bad {{ color: var(--bad); }}
  .canvas-box {{
    background: #ffffff; border-radius: 12px; overflow: hidden;
    border: 1px solid var(--border); box-shadow: 0 14px 36px rgba(0,0,0,0.35);
  }}
  canvas {{ display: block; width: 100%; height: auto; }}
  .controls {{
    display: flex; flex-wrap: wrap; align-items: center; gap: 10px;
    margin-top: 14px; background: var(--panel); border: 1px solid var(--border);
    padding: 12px 14px; border-radius: 10px;
  }}
  button.ctrl {{
    background: #334155; color: var(--text); border: none; padding: 8px 14px;
    border-radius: 7px; font-weight: 600; cursor: pointer; font-size: 13px;
  }}
  button.ctrl.primary {{ background: var(--accent); color: #0f172a; }}
  input[type=range] {{ flex: 1; min-width: 180px; accent-color: var(--accent); }}
  .pills {{ display: flex; gap: 6px; flex-wrap: wrap; }}
  .pill {{
    background: var(--card); color: var(--muted); border: 1px solid var(--border);
    padding: 5px 10px; border-radius: 999px; font-size: 12px; cursor: pointer;
  }}
  .pill.active {{ border-color: var(--accent); color: var(--text); font-weight: 700; }}
  .note {{ margin-top: 10px; color: var(--muted); font-size: 12px; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="header">
    <div class="title">
      <h1>BridgeEvo — 320 m Curved-Road Truss Evolution Showcase</h1>
      <p id="subline">Unbiased Neutral Boxy Start → 12/12 Feasible Lightweight Optimum</p>
    </div>
    <div class="tabs" id="caseTabs"></div>
  </div>

  <div class="kpis" id="kpiStrip"></div>

  <div class="canvas-box">
    <canvas id="stage" width="1240" height="470"></canvas>
  </div>

  <div class="controls">
    <button class="ctrl primary" id="playBtn">Play</button>
    <button class="ctrl" id="modeBtn">View: Structure</button>
    <button class="ctrl" id="speedBtn">1.0x</button>
    <input type="range" id="scrubber" min="0" max="5" value="0" />
    <div class="pills" id="genPills"></div>
  </div>
  <div class="note">
    Shortcuts: <b>Space</b> Play/Pause · <b>← / →</b> Previous/Next milestone. Academic 2D linear-elastic truss prototype.
  </div>
</div>

<script>
const DATA = {data_json};
let caseIdx = 0;
let frameIdx = 0;
let playing = false;
let utilMode = false;
let speedIdx = 1;
const SPEEDS = [1800, 1100, 550];
const SPEED_LABELS = ["0.5x", "1.0x", "2.0x"];
let timer = null;

const canvas = document.getElementById("stage");
const ctx = canvas.getContext("2d");

function utilColor(u) {{
  const t = Math.max(0, Math.min(1, u));
  const r = Math.round(34 + t * (220 - 34));
  const g = Math.round(197 - t * (197 - 38));
  const b = Math.round(94 - t * (94 - 38));
  return `rgb(${{r}},${{g}},${{b}})`;
}}

function renderTabs() {{
  const el = document.getElementById("caseTabs");
  el.innerHTML = "";
  DATA.cases.forEach((c, idx) => {{
    const b = document.createElement("button");
    b.className = "tab" + (idx === caseIdx ? " active" : "");
    b.textContent = c.title;
    b.onclick = () => {{
      caseIdx = idx;
      frameIdx = 0;
      renderAll();
    }};
    el.appendChild(b);
  }});
}}

function renderPills(c) {{
  const el = document.getElementById("genPills");
  el.innerHTML = "";
  c.frames.forEach((f, idx) => {{
    const p = document.createElement("button");
    p.className = "pill" + (idx === frameIdx ? " active" : "");
    p.textContent = `Gen ${{f.generation}}`;
    p.onclick = () => {{ frameIdx = idx; renderAll(); }};
    el.appendChild(p);
  }});
  const scrub = document.getElementById("scrubber");
  scrub.max = c.frames.length - 1;
  scrub.value = frameIdx;
}}

function renderKPIs(c, f) {{
  document.getElementById("subline").textContent = `${{c.subtitle}} · ${{c.location_tag}}`;
  const statusHtml = f.feasible
    ? `<span class="badge-ok">FEASIBLE (12/12)</span>`
    : `<span class="badge-bad">INFEASIBLE (V=${{f.violation_str}})</span>`;
  const items = [
    ["Generation", `Gen ${{f.generation}}`],
    ["Status", statusHtml],
    ["Steel Mass", `${{f.mass_t.toLocaleString()}} t`],
    ["Est. Cost / CO2e", `$${{f.cost_usd_m.toFixed(2)}}M · ${{f.co2_t.toLocaleString()}} t`],
    ["Road Crown", `+${{f.crown_m.toFixed(2)}} m`],
    ["Channel Clearance", `${{f.min_clearance_m.toFixed(2)}} m (req ${{c.required_clearance.toFixed(0)}} m)`],
    ["Max Ratio / Members", `${{f.max_ratio.toFixed(3)}} · ${{f.active_members}}`],
  ];
  document.getElementById("kpiStrip").innerHTML = items
    .map(([k, v]) => `<div class="kpi"><div class="lbl">${{k}}</div><div class="val">${{v}}</div></div>`)
    .join("");
}}

function drawCanvas(c, f) {{
  const W = canvas.width, H = canvas.height;
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, W, H);

  const maxCap = Math.max(...c.height_cap);
  const yMin = -4, yMax = Math.max(maxCap + 10, 108);
  const padL = 56, padR = 24, padT = 26, padB = 38;
  const xMin = -6, xMax = DATA.span + 6;
  const sx = (x) => padL + ((x - xMin) / (xMax - xMin)) * (W - padL - padR);
  const sy = (y) => H - padB - ((y - yMin) / (yMax - yMin)) * (H - padT - padB);

  // Grid
  ctx.strokeStyle = "#f1f5f9";
  ctx.lineWidth = 1;
  for (let gx = 0; gx <= DATA.span; gx += 40) {{
    ctx.beginPath(); ctx.moveTo(sx(gx), padT); ctx.lineTo(sx(gx), H - padB); ctx.stroke();
  }}
  for (let gy = 0; gy <= yMax; gy += 20) {{
    ctx.beginPath(); ctx.moveTo(padL, sy(gy)); ctx.lineTo(W - padR, sy(gy)); ctx.stroke();
  }}

  // Water
  ctx.fillStyle = "#dbeafe";
  ctx.fillRect(padL, sy(c.high_water), W - padL - padR, sy(yMin) - sy(c.high_water));
  ctx.strokeStyle = "#0284c7";
  ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.moveTo(padL, sy(c.high_water)); ctx.lineTo(W - padR, sy(c.high_water)); ctx.stroke();

  // Height ceiling
  ctx.fillStyle = "rgba(226,232,240,0.8)";
  ctx.beginPath();
  ctx.moveTo(sx(DATA.height_x[0]), sy(yMax));
  DATA.height_x.forEach((hx, i) => ctx.lineTo(sx(hx), sy(c.height_cap[i])));
  ctx.lineTo(sx(DATA.height_x[DATA.height_x.length - 1]), sy(yMax));
  ctx.closePath();
  ctx.fill();
  ctx.strokeStyle = "#dc2626";
  ctx.setLineDash([6, 4]);
  ctx.lineWidth = 1.8;
  ctx.beginPath();
  DATA.height_x.forEach((hx, i) => i === 0 ? ctx.moveTo(sx(hx), sy(c.height_cap[i])) : ctx.lineTo(sx(hx), sy(c.height_cap[i])));
  ctx.stroke();
  ctx.setLineDash([]);

  // Channel
  const [chL, chR] = c.channel;
  ctx.fillStyle = "rgba(207,250,254,0.72)";
  ctx.strokeStyle = "#0891b2";
  ctx.lineWidth = 1.5;
  ctx.fillRect(sx(chL), sy(c.channel_roof), sx(chR) - sx(chL), sy(c.high_water) - sy(c.channel_roof));
  ctx.strokeRect(sx(chL), sy(c.channel_roof), sx(chR) - sx(chL), sy(c.high_water) - sy(c.channel_roof));

  ctx.fillStyle = "#155e75";
  ctx.font = "600 12px Inter, Segoe UI, sans-serif";
  ctx.textAlign = "center";
  ctx.fillText(`SHIPPING CHANNEL (${{chR - chL}} m · min roof +${{c.channel_roof.toFixed(1)}} m)`, sx((chL + chR) / 2), sy((c.high_water + c.channel_roof) / 2));

  // Truss edges
  for (let i = 0; i < f.edges.length; i++) {{
    const [a, b] = f.edges[i];
    const p = f.nodes[a], q = f.nodes[b];
    ctx.strokeStyle = utilMode ? utilColor(f.util[i]) : (f.feasible ? "#ea580c" : "#64748b");
    ctx.lineWidth = 0.8 + 2.8 * (f.diam_mm[i] / 1830);
    ctx.beginPath();
    ctx.moveTo(sx(p[0]), sy(p[1]));
    ctx.lineTo(sx(q[0]), sy(q[1]));
    ctx.stroke();
  }}

  // Straight baseline chord
  ctx.strokeStyle = "#94a3b8";
  ctx.lineWidth = 1.2;
  ctx.setLineDash([4, 4]);
  ctx.beginPath(); ctx.moveTo(sx(0), sy(c.entry)); ctx.lineTo(sx(DATA.span), sy(c.exit)); ctx.stroke();
  ctx.setLineDash([]);

  // Road deck
  ctx.strokeStyle = "#0f172a";
  ctx.lineWidth = 3.2;
  ctx.beginPath();
  f.deck.forEach((pt, i) => i === 0 ? ctx.moveTo(sx(pt[0]), sy(pt[1])) : ctx.lineTo(sx(pt[0]), sy(pt[1])));
  ctx.stroke();

  // Nodes
  ctx.fillStyle = "#1e293b";
  f.nodes.forEach((pt) => {{
    ctx.beginPath(); ctx.arc(sx(pt[0]), sy(pt[1]), 2.2, 0, Math.PI * 2); ctx.fill();
  }});

  // Axes ticks
  ctx.fillStyle = "#475569";
  ctx.font = "11px Inter, Segoe UI, sans-serif";
  ctx.textAlign = "center";
  for (let gx = 0; gx <= DATA.span; gx += 40) {{
    ctx.fillText(`${{gx}} m`, sx(gx), H - 14);
  }}
  ctx.textAlign = "right";
  for (let gy = 0; gy <= yMax; gy += 20) {{
    ctx.fillText(`${{gy}} m`, padL - 8, sy(gy) + 4);
  }}
}}

function renderAll() {{
  const c = DATA.cases[caseIdx];
  const f = c.frames[frameIdx];
  renderTabs();
  renderPills(c);
  renderKPIs(c, f);
  drawCanvas(c, f);
}}

function togglePlay() {{
  playing = !playing;
  document.getElementById("playBtn").textContent = playing ? "Pause" : "Play";
  if (timer) clearInterval(timer);
  if (playing) {{
    timer = setInterval(() => {{
      const c = DATA.cases[caseIdx];
      frameIdx = (frameIdx + 1) % c.frames.length;
      renderAll();
    }}, SPEEDS[speedIdx]);
  }}
}}

document.getElementById("playBtn").onclick = togglePlay;
document.getElementById("modeBtn").onclick = () => {{
  utilMode = !utilMode;
  document.getElementById("modeBtn").textContent = utilMode ? "View: Utilization" : "View: Structure";
  renderAll();
}};
document.getElementById("speedBtn").onclick = () => {{
  speedIdx = (speedIdx + 1) % SPEEDS.length;
  document.getElementById("speedBtn").textContent = SPEED_LABELS[speedIdx];
  if (playing) {{ togglePlay(); togglePlay(); }}
}};
document.getElementById("scrubber").oninput = (e) => {{
  frameIdx = Number(e.target.value);
  renderAll();
}};
window.addEventListener("keydown", (e) => {{
  const c = DATA.cases[caseIdx];
  if (e.code === "Space") {{ e.preventDefault(); togglePlay(); }}
  else if (e.code === "ArrowRight") {{ frameIdx = Math.min(c.frames.length - 1, frameIdx + 1); renderAll(); }}
  else if (e.code === "ArrowLeft") {{ frameIdx = Math.max(0, frameIdx - 1); renderAll(); }}
}});

renderAll();
</script>
</body>
</html>
"""
    out = Path(save_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out
