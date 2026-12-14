function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function number(value, decimals = 0) {
  return Number.isFinite(value)
    ? value.toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals })
    : "—";
}

function formatViolation(v) {
  if (!Number.isFinite(v)) return "—";
  if (v <= 0) return "0";
  if (v < 0.01) return v.toExponential(2);
  return number(v, 2);
}

function designCard(entry, openReplay) {
  const scenario = entry.scenario;
  const metrics = entry.metrics ?? {};
  const title = scenario?.title ?? entry.key;
  const card = element("article", undefined, "comparison-design");
  const status = element("p",
    metrics.feasible === true ? "Feasible (12/12)" : metrics.feasible === false ? "Infeasible" : "Status unavailable",
    "design-feasibility");
  status.dataset.feasible = String(metrics.feasible === true);
  const preview = element("div", "Elevation preview", "comparison-preview");
  const values = element("dl", undefined, "design-metrics");
  const cost = metrics["winner_cost_usd_m"];
  const caps = scenario?.height_cap?.filter(Number.isFinite) ?? [];
  const minCap = Math.min(...caps);
  const maxCap = Math.max(...caps);
  for (const [label, value] of [
    ["Final steel mass (t)", number(metrics["winner_mass (t)"], 1)],
    ["First feasible generation", number(metrics.first_feasible_gen)],
    ["Loaded clearance (m)", number(metrics["min_clearance (m)"], 2)],
    ["Required clearance (m)", number(metrics["required_clearance (m)"], 2)],
    ["Height limit (+m)", caps.length && minCap !== maxCap ? number(minCap) + "–" + number(maxCap) : number(minCap)],
    ["Clearance margin (m)", number(metrics["ship_margin (m)"], 2)],
    ["Estimated cost (USD)", Number.isFinite(cost) ? "$" + number(cost, 2) + "M" : "—"],
    ["Embodied carbon (tCO₂e)", number(metrics.winner_co2_t)],
  ]) {
    const pair = element("div");
    pair.append(element("dt", label), element("dd", value));
    values.append(pair);
  }
  const button = element("button", "Open replay", "ctrl-btn");
  button.type = "button";
  button.setAttribute("aria-label", "Open replay for " + title);
  button.addEventListener("click", () => openReplay(entry.key));
  card.append(element("h3", title), status, preview, values, button);
  return { card, preview, title, key: entry.key };
}

function algorithmCard(entry, openAlgorithmReplay, runAlgorithmLive) {
  const label = entry.label ?? entry.key;
  const card = element("article", undefined, "comparison-design comparison-algo-card");
  card.dataset.algoKey = entry.key;

  const statusText = entry.feasible === true
    ? "Feasible (12/12)"
    : entry.feasible === false
    ? `Infeasible (V=${entry.violation_str ?? formatViolation(entry.final_violation)})`
    : "Status unavailable";
  const status = element("p", statusText, "design-feasibility");
  status.dataset.feasible = String(entry.feasible === true);

  const preview = element("div", "Elevation preview", "comparison-preview");
  const values = element("dl", undefined, "design-metrics");
  for (const [k, v] of [
    ["Final steel mass (t)", number(entry.final_mass_t, 1)],
    ["Final violation V", entry.violation_str ?? formatViolation(entry.final_violation)],
    ["Loaded clearance (m)", number(entry.min_clearance_m, 2)],
    ["Road crown (+m)", Number.isFinite(entry.crown_m) ? "+" + number(entry.crown_m, 2) : "—"],
    ["Estimated cost (USD)", Number.isFinite(entry.cost_usd_m) ? "$" + number(entry.cost_usd_m, 2) + "M" : "—"],
    ["Embodied carbon (tCO₂e)", number(entry.co2_t)],
  ]) {
    const pair = element("div");
    pair.append(element("dt", k), element("dd", v));
    values.append(pair);
  }

  const actions = element("div", undefined, "algo-card-actions");
  const replayBtn = element("button", "Open replay", "ctrl-btn");
  replayBtn.type = "button";
  replayBtn.dataset.algoReplay = entry.key;
  replayBtn.setAttribute("aria-label", "Open replay for " + label);
  replayBtn.addEventListener("click", () => openAlgorithmReplay(entry.key));

  const liveBtn = element("button", "Run live", "ctrl-btn primary");
  liveBtn.type = "button";
  liveBtn.dataset.algoLive = entry.key;
  liveBtn.setAttribute("aria-label", "Run live optimization with " + label);
  liveBtn.addEventListener("click", () => runAlgorithmLive(entry.key));

  actions.append(replayBtn, liveBtn);
  card.append(element("h3", label), status, preview, values, actions);
  return { card, preview, title: label, key: entry.key };
}

function paintElevation(preview, title, bundle, extent) {
  const frame = bundle?.frames?.at(-1);
  if (!frame?.nodes?.length) {
    preview.textContent = "Elevation preview unavailable";
    return;
  }

  const canvas = element("canvas", "Truss elevation for " + title);
  canvas.width = 864;
  canvas.height = 240;
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", "Final truss elevation for " + title + " at the shared comparison scale");
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const { span, minY, maxY } = extent;
  const scale = Math.min((canvas.width - 46) / span, (canvas.height - 36) / (maxY - minY));
  const left = (canvas.width - span * scale) / 2;
  const top = (canvas.height - (maxY - minY) * scale) / 2;
  const x = value => left + value * scale;
  const y = value => top + (maxY - value) * scale;

  function stroke(a, b) {
    ctx.moveTo(x(a[0]), y(a[1]));
    ctx.lineTo(x(b[0]), y(b[1]));
  }

  const { high_water: water, channel, channel_roof: roof } = bundle.scenario;
  ctx.fillStyle = "#183046";
  ctx.fillRect(x(0), y(water), span * scale, y(minY) - y(water));
  ctx.fillStyle = "#72c2dd21";
  ctx.fillRect(x(channel[0]), y(roof), (channel[1] - channel[0]) * scale, y(water) - y(roof));
  ctx.lineWidth = 2.5;
  ctx.strokeStyle = "#72c2dd";
  ctx.setLineDash([7, 6]);
  ctx.beginPath();
  stroke([channel[0], roof], [channel[1], roof]);
  ctx.stroke();
  const capStations = bundle.spec.height_x;
  const caps = bundle.scenario.height_cap;
  if (capStations?.length === caps?.length && caps?.length > 1) {
    ctx.strokeStyle = "#ff6039";
    ctx.beginPath();
    ctx.moveTo(x(capStations[0]), y(caps[0]));
    for (let i = 1; i < caps.length; i++) ctx.lineTo(x(capStations[i]), y(caps[i]));
    ctx.stroke();
  }
  ctx.setLineDash([]);

  ctx.lineWidth = 2.7;
  ctx.strokeStyle = frame.feasible ? "#6d9dff" : "#8997ab";
  ctx.beginPath();
  for (const [a, b] of frame.edges) stroke(frame.nodes[a], frame.nodes[b]);
  ctx.stroke();
  ctx.lineWidth = 3.2;
  ctx.strokeStyle = "#edf2fa";
  ctx.beginPath();
  for (let i = 1; i < frame.deck.length; i++) stroke(frame.deck[i - 1], frame.deck[i]);
  ctx.stroke();
  preview.replaceChildren(canvas);
}

function benchmarkTable(target, rows, algorithmsByLabel, openAlgorithmReplay) {
  if (!rows.length) {
    target.textContent = "No algorithm benchmark is available in these artifacts.";
    return;
  }
  const region = element("div", undefined, "comparison-scroll");
  region.tabIndex = 0;
  region.setAttribute("role", "region");
  region.setAttribute("aria-label", "Algorithm benchmark results");
  const table = element("table", undefined, "data-table");
  table.setAttribute("aria-label", "Archived equal-budget algorithm benchmark");
  const headings = table.createTHead().insertRow();
  for (const [i, label] of [
    "Algorithm", "Feasible runs", "Mean feasible mass ± SD (t)", "Best feasible mass (t)",
    "Median FEA evaluations to first feasible", "Median final violation", "Bridge",
  ].entries()) {
    const heading = element("th", label, i > 0 && i < 6 ? "num" : undefined);
    heading.scope = "col";
    headings.append(heading);
  }

  const body = table.createTBody();
  for (const data of rows) {
    const row = body.insertRow();
    const label = element("th", data.Algorithm);
    label.scope = "row";
    row.append(label);
    const feasible = row.insertCell();
    feasible.className = "num";
    const rate = element("span", number(data["Feasible Runs"]) + " / " + number(data.Seeds), "success-rate");
    const pct = data["Success Rate (%)"];
    if (Number.isFinite(pct)) rate.style.setProperty("--rate", Math.min(100, Math.max(0, pct)) + "%");
    feasible.append(rate);

    const mean = data["Mean Feasible Mass (t)"];
    const sd = data["Std Feasible Mass (t)"];
    const violation = data["Median Final Violation"];
    const firstFeasible = data["Median First Feasible Eval"];
    for (const value of [
      Number.isFinite(mean) && Number.isFinite(sd) ? number(mean, 1) + " ± " + number(sd, 1) : number(mean, 1),
      number(data["Best Feasible Mass (t)"], 1),
      number(firstFeasible, Number.isInteger(firstFeasible) ? 0 : 1),
      violation > 0 && violation < 0.01 ? violation.toExponential(2) : number(violation, violation === 0 ? 0 : 2),
    ]) {
      const cell = row.insertCell();
      cell.className = "num";
      cell.textContent = value;
    }

    const actionCell = row.insertCell();
    const algoMeta = algorithmsByLabel.get(data.Algorithm);
    if (algoMeta && typeof openAlgorithmReplay === "function") {
      const btn = element("button", "Inspect bridge", "ctrl-btn");
      btn.type = "button";
      btn.dataset.inspectAlgo = algoMeta.key;
      btn.setAttribute("aria-label", "Inspect " + data.Algorithm + " bridge");
      btn.addEventListener("click", () => openAlgorithmReplay(algoMeta.key));
      actionCell.append(btn);
    } else {
      actionCell.textContent = "—";
    }
  }
  region.append(table);
  const note = element("p", "Multi-seed table summarizes 5 independent runs (7,680 FEA evaluations/seed). Click Inspect bridge or an algorithm card below to replay its Seed 2027 bridge evolution.", "comparison-note");
  target.append(region, note);
}

export function mountComparison({
  cases,
  benchmark,
  algorithms,
  span,
  loadReplay,
  loadAlgorithmReplay,
  openReplay,
  openAlgorithmReplay,
  runAlgorithmLive,
}) {
  const panel = document.getElementById("comparison");
  const modes = document.getElementById("comparisonModes");
  const designs = document.getElementById("designComparison");
  const algorithmsEl = document.getElementById("algorithmComparison");
  const subtitle = document.getElementById("comparisonSubtitle");
  const cards = cases.map(entry => designCard(entry, openReplay));
  const rows = Array.isArray(benchmark) ? benchmark : [];
  const algoEntries = Array.isArray(algorithms) ? algorithms : [];
  const algorithmsByLabel = new Map(algoEntries.map(entry => [entry.label, entry]));
  const flagship = cases.find(entry => entry.scenario?.is_flagship)?.scenario?.title;

  designs.append(...cards.map(entry => entry.card));
  if (!cards.length) designs.textContent = "No bridge designs are available in these artifacts.";

  benchmarkTable(algorithmsEl, rows, algorithmsByLabel, openAlgorithmReplay);
  const algoCards = algoEntries.map(entry => algorithmCard(entry, openAlgorithmReplay, runAlgorithmLive));
  if (algoCards.length) {
    const galleryHeading = element(
      "h3",
      "Seed 2027 Equal-Budget Bridge Gallery (7,680 FEA Evaluations)",
      "comparison-algorithms-heading",
    );
    const grid = element("div", undefined, "comparison-algorithms-grid");
    grid.append(...algoCards.map(c => c.card));
    algorithmsEl.append(galleryHeading, grid);
  }

  let inView = false;
  let previewJob;
  function loadPreviews() {
    previewJob ??= Promise.allSettled(cards.map(card => loadReplay(card.key))).then(results => {
      const bundles = results.map(result => result.status === "fulfilled" ? result.value : null);
      const finalNodes = bundles.flatMap(bundle => bundle?.frames?.at(-1)?.nodes ?? []);
      const waterLevels = bundles.filter(Boolean).map(bundle => bundle.scenario.high_water);
      const elevations = finalNodes.map(point => point[1]);
      const minY = Math.min(0, ...waterLevels, ...elevations) - 4;
      const envelope = bundles.filter(Boolean).flatMap(bundle => [
        bundle.scenario.channel_roof, ...(bundle.scenario.height_cap ?? []),
      ]);
      const maxY = Math.max(10, ...elevations, ...envelope) + 4;
      cards.forEach((card, index) => paintElevation(card.preview, card.title, bundles[index], { span, minY, maxY }));
    });
    return previewJob;
  }

  let algoPreviewJob;
  function loadAlgorithmPreviews() {
    if (!algoCards.length || typeof loadAlgorithmReplay !== "function") return Promise.resolve();
    algoPreviewJob ??= Promise.allSettled(algoCards.map(card => loadAlgorithmReplay(card.key))).then(results => {
      const bundles = results.map(result => result.status === "fulfilled" ? result.value : null);
      const finalNodes = bundles.flatMap(bundle => bundle?.frames?.at(-1)?.nodes ?? []);
      const waterLevels = bundles.filter(Boolean).map(bundle => bundle.scenario.high_water);
      const elevations = finalNodes.map(point => point[1]);
      const minY = Math.min(0, ...waterLevels, ...elevations) - 4;
      const envelope = bundles.filter(Boolean).flatMap(bundle => [
        bundle.scenario.channel_roof, ...(bundle.scenario.height_cap ?? []),
      ]);
      const maxY = Math.max(10, ...elevations, ...envelope) + 4;
      algoCards.forEach((card, index) => paintElevation(card.preview, card.title, bundles[index], { span, minY, maxY }));
    });
    return algoPreviewJob;
  }

  function setView(view) {
    const isDesign = view === "designs";
    subtitle.textContent = isDesign
      ? "Final designs at a shared elevation scale · Orange dashed line shows the height limit"
      : [flagship, "Archived 5-algorithm benchmark", "Equal FEA budgets per seed"].filter(Boolean).join(" · ");
    designs.classList.toggle("hidden", !isDesign);
    algorithmsEl.classList.toggle("hidden", isDesign);
    modes.querySelectorAll("button").forEach(button => {
      const active = view === button.dataset.comparison;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    });
    if (isDesign && inView) void loadPreviews();
    if (!isDesign) void loadAlgorithmPreviews();
  }

  modes.addEventListener("click", event => {
    const button = event.target.closest("[data-comparison]");
    if (button) setView(button.dataset.comparison);
  });
  setView("designs");
  const observer = new IntersectionObserver(([entry]) => {
    if (!entry.isIntersecting) return;
    inView = true;
    observer.disconnect();
    if (!designs.classList.contains("hidden")) void loadPreviews();
  });
  observer.observe(panel);
}
