import { BRACING_COLOR, DEFAULT_CAMERA, drawBridge3D } from "./bridge-3d.js";
import { mountComparison } from "./comparison.js";

(() => {
  "use strict";

  const DEFAULT_CONSTRAINT_NAMES = [
    "Stress",
    "Euler",
    "Displacement",
    "Ship clearance",
    "Height envelope",
    "Road grade",
    "Grade change",
    "Deck elevation",
    "Min upper depth",
    "Min lower depth",
    "Water freeboard",
    "Road crown",
  ];

  const PLAY_SPEEDS_MS = [1800, 1050, 520];
  const PLAY_SPEED_LABELS = ["0.5x", "1.0x", "2.0x"];
  const PLOT_FONT = "'Segoe UI', system-ui, sans-serif";
  const DEFAULT_HEIGHT_LIMIT = 96;
  const PALETTE = {
    text: "#edf2fa",
    muted: "#a7b1c0",
    grid: "#252d38",
    edge: "#424d5f",
    blue: "#6d9dff",
    neutral: "#8997ab",
    channel: "#72c2dd",
    ok: "#53ff59",
    warn: "#eeff53",
    bad: "#ff6039",
    badText: "#ff9b85",
  };

  const state = {
    cases: [],
    caseMap: {},
    spec: null,
    econModel: {
      steel_usd_per_tonne: 3500.0,
      idr_per_usd: 16000.0,
      co2_tonnes_per_steel_tonne: 1.85,
      car_co2_tonnes_per_year: 4.6,
    },
    defaultGaConfig: {
      seed: 2027,
      population: 64,
      generations: 250,
      crossover_rate: 0.65,
      tournament_k: 3,
    },
    constraintNames: DEFAULT_CONSTRAINT_NAMES.slice(),
    algorithms: [],
    replayCache: {},
    algorithmReplayCache: {},

    activeCaseKey: "pulau_laut_crossing",
    activeAlgorithmKey: null,
    mode: "replay", // "replay" | "live"
    lang: "en", // "en" | "id"
    colorMode: "structure", // "structure" | "utilization" | "diameter"
    views: { replay: "2d", live: "2d" },
    camera: { ...DEFAULT_CAMERA },

    frameIdx: 0,
    playing: false,
    speedIdx: 1,
    playTimer: null,

    editedParams: null, // { scenario: {...}, ga_config: {...} } for active case

    live: {
      status: "idle", // "idle" | "running" | "cancelling" | "completed" | "cancelled" | "error"
      runId: null,
      caseKey: null,
      algorithm: "structured_ga",
      algorithmLabel: "Structured GA",
      eventSource: null,
      history: [],
      latestEvent: null,
      donePayload: null,
      errorMsg: null,
      scenario: null,
      gaConfig: null,
    },

    rafPending: false,
  };

  // DOM References
  const dom = {
    caseTabs: document.getElementById("caseTabs"),
    modeReplayBtn: document.getElementById("modeReplayBtn"),
    modeLiveBtn: document.getElementById("modeLiveBtn"),
    langEnBtn: document.getElementById("langEnBtn"),
    langIdBtn: document.getElementById("langIdBtn"),
    runStatusBadge: document.getElementById("runStatusBadge"),

    kpiStatusVal: document.getElementById("kpiStatusVal"),
    kpiStatusSub: document.getElementById("kpiStatusSub"),
    kpiMassVal: document.getElementById("kpiMassVal"),
    kpiMassSub: document.getElementById("kpiMassSub"),
    kpiCostVal: document.getElementById("kpiCostVal"),
    kpiCostSub: document.getElementById("kpiCostSub"),
    kpiCo2Val: document.getElementById("kpiCo2Val"),
    kpiCo2Sub: document.getElementById("kpiCo2Sub"),
    kpiClearanceVal: document.getElementById("kpiClearanceVal"),
    kpiClearanceSub: document.getElementById("kpiClearanceSub"),
    kpiCrownVal: document.getElementById("kpiCrownVal"),
    kpiCrownSub: document.getElementById("kpiCrownSub"),

    stageCaseSubtitle: document.getElementById("stageCaseSubtitle"),
    telemetryTitle: document.getElementById("telemetryTitle"),
    telemetryLocation: document.getElementById("telemetryLocation"),
    stageGeneration: document.getElementById("stageGeneration"),
    stageMembers: document.getElementById("stageMembers"),
    stageClearance: document.getElementById("stageClearance"),
    stageFeasibility: document.getElementById("stageFeasibility"),
    viewModeGroup: document.getElementById("viewModeGroup"),
    cameraControls: document.getElementById("cameraControls"),
    zoomOutBtn: document.getElementById("zoomOutBtn"),
    zoomInBtn: document.getElementById("zoomInBtn"),
    resetCameraBtn: document.getElementById("resetCameraBtn"),
    colorModeGroup: document.getElementById("colorModeGroup"),
    canvasLegend: document.getElementById("canvasLegend"),
    trussCanvas: document.getElementById("trussCanvas"),

    replayControls: document.getElementById("replayControls"),
    algoReplayBar: document.getElementById("algoReplayBar"),
    algoReplayPills: document.getElementById("algoReplayPills"),
    exitAlgoReplayBtn: document.getElementById("exitAlgoReplayBtn"),
    liveControls: document.getElementById("liveControls"),
    playPauseBtn: document.getElementById("playPauseBtn"),
    prevFrameBtn: document.getElementById("prevFrameBtn"),
    nextFrameBtn: document.getElementById("nextFrameBtn"),
    speedBtn: document.getElementById("speedBtn"),
    frameScrubber: document.getElementById("frameScrubber"),
    milestonePills: document.getElementById("milestonePills"),

    startLiveBtn: document.getElementById("startLiveBtn"),
    cancelLiveBtn: document.getElementById("cancelLiveBtn"),
    resetDefaultsBtn: document.getElementById("resetDefaultsBtn"),
    liveProgressBar: document.getElementById("liveProgressBar"),
    liveProgressFill: document.getElementById("liveProgressFill"),
    liveProgressText: document.getElementById("liveProgressText"),

    convergenceSubtitle: document.getElementById("convergenceSubtitle"),
    convergenceSvg: document.getElementById("convergenceSvg"),
    constraintsSubtitle: document.getElementById("constraintsSubtitle"),
    constraintsSvg: document.getElementById("constraintsSvg"),

    narrativeTitle: document.getElementById("narrativeTitle"),
    narrativeLocation: document.getElementById("narrativeLocation"),
    narrativeLangBadge: document.getElementById("narrativeLangBadge"),
    narrativeText: document.getElementById("narrativeText"),
    disclaimerText: document.getElementById("disclaimerText"),

    paramErrorBanner: document.getElementById("paramErrorBanner"),
    inputs: {
      algorithm: document.getElementById("param_algorithm"),
      entry: document.getElementById("param_entry"),
      exit: document.getElementById("param_exit"),
      high_water: document.getElementById("param_high_water"),
      ship_height: document.getElementById("param_ship_height"),
      ship_margin: document.getElementById("param_ship_margin"),
      channel_start: document.getElementById("param_channel_start"),
      channel_end: document.getElementById("param_channel_end"),
      ceiling_offset: document.getElementById("param_ceiling_offset"),
      road_crown_min: document.getElementById("param_road_crown_min"),
      seed: document.getElementById("param_seed"),
      population: document.getElementById("param_population"),
      generations: document.getElementById("param_generations"),
      crossover_rate: document.getElementById("param_crossover_rate"),
      tournament_k: document.getElementById("param_tournament_k"),
    },

    breakdownSubtitle: document.getElementById("breakdownSubtitle"),
    groupMassBody: document.getElementById("groupMassBody"),
    clearanceBody: document.getElementById("clearanceBody"),
  };

  // Utility helpers
  function isFiniteNum(v) {
    return typeof v === "number" && Number.isFinite(v);
  }

  function safeNum(v, fallback = 0) {
    const n = Number(v);
    return Number.isFinite(n) ? n : fallback;
  }

  function formatInt(v) {
    if (!isFiniteNum(v)) return "—";
    return Math.round(v).toLocaleString("en-US");
  }

  function formatMass(v) {
    if (!isFiniteNum(v)) return "—";
    return `${v.toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} t`;
  }

  function formatSignedM(v, digits = 2) {
    if (!isFiniteNum(v)) return "—";
    const sign = v >= 0 ? "+" : "";
    return `${sign}${v.toFixed(digits)} m`;
  }

  function formatViolation(v) {
    if (v == null || !Number.isFinite(v)) return "inf";
    if (v <= 0) return "0";
    if (v < 0.01) return v.toExponential(2);
    return v.toFixed(2);
  }

  function cloneCaseDefaults(caseKey) {
    const c = state.caseMap[caseKey];
    const sc = c ? c.scenario : {};
    const ga = state.defaultGaConfig;
    return {
      algorithm: "structured_ga",
      scenario: {
        entry: Number(sc.entry ?? 30),
        exit: Number(sc.exit ?? 30),
        high_water: Number(sc.high_water ?? 3),
        ship_height: Number(sc.ship_height ?? 20),
        ship_margin: Number(sc.ship_margin ?? 2),
        channel: Array.isArray(sc.channel) ? [Number(sc.channel[0]), Number(sc.channel[1])] : [110, 230],
        ceiling_offset: Number(sc.ceiling_offset ?? 0),
        road_crown_min: Number(sc.road_crown_min ?? 5),
      },
      ga_config: {
        seed: Number(ga.seed ?? 2027),
        population: Number(ga.population ?? 64),
        generations: Number(ga.generations ?? 250),
        crossover_rate: Number(ga.crossover_rate ?? 0.65),
        tournament_k: Number(ga.tournament_k ?? 3),
      },
    };
  }

  function writeParamsToInputs(params) {
    const sc = params.scenario;
    const ga = params.ga_config;
    if (dom.inputs.algorithm) {
      dom.inputs.algorithm.value = params.algorithm || "structured_ga";
    }
    dom.inputs.entry.value = String(sc.entry);
    dom.inputs.exit.value = String(sc.exit);
    dom.inputs.high_water.value = String(sc.high_water);
    dom.inputs.ship_height.value = String(sc.ship_height);
    dom.inputs.ship_margin.value = String(sc.ship_margin);
    dom.inputs.channel_start.value = String(sc.channel[0]);
    dom.inputs.channel_end.value = String(sc.channel[1]);
    dom.inputs.ceiling_offset.value = String(sc.ceiling_offset);
    dom.inputs.road_crown_min.value = String(sc.road_crown_min);

    dom.inputs.seed.value = String(ga.seed);
    dom.inputs.population.value = String(ga.population);
    dom.inputs.generations.value = String(ga.generations);
    dom.inputs.crossover_rate.value = String(ga.crossover_rate);
    dom.inputs.tournament_k.value = String(ga.tournament_k);
  }

  function syncParamsFromInputs() {
    if (!state.editedParams) {
      state.editedParams = cloneCaseDefaults(state.activeCaseKey);
    }
    const sc = state.editedParams.scenario;
    const ga = state.editedParams.ga_config;
    if (dom.inputs.algorithm) {
      state.editedParams.algorithm = dom.inputs.algorithm.value || "structured_ga";
    }

    const readVal = (el) => {
      const raw = el.value.trim();
      if (raw === "") return NaN;
      return Number(raw);
    };

    sc.entry = readVal(dom.inputs.entry);
    sc.exit = readVal(dom.inputs.exit);
    sc.high_water = readVal(dom.inputs.high_water);
    sc.ship_height = readVal(dom.inputs.ship_height);
    sc.ship_margin = readVal(dom.inputs.ship_margin);
    sc.channel = [readVal(dom.inputs.channel_start), readVal(dom.inputs.channel_end)];
    sc.ceiling_offset = readVal(dom.inputs.ceiling_offset);
    sc.road_crown_min = readVal(dom.inputs.road_crown_min);

    ga.seed = readVal(dom.inputs.seed);
    ga.population = readVal(dom.inputs.population);
    ga.generations = readVal(dom.inputs.generations);
    ga.crossover_rate = readVal(dom.inputs.crossover_rate);
    ga.tournament_k = readVal(dom.inputs.tournament_k);
  }

  function showParamError(msg) {
    if (!msg) {
      dom.paramErrorBanner.textContent = "";
      dom.paramErrorBanner.classList.add("hidden");
    } else {
      dom.paramErrorBanner.textContent = msg;
      dom.paramErrorBanner.classList.remove("hidden");
    }
  }

  function setInputsDisabled(disabled) {
    const algo = (state.editedParams && state.editedParams.algorithm) || (dom.inputs.algorithm && dom.inputs.algorithm.value) || "structured_ga";
    const isGa = algo === "structured_ga";
    Object.entries(dom.inputs).forEach(([key, el]) => {
      if (!el) return;
      if (!disabled && (key === "crossover_rate" || key === "tournament_k")) {
        el.disabled = !isGa;
      } else {
        el.disabled = Boolean(disabled);
      }
    });
  }

  function buildScenarioForRender(baseScenario, overrideParams) {
    const base = baseScenario || {};
    const ov = overrideParams || {};
    const entry = Number.isFinite(ov.entry) ? ov.entry : Number(base.entry ?? 30);
    const exit = Number.isFinite(ov.exit) ? ov.exit : Number(base.exit ?? 30);
    const high_water = Number.isFinite(ov.high_water) ? ov.high_water : Number(base.high_water ?? 3);
    const ship_height = Number.isFinite(ov.ship_height) ? ov.ship_height : Number(base.ship_height ?? 20);
    const ship_margin = Number.isFinite(ov.ship_margin) ? ov.ship_margin : Number(base.ship_margin ?? 2);
    const channel =
      Array.isArray(ov.channel) && ov.channel.length === 2 && Number.isFinite(ov.channel[0]) && Number.isFinite(ov.channel[1])
        ? ov.channel
        : Array.isArray(base.channel)
        ? base.channel
        : [110, 230];
    const ceiling_offset = Number.isFinite(ov.ceiling_offset) ? ov.ceiling_offset : Number(base.ceiling_offset ?? 0);
    const road_crown_min = Number.isFinite(ov.road_crown_min) ? ov.road_crown_min : Number(base.road_crown_min ?? 5);

    const baseCap = (state.spec && Array.isArray(state.spec.base_height_cap))
      ? state.spec.base_height_cap
      : Array(state.spec?.height_x?.length ?? 7).fill(DEFAULT_HEIGHT_LIMIT);
    const height_cap = baseCap.map((v) => Number(v) + ceiling_offset);

    return {
      ...base,
      entry,
      exit,
      high_water,
      ship_height,
      ship_margin,
      channel,
      ceiling_offset,
      road_crown_min,
      required_clearance: ship_height + ship_margin,
      channel_roof: high_water + ship_height + ship_margin,
      height_cap,
    };
  }

  function normalizeConvergenceRow(row) {
    if (!row || typeof row !== "object") return null;
    const gen = Number(row.generation);
    const bestViolRaw =
      row.violation !== undefined
        ? row.violation
        : row.best_violation !== undefined
        ? row.best_violation
        : row["best violation"];
    const bestMassRaw =
      row.mass_t !== undefined
        ? row.mass_t
        : row.best_mass_t !== undefined
        ? row.best_mass_t
        : row["best mass (t)"];
    const bestFeasRaw =
      row.best_feasible_mass_t !== undefined
        ? row.best_feasible_mass_t
        : row["best feasible mass (t)"];
    const feasibleRaw = row.feasible;
    const feasible = typeof feasibleRaw === "boolean" ? feasibleRaw : String(feasibleRaw).toLowerCase() === "true";

    const toFiniteOrNull = (val) => {
      if (val === null || val === undefined || val === "") return null;
      const n = Number(val);
      return Number.isFinite(n) ? n : null;
    };

    return {
      generation: Number.isFinite(gen) ? gen : 0,
      violation: toFiniteOrNull(bestViolRaw),
      best_mass_t: toFiniteOrNull(bestMassRaw),
      best_feasible_mass_t: toFiniteOrNull(bestFeasRaw),
      feasible,
    };
  }

  // Playback / Live Lifecycle Control
  function stopPlayback() {
    state.playing = false;
    if (state.playTimer !== null) {
      clearInterval(state.playTimer);
      state.playTimer = null;
    }
    dom.playPauseBtn.textContent = "Play";
  }

  function closeEventSource() {
    const es = state.live.eventSource;
    state.live.eventSource = null;
    if (es) {
      try {
        es.close();
      } catch (_err) {
        // Ignore close errors
      }
    }
  }

  function isLiveRunning() {
    return state.live.status === "running" || state.live.status === "cancelling";
  }

  // Color ramps
  function utilColor(u) {
    if (!isFiniteNum(u)) return PALETTE.neutral;
    const t = Math.max(0, Math.min(1, u));
    return t <= 0.65
      ? mixColors(PALETTE.ok, PALETTE.warn, t / 0.65)
      : mixColors(PALETTE.warn, PALETTE.bad, (t - 0.65) / 0.35);
  }

  const DIAMETER_RAMP = [[324, "#76e0f6"], [914, PALETTE.blue], [1830, "#c390ff"]];

  function mixColors(start, end, fraction) {
    const channels = [1, 3, 5].map(i => {
      const a = Number.parseInt(start.slice(i, i + 2), 16);
      const b = Number.parseInt(end.slice(i, i + 2), 16);
      return Math.round(a + (b - a) * fraction);
    });
    return `rgb(${channels.join(",")})`;
  }

  function memberColor(frame, index) {
    if (state.colorMode === "utilization") return utilColor(frame.util?.[index]);
    if (state.colorMode === "diameter") {
      const diameter = Math.min(1830, Math.max(324, safeNum(frame.diam_mm?.[index], 324)));
      const [from, to] = diameter <= 914 ? DIAMETER_RAMP.slice(0, 2) : DIAMETER_RAMP.slice(1);
      return mixColors(from[1], to[1], (diameter - from[0]) / (to[0] - from[0]));
    }
    return frame.feasible ? PALETTE.blue : PALETTE.neutral;
  }

  // Structural canvas
  function drawPill(ctx, text, cx, cy, opts = {}) {
    const font = opts.font || `600 11px ${PLOT_FONT}`;
    const padX = opts.padX ?? 8;
    const h = opts.height ?? 22;
    const bg = opts.bg || "#1a2330";
    const border = opts.border || PALETTE.edge;
    const color = opts.color || PALETTE.text;
    const align = opts.align || "center";

    ctx.save();
    ctx.font = font;
    const textW = ctx.measureText(text).width;
    const w = textW + padX * 2;
    let x = cx - w / 2;
    if (align === "left") x = cx;
    else if (align === "right") x = cx - w;
    const y = cy - h / 2;

    ctx.fillStyle = bg;
    ctx.strokeStyle = border;
    ctx.lineWidth = opts.lineWidth ?? 1.2;
    ctx.beginPath();
    if (typeof ctx.roundRect === "function") {
      ctx.roundRect(x, y, w, h, 5);
    } else {
      ctx.rect(x, y, w, h);
    }
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = color;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, x + w / 2, y + h / 2 + 0.5);
    ctx.restore();
    return { x, y, w, h };
  }

  let displayedFrame = null;

  function showFrame(scenario, frame, preview = false) {
    displayedFrame = { scenario, frame, preview };
    paintViewport();
  }

  function paintViewport() {
    if (!displayedFrame) return;
    const { scenario, frame, preview } = displayedFrame;
    const canvas = dom.trussCanvas;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const W = canvas.clientWidth;
    const H = canvas.clientHeight;
    if (W < 40 || H < 40) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const targetW = Math.round(W * dpr);
    const targetH = Math.round(H * dpr);
    if (canvas.width !== targetW || canvas.height !== targetH) {
      canvas.width = targetW;
      canvas.height = targetH;
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);

    const span = state.spec?.span ?? 320;
    const deckThickness = state.spec?.deck_thickness ?? 1.2;
    const is3D = state.views[state.mode] === "3d";
    const viewTitle = is3D ? "3D presentation of the 2D model" : "2D engineering elevation";
    const annotation = preview ? " · Replay preview" : frame?.generation === 0 ? " · Best initial candidate" : "";
    dom.stageCaseSubtitle.textContent = viewTitle + annotation;
    dom.stageGeneration.textContent = isFiniteNum(frame?.generation) ? `Gen ${frame.generation}` : "—";
    dom.stageMembers.textContent = isFiniteNum(frame?.active_members) ? formatInt(frame.active_members) : "—";
    dom.stageClearance.textContent = isFiniteNum(frame?.min_clearance_m) ? `${frame.min_clearance_m.toFixed(2)} m` : "—";
    dom.stageFeasibility.classList.toggle("hidden", !frame);
    if (frame) {
      dom.stageFeasibility.dataset.feasible = String(frame.feasible);
      dom.stageFeasibility.textContent = frame.feasible
        ? "Feasible (12/12)"
        : `Infeasible (V=${frame.violation_str || formatViolation(frame.violation)})`;
    }
    if (is3D) {
      drawBridge3D(ctx, W, H, scenario, frame, {
        span, deckThickness, camera: state.camera, memberColor, channelColor: PALETTE.channel,
      });
    } else {
      drawElevation(ctx, W, H, scenario, frame, span, deckThickness);
    }
  }

  function drawElevation(ctx, W, H, scenario, frame, span, deckThickness) {
    const compact = W < 620;
    const heightX = (state.spec && Array.isArray(state.spec.height_x))
      ? state.spec.height_x
      : [0, 60, 120, 180, 240, 280, 320];
    const caps = Array.isArray(scenario.height_cap)
      ? scenario.height_cap
      : heightX.map(() => DEFAULT_HEIGHT_LIMIT);

    const nodes = frame && Array.isArray(frame.nodes) ? frame.nodes : [];
    const maxNodeY = nodes.length ? Math.max(...nodes.map((p) => safeNum(p[1], 0))) : 75;
    const maxCap = caps.length ? Math.max(...caps) : 96;

    const xMin = -8;
    const xMax = span + 8;
    const yMin = Math.min(-4, scenario.high_water - 6);
    const yMax = Math.max(maxCap + 11, maxNodeY + 8, 108);

    const padL = compact ? 44 : 58;
    const padR = compact ? 14 : 24;
    const padT = compact ? 29 : 18;
    const padB = compact ? 31 : 32;
    const availW = W - padL - padR;
    const availH = H - padT - padB;
    const dataW = xMax - xMin;
    const dataH = yMax - yMin;

    // Preserve true 1:1 metric aspect ratio cleanly centered in the plot area
    const scale = Math.min(availW / dataW, availH / dataH);
    const plotW = dataW * scale;
    const plotH = dataH * scale;
    const plotX0 = padL + (availW - plotW) * 0.5;
    const plotY0 = padT + (availH - plotH) * 0.46;

    const sx = (x) => plotX0 + (x - xMin) * scale;
    const sy = (y) => plotY0 + (yMax - y) * scale;

    // Clipped plot region for background fills, envelopes, and structure
    ctx.save();
    ctx.beginPath();
    ctx.rect(plotX0, plotY0, plotW, plotH);
    ctx.clip();

    // Grid
    ctx.strokeStyle = PALETTE.grid;
    ctx.lineWidth = 1;
    for (let gx = 0; gx <= span; gx += 40) {
      const px = sx(gx);
      ctx.beginPath();
      ctx.moveTo(px, plotY0);
      ctx.lineTo(px, plotY0 + plotH);
      ctx.stroke();
    }
    const yTickStep = yMax - yMin > 130 ? 30 : 20;
    for (let gy = 0; gy <= yMax; gy += yTickStep) {
      const py = sy(gy);
      ctx.beginPath();
      ctx.moveTo(plotX0, py);
      ctx.lineTo(plotX0 + plotW, py);
      ctx.stroke();
    }

    // Water fill + HHWL line
    const yWaterTop = sy(scenario.high_water);
    const yWaterBot = sy(yMin);
    ctx.fillStyle = "#17293d";
    ctx.fillRect(plotX0, yWaterTop, plotW, Math.max(0, yWaterBot - yWaterTop));
    ctx.strokeStyle = "#548abb";
    ctx.lineWidth = 1.8;
    ctx.beginPath();
    ctx.moveTo(plotX0, yWaterTop);
    ctx.lineTo(plotX0 + plotW, yWaterTop);
    ctx.stroke();

    // Airspace / Height Envelope exclusion polygon
    ctx.fillStyle = "rgba(255, 96, 57, 0.07)";
    ctx.beginPath();
    ctx.moveTo(sx(heightX[0]), sy(yMax));
    for (let i = 0; i < heightX.length; i++) {
      ctx.lineTo(sx(heightX[i]), sy(caps[i]));
    }
    ctx.lineTo(sx(heightX[heightX.length - 1]), sy(yMax));
    ctx.closePath();
    ctx.fill();

    ctx.strokeStyle = PALETTE.bad;
    ctx.setLineDash([7, 4]);
    ctx.lineWidth = 2.0;
    ctx.beginPath();
    for (let i = 0; i < heightX.length; i++) {
      const px = sx(heightX[i]);
      const py = sy(caps[i]);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.stroke();
    ctx.setLineDash([]);

    // Shipping Channel shaded box
    const chL = safeNum(scenario.channel && scenario.channel[0], 110);
    const chR = safeNum(scenario.channel && scenario.channel[1], 230);
    const chRoof = safeNum(scenario.channel_roof, scenario.high_water + 22);
    const chLeftPx = sx(Math.min(chL, chR));
    const chRightPx = sx(Math.max(chL, chR));
    const chWidthPx = Math.max(2, chRightPx - chLeftPx);
    const chTopPx = sy(chRoof);
    const chBotPx = sy(scenario.high_water);
    const chHeightPx = Math.max(2, chBotPx - chTopPx);

    ctx.fillStyle = "rgba(65, 142, 183, 0.16)";
    ctx.fillRect(chLeftPx, chTopPx, chWidthPx, chHeightPx);
    ctx.strokeStyle = PALETTE.channel;
    ctx.lineWidth = 1.4;
    ctx.strokeRect(chLeftPx, chTopPx, chWidthPx, chHeightPx);
    ctx.setLineDash([5, 4]);
    ctx.lineWidth = 2.0;
    ctx.beginPath();
    ctx.moveTo(chLeftPx, chTopPx);
    ctx.lineTo(chRightPx, chTopPx);
    ctx.stroke();
    ctx.setLineDash([]);

    // Channel text centered inside box
    if (chWidthPx >= 66 && chHeightPx >= 16) {
      ctx.save();
      ctx.fillStyle = "#a2d9ec";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      const chCenterX = (chLeftPx + chRightPx) / 2;
      const chCenterY = (chTopPx + chBotPx) / 2;
      const chSpan = Math.abs(chR - chL);
      if (chHeightPx >= 42 && chWidthPx >= 210) {
        ctx.font = `700 11.5px ${PLOT_FONT}`;
        ctx.fillText(`SHIPPING CHANNEL (${chSpan.toFixed(0)} m · min roof +${chRoof.toFixed(1)} m)`, chCenterX, chCenterY - 8);
        ctx.font = `600 10.5px ${PLOT_FONT}`;
        ctx.fillText(`${scenario.ship_height.toFixed(0)} m vessel + ${scenario.ship_margin.toFixed(0)} m safety buffer`, chCenterX, chCenterY + 8);
      } else {
        ctx.font = `700 10.5px ${PLOT_FONT}`;
        ctx.fillText(`Roof +${chRoof.toFixed(1)} m`, chCenterX, chCenterY, chWidthPx - 6);
      }
      ctx.restore();
    }

    // Straight endpoint baseline chord
    ctx.strokeStyle = PALETTE.neutral;
    ctx.lineWidth = 1.3;
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(sx(0), sy(scenario.entry));
    ctx.lineTo(sx(span), sy(scenario.exit));
    ctx.stroke();
    ctx.setLineDash([]);

    // Left & right abutment piers & triangles
    const drawAbutment = (xM, elevM) => {
      const ax = sx(xM);
      const ayTop = sy(elevM);
      const ayBot = sy(Math.min(scenario.high_water, elevM - 2));
      ctx.strokeStyle = PALETTE.neutral;
      ctx.lineWidth = 3.2;
      ctx.beginPath();
      ctx.moveTo(ax, ayBot);
      ctx.lineTo(ax, ayTop + 8);
      ctx.stroke();

      ctx.fillStyle = PALETTE.muted;
      ctx.beginPath();
      ctx.moveTo(ax, ayTop + 1);
      ctx.lineTo(ax - 6, ayTop + 11);
      ctx.lineTo(ax + 6, ayTop + 11);
      ctx.closePath();
      ctx.fill();
    };
    drawAbutment(0, scenario.entry);
    drawAbutment(span, scenario.exit);

    // Truss members
    if (frame && Array.isArray(frame.edges) && nodes.length > 0) {
      const edges = frame.edges;
      const diams = Array.isArray(frame.diam_mm) ? frame.diam_mm : [];
      ctx.lineCap = "round";

      for (let i = 0; i < edges.length; i++) {
        const [a, b] = edges[i];
        const p = nodes[a];
        const q = nodes[b];
        if (!p || !q) continue;

        const diameter = safeNum(diams[i], 610);
        ctx.strokeStyle = memberColor(frame, i);
        ctx.lineWidth = (compact ? 0.62 : 0.88) + (compact ? 1.5 : 2.7) * diameter / 1830;
        ctx.beginPath();
        ctx.moveTo(sx(p[0]), sy(p[1]));
        ctx.lineTo(sx(q[0]), sy(q[1]));
        ctx.stroke();
      }
    }

    // Road deck + deck thickness shadow
    const deck = frame && Array.isArray(frame.deck) ? frame.deck : [];
    if (deck.length > 1) {
      ctx.strokeStyle = PALETTE.neutral;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      deck.forEach((pt, i) => {
        const px = sx(pt[0]);
        const py = sy(pt[1] - deckThickness);
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      ctx.stroke();

      ctx.strokeStyle = PALETTE.text;
      ctx.lineWidth = compact ? 1.8 : 2.8;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      ctx.beginPath();
      deck.forEach((pt, i) => {
        const px = sx(pt[0]);
        const py = sy(pt[1]);
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      ctx.stroke();
    }

    // Nodes
    if (nodes.length > 0) {
      const nDeck = deck.length || 33;
      for (let i = 0; i < nodes.length; i++) {
        const pt = nodes[i];
        ctx.fillStyle = i < nDeck ? PALETTE.text : PALETTE.muted;
        ctx.beginPath();
        ctx.arc(sx(pt[0]), sy(pt[1]), i < nDeck ? (compact ? 1.35 : 2.0) : (compact ? 1.1 : 1.65), 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // Labels inside clipped plot area (positioned so they never collide with channel or truss)
    // 1. HHWL badge at left
    const hhwlBadgeY = scenario.entry - scenario.high_water > 12 ? yWaterTop - 13 : yWaterTop + 14;
    if (!compact) drawPill(ctx, `HHWL ${formatSignedM(scenario.high_water, 1)}`, plotX0 + 10, hhwlBadgeY, {
      align: "left",
      height: 19,
      padX: 7,
      font: `700 10.5px ${PLOT_FONT}`,
      bg: "#172739",
      border: "#548abb",
      color: "#a7d0f9",
    });

    // 2. Entry / Exit elevation labels (kept clear of shipping channel box)
    const entryLabelY = sy(Math.max(scenario.high_water + 6.5, scenario.entry - 11));
    const exitLabelY = sy(Math.max(scenario.high_water + 6.5, scenario.exit - 11));
    if (!compact) drawPill(ctx, `Entry ${formatSignedM(scenario.entry, 0)}`, sx(4), entryLabelY, {
      align: "left",
      height: 19,
      padX: 7,
      font: `600 10.5px ${PLOT_FONT}`,
      border: PALETTE.edge,
    });
    if (!compact) drawPill(ctx, `Exit ${formatSignedM(scenario.exit, 0)}`, sx(span - 4), exitLabelY, {
      align: "right",
      height: 19,
      padX: 7,
      font: `600 10.5px ${PLOT_FONT}`,
      border: PALETTE.edge,
    });

    // 3. Height Envelope badge in top-right exclusion area
    const flatCap = caps.length && caps.every(cap => cap === caps[0]) ? caps[0] : null;
    const envelopeLabel = flatCap === null ? "HEIGHT ENVELOPE" : `HEIGHT ENVELOPE ${formatSignedM(flatCap, 1)}`;
    if (!compact) drawPill(ctx, envelopeLabel, plotX0 + plotW - 5, plotY0 + 11, {
      align: "right",
      height: 20,
      padX: 8,
      font: `700 10.5px ${PLOT_FONT}`,
      bg: "#322523",
      border: PALETTE.bad,
      color: PALETTE.badText,
    });

    // Road crown callout.
    if (!compact && deck.length > 0 && isFiniteNum(frame?.crown_m)) {
      const midIdx = Math.floor(deck.length / 2);
      const midPt = deck[midIdx];
      const crownVal = safeNum(frame.crown_m, 0);
      const crownText = `Road Crown: ${crownVal >= 0 ? "+" : ""}${crownVal.toFixed(2)} m`;

      // Estimate upper chord elevation near midspan so pill sits cleanly above arch or in open bay
      let upperMidY = midPt[1] + 22;
      if (nodes.length >= deck.length * 2) {
        const upperNodesMid = nodes.slice(deck.length, deck.length * 2).filter((p) => p[0] >= 110 && p[0] <= 210);
        if (upperNodesMid.length) {
          upperMidY = Math.max(...upperNodesMid.map((p) => p[1]));
        }
      }
      const capAtMid = caps.length ? caps[Math.floor(caps.length / 2)] : 96;
      let targetLabelY;
      if (upperMidY + 12 < capAtMid - 4) {
        targetLabelY = sy(upperMidY + 8);
      } else {
        targetLabelY = sy(midPt[1] + 14);
      }
      targetLabelY = Math.max(plotY0 + 40, Math.min(plotY0 + plotH - 28, targetLabelY));
      const midXpx = sx(midPt[0]);
      const midYpx = sy(midPt[1]);

      ctx.strokeStyle = PALETTE.muted;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(midXpx, targetLabelY + (targetLabelY < midYpx ? 11 : -11));
      ctx.lineTo(midXpx, midYpx + (targetLabelY < midYpx ? -4 : 4));
      ctx.stroke();

      drawPill(ctx, crownText, midXpx, targetLabelY, {
        align: "center",
        height: 22,
        padX: 9,
        font: `700 11px ${PLOT_FONT}`,
        bg: "#1d2837",
        border: PALETTE.edge,
        color: PALETTE.text,
      });
    }

    ctx.restore(); // End clipped plot

    // Plot border
    ctx.strokeStyle = PALETTE.edge;
    ctx.lineWidth = 1.2;
    ctx.strokeRect(plotX0, plotY0, plotW, plotH);

    // Axis ticks (strictly non-overlapping outside plot area)
    ctx.fillStyle = PALETTE.muted;
    ctx.font = `600 11px ${PLOT_FONT}`;
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    for (let gx = 0; gx <= span; gx += compact ? 80 : 40) {
      ctx.fillText(`${gx} m`, sx(gx), plotY0 + plotH + 8);
    }

    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (let gy = 0; gy <= yMax; gy += yTickStep) {
      const py = sy(gy);
      if (py >= plotY0 + 6 && py <= plotY0 + plotH - 6) {
        ctx.fillText(`${gy} m`, plotX0 - 8, py);
      }
    }

    // Y-axis title rotated cleanly
    ctx.save();
    ctx.translate(12, plotY0 + plotH / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = PALETTE.neutral;
    ctx.font = `600 10.5px ${PLOT_FONT}`;
    if (!compact) ctx.fillText("Elevation (m)", 0, 0);
    ctx.restore();

    if (compact) {
      ctx.fillStyle = PALETTE.text;
      ctx.font = `10px ${PLOT_FONT}`;
      ctx.textAlign = "left";
      ctx.textBaseline = "bottom";
      const captionY = plotY0 - 7;
      ctx.fillText(`Entry ${formatSignedM(scenario.entry, 0)}`, plotX0, captionY);
      ctx.textAlign = "right";
      ctx.fillText(`Exit ${formatSignedM(scenario.exit, 0)}`, plotX0 + plotW, captionY);
      if (isFiniteNum(frame?.crown_m)) {
        ctx.textAlign = "center";
        ctx.fillText(`Crown ${formatSignedM(frame.crown_m, 2)}`, plotX0 + plotW / 2, captionY);
      }
      ctx.textAlign = "left";
      ctx.fillStyle = PALETTE.muted;
      ctx.fillText(`High water ${formatSignedM(scenario.high_water, 1)}`, plotX0, plotY0 + plotH + 31);
      if (flatCap !== null) {
        ctx.textAlign = "right";
        ctx.fillText(`Height limit ${formatSignedM(flatCap, 1)}`, plotX0 + plotW, plotY0 + plotH + 31);
      }
    }
  }

  function renderCanvasLegend() {
    let items = [];
    if (state.colorMode === "utilization") {
      items = [
        [PALETTE.ok, "Low utilization (0.0)"],
        [PALETTE.warn, "Mid (0.65)"],
        [PALETTE.bad, "Limit (1.0)"],
      ];
    } else if (state.colorMode === "diameter") {
      items = DIAMETER_RAMP.map(([diameter, color]) => [color, formatInt(diameter) + " mm"]);
    } else {
      items = [
        [PALETTE.blue, "Feasible truss"],
        [PALETTE.neutral, "Infeasible truss"],
      ];
    }
    if (state.views[state.mode] === "2d") {
      items.push([PALETTE.channel, "Shipping channel"], [PALETTE.bad, "Airspace cap"]);
    } else {
      items.push([BRACING_COLOR, "Illustrative lateral bracing"], [PALETTE.channel, "Channel clearance envelope"]);
    }
    dom.canvasLegend.innerHTML = items
      .map(
        ([col, lbl]) =>
          `<span class="legend-item"><i class="legend-swatch" style="background:${col}"></i>${lbl}</span>`
      )
      .join("");
  }

  // SVG Helpers
  function svgEl(tag, attrs = {}, textContent = null) {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined) continue;
      if (typeof v === "number" && !Number.isFinite(v)) continue;
      el.setAttribute(k, String(v));
    }
    if (textContent !== null && textContent !== undefined) {
      el.textContent = String(textContent);
    }
    return el;
  }

  // Convergence History SVG (<svg viewBox="0 0 560 250">)
  function renderConvergenceSvg(points, ffGen, currentGen, subtitle) {
    const svg = dom.convergenceSvg;
    svg.innerHTML = "";
    dom.convergenceSubtitle.textContent = subtitle;

    const W = Math.max(280, svg.clientWidth || 560);
    const H = 250;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    const padL = 54;
    const padR = 48;
    const padT = 18;
    const padB = 34;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    if (!points || points.length === 0) {
      svg.appendChild(
        svgEl(
          "text",
          {
            x: W / 2,
            y: H / 2,
            "text-anchor": "middle",
            fill: PALETTE.muted,
            "font-size": 12,
            "font-weight": 600,
          },
          "Awaiting convergence data"
        )
      );
      return;
    }

    const gens = points.map((p) => safeNum(p.generation, 0));
    const maxGenRaw = Math.max(...gens);
    const xMax = Math.max(1, maxGenRaw); // guards generations == 0

    const feasMasses = points.map((p) => p.best_feasible_mass_t).filter(isFiniteNum);
    const anyMasses = points.map((p) => p.best_mass_t).filter(isFiniteNum);
    const hasFeasibleCurve = feasMasses.length > 0;
    const massPool = hasFeasibleCurve ? feasMasses : anyMasses;

    let mMin = massPool.length ? Math.min(...massPool) : 0;
    let mMax = massPool.length ? Math.max(...massPool) : 5000;
    if (!Number.isFinite(mMin) || !Number.isFinite(mMax)) {
      mMin = 0;
      mMax = 5000;
    }
    if (mMax - mMin < 200) {
      const mid = 0.5 * (mMin + mMax);
      mMin = Math.max(0, mid - 250);
      mMax = mid + 250;
    } else {
      const margin = (mMax - mMin) * 0.1;
      mMin = Math.max(0, mMin - margin);
      mMax = mMax + margin;
    }

    const finiteViols = points.map((p) => p.violation).filter(isFiniteNum);
    const maxViolRaw = finiteViols.length ? Math.max(...finiteViols) : 1.0;
    const vMax = Math.max(1.0, maxViolRaw * 1.12); // guards constant 0.0 violation

    const xOf = (g) => padL + (Math.max(0, Math.min(xMax, safeNum(g, 0))) / xMax) * plotW;
    const yMassOf = (m) => padT + plotH - ((safeNum(m, mMin) - mMin) / (mMax - mMin)) * plotH;
    const yViolOf = (v) => padT + plotH - (Math.min(vMax, Math.max(0, safeNum(v, 0))) / vMax) * plotH;

    // Grid & axes
    for (let i = 0; i <= 4; i++) {
      const t = i / 4;
      const y = padT + plotH - t * plotH;
      svg.appendChild(svgEl("line", { x1: padL, y1: y, x2: padL + plotW, y2: y, stroke: PALETTE.grid, "stroke-width": 1 }));
      const mLbl = mMin + t * (mMax - mMin);
      svg.appendChild(
        svgEl("text", { x: padL - 7, y: y + 4, "text-anchor": "end", fill: PALETTE.blue, "font-size": 10 }, Math.round(mLbl).toLocaleString("en-US"))
      );
      const vLbl = t * vMax;
      svg.appendChild(
        svgEl("text", { x: padL + plotW + 7, y: y + 4, "text-anchor": "start", fill: PALETTE.badText, "font-size": 10 }, vLbl >= 10 ? vLbl.toFixed(0) : vLbl.toFixed(1))
      );
    }

    // X ticks
    const xTicks = maxGenRaw === 0 ? [0] : [0, Math.round(xMax * 0.25), Math.round(xMax * 0.5), Math.round(xMax * 0.75), xMax];
    const seenX = new Set();
    xTicks.forEach((gt) => {
      if (seenX.has(gt)) return;
      seenX.add(gt);
      const x = xOf(gt);
      svg.appendChild(svgEl("line", { x1: x, y1: padT, x2: x, y2: padT + plotH, stroke: PALETTE.grid, "stroke-width": 1 }));
      svg.appendChild(
        svgEl("text", { x, y: padT + plotH + 15, "text-anchor": "middle", fill: PALETTE.muted, "font-size": 10 }, gt)
      );
    });

    // Plot border
    svg.appendChild(svgEl("rect", { x: padL, y: padT, width: plotW, height: plotH, fill: "none", stroke: PALETTE.edge, "stroke-width": 1 }));

    // Axis titles (strictly English)
    svg.appendChild(
      svgEl("text", { x: padL + plotW / 2, y: H - 4, "text-anchor": "middle", fill: PALETTE.muted, "font-size": 10.5, "font-weight": 600 }, "Generation")
    );
    svg.appendChild(
      svgEl("text", { x: 13, y: padT + plotH / 2, "text-anchor": "middle", fill: PALETTE.blue, "font-size": 10, "font-weight": 600, transform: `rotate(-90 13 ${padT + plotH / 2})` }, "Best Mass (t)")
    );
    svg.appendChild(
      svgEl("text", { x: W - 11, y: padT + plotH / 2, "text-anchor": "middle", fill: PALETTE.badText, "font-size": 10, "font-weight": 600, transform: `rotate(90 ${W - 11} ${padT + plotH / 2})` }, "Violation V")
    );

    // First Feasible vertical marker
    if (isFiniteNum(ffGen) && ffGen >= 0 && ffGen <= xMax) {
      const fx = xOf(ffGen);
      svg.appendChild(
        svgEl("line", {
          x1: fx,
          y1: padT,
          x2: fx,
          y2: padT + plotH,
          stroke: PALETTE.ok,
          "stroke-width": 1.3,
          "stroke-dasharray": "4 3",
        })
      );
      const anchor = fx > padL + plotW / 2 ? "end" : "start";
      const labelX = anchor === "end" ? fx - 4 : fx + 4;
      svg.appendChild(
        svgEl("text", { x: labelX, y: padT + 12, "text-anchor": anchor, fill: "#adffb0", "font-size": 10, "font-weight": 700 }, `First Feasible (Gen ${ffGen})`)
      );
    }

    // Violation polyline (dashed red)
    const violPts = points.filter((p) => isFiniteNum(p.violation));
    if (violPts.length >= 2) {
      const d = violPts
        .map((p, idx) => `${idx === 0 ? "M" : "L"}${xOf(p.generation).toFixed(1)},${yViolOf(p.violation).toFixed(1)}`)
        .join(" ");
      svg.appendChild(
        svgEl("path", {
          d,
          fill: "none",
          stroke: PALETTE.bad,
          "stroke-width": 1.8,
          "stroke-dasharray": "5 3",
        })
      );
    } else if (violPts.length === 1) {
      svg.appendChild(
        svgEl("circle", {
          cx: xOf(violPts[0].generation),
          cy: yViolOf(violPts[0].violation),
          r: 4,
          fill: PALETTE.bad,
        })
      );
    }

    // Solid line for feasible mass and dotted line for candidate mass.
    const massPts = hasFeasibleCurve
      ? points.filter((p) => isFiniteNum(p.best_feasible_mass_t)).map((p) => ({ g: p.generation, m: p.best_feasible_mass_t }))
      : points.filter((p) => isFiniteNum(p.best_mass_t)).map((p) => ({ g: p.generation, m: p.best_mass_t }));

    if (massPts.length >= 2) {
      const d = massPts
        .map((p, idx) => `${idx === 0 ? "M" : "L"}${xOf(p.g).toFixed(1)},${yMassOf(p.m).toFixed(1)}`)
        .join(" ");
      svg.appendChild(
        svgEl("path", {
          d,
          fill: "none",
          stroke: PALETTE.blue,
          "stroke-width": hasFeasibleCurve ? 2.4 : 1.7,
          "stroke-dasharray": hasFeasibleCurve ? null : "2 3",
        })
      );
    } else if (massPts.length === 1) {
      svg.appendChild(
        svgEl("circle", {
          cx: xOf(massPts[0].g),
          cy: yMassOf(massPts[0].m),
          r: 4.5,
          fill: PALETTE.blue,
        })
      );
    }

    if (!hasFeasibleCurve) {
      svg.appendChild(
        svgEl("text", { x: padL + 8, y: padT + 14, fill: PALETTE.muted, "font-size": 10, "font-weight": 600 }, "No feasible design yet (showing best candidate mass)")
      );
    }

    // Current generation cursor
    if (isFiniteNum(currentGen)) {
      const cx = xOf(currentGen);
      svg.appendChild(
        svgEl("line", {
          x1: cx,
          y1: padT,
          x2: cx,
          y2: padT + plotH,
          stroke: "#bdd3ff",
          "stroke-width": 1.4,
        })
      );
      const curPt = points.find((p) => p.generation === currentGen) || points[points.length - 1];
      if (curPt) {
        const mVal = hasFeasibleCurve ? curPt.best_feasible_mass_t : curPt.best_mass_t;
        if (isFiniteNum(mVal)) {
          svg.appendChild(svgEl("circle", { cx, cy: yMassOf(mVal), r: 4, fill: PALETTE.blue, stroke: "#ffffff", "stroke-width": 1.4 }));
        }
        if (isFiniteNum(curPt.violation)) {
          svg.appendChild(svgEl("circle", { cx, cy: yViolOf(curPt.violation), r: 3.5, fill: PALETTE.bad, stroke: "#ffffff", "stroke-width": 1.2 }));
        }
      }
    }
  }

  // 12 Engineering Constraints SVG (<svg viewBox="0 0 560 280">)
  function renderConstraintsSvg(constraints, subtitle) {
    const svg = dom.constraintsSvg;
    svg.innerHTML = "";
    dom.constraintsSubtitle.textContent = subtitle;

    const W = Math.max(280, svg.clientWidth || 560);
    const H = 280;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    const labelX = 114;
    const barX = labelX + 8;
    const barMaxW = W - barX - 79; // domain [0, 2.00]
    const valueX = barX + barMaxW + 8;
    const topY = 18;
    const rowH = 19.5;
    const maxBound = 2.0;

    const list = Array.isArray(constraints) && constraints.length === 12
      ? constraints
      : state.constraintNames.map((name) => ({ name, ratio: null }));

    // Limit line at 1.00
    const limitX = barX + (1.0 / maxBound) * barMaxW;
    const endX = barX + barMaxW;

    svg.appendChild(svgEl("line", { x1: barX, y1: topY - 4, x2: barX, y2: topY + 12 * rowH - 2, stroke: PALETTE.edge, "stroke-width": 1 }));
    svg.appendChild(svgEl("line", { x1: endX, y1: topY - 4, x2: endX, y2: topY + 12 * rowH - 2, stroke: PALETTE.grid, "stroke-width": 1 }));
    svg.appendChild(
      svgEl("line", {
        x1: limitX,
        y1: topY - 6,
        x2: limitX,
        y2: topY + 12 * rowH,
        stroke: PALETTE.text,
        "stroke-width": 1.3,
        "stroke-dasharray": "4 3",
      })
    );
    svg.appendChild(svgEl("text", { x: limitX, y: 11, "text-anchor": "middle", fill: PALETTE.text, "font-size": 9.5, "font-weight": 700 }, "1.00 limit"));

    list.forEach((item, i) => {
      const cy = topY + i * rowH;
      const g = svgEl("g", { class: "constraint-row", "data-constraint": item.name });

      // Subtle alternating row track
      g.appendChild(
        svgEl("rect", {
          x: barX,
          y: cy + 2,
          width: barMaxW,
          height: rowH - 5,
          rx: 3,
          fill: i % 2 === 0 ? "#15191e" : "#1b2027",
        })
      );

      // Constraint name
      g.appendChild(
        svgEl(
          "text",
          {
            x: labelX,
            y: cy + rowH / 2 + 2.5,
            "text-anchor": "end",
            fill: PALETTE.text,
            "font-size": 10.5,
            "font-weight": 600,
          },
          item.name
        )
      );

      const ratio = item.ratio;
      if (ratio === null || ratio === undefined || !Number.isFinite(Number(ratio))) {
        g.appendChild(
          svgEl(
            "text",
            {
              x: valueX,
              y: cy + rowH / 2 + 2.5,
              "text-anchor": "start",
              fill: PALETTE.muted,
              "font-size": 10.5,
              "font-weight": 600,
            },
            "N/A"
          )
        );
      } else {
        const r = Number(ratio);
        const clamped = Math.max(0, Math.min(maxBound, r));
        const bw = (clamped / maxBound) * barMaxW;
        const ok = r <= 1.0;

        g.appendChild(
          svgEl("rect", {
            x: barX,
            y: cy + 3,
            width: Math.max(1.5, bw),
            height: rowH - 7,
            rx: 3,
            fill: ok ? PALETTE.ok : PALETTE.bad,
          })
        );

        if (r > maxBound) {
          // Clamped overflow chevron marker at endX
          g.appendChild(
            svgEl("polygon", {
              points: `${endX - 5},${cy + 3} ${endX + 2},${cy + rowH / 2 - 0.5} ${endX - 5},${cy + rowH - 4}`,
              fill: PALETTE.badText,
            })
          );
        }

        const formatted = r >= 1000 ? r.toExponential(2) : r.toFixed(3);
        const valStr = r > maxBound ? `${formatted} (>2.0×)` : formatted;
        g.appendChild(
          svgEl(
            "text",
            {
              x: valueX,
              y: cy + rowH / 2 + 2.5,
              "text-anchor": "start",
              fill: ok ? "#adffb0" : PALETTE.badText,
              "font-size": 10.5,
              "font-weight": 700,
            },
            valStr
          )
        );
      }

      svg.appendChild(g);
    });

    // Bottom axis labels
    const axisY = topY + 12 * rowH + 14;
    svg.appendChild(svgEl("text", { x: barX, y: axisY, "text-anchor": "start", fill: PALETTE.muted, "font-size": 9.5 }, "0.00"));
    svg.appendChild(svgEl("text", { x: limitX, y: axisY, "text-anchor": "middle", fill: PALETTE.text, "font-size": 9.5 }, "1.00"));
    svg.appendChild(svgEl("text", { x: endX, y: axisY, "text-anchor": "end", fill: PALETTE.muted, "font-size": 9.5 }, barMaxW < 220 ? "2.00" : "2.00 (clamped)"));
    svg.appendChild(svgEl("text", { x: valueX, y: axisY, "text-anchor": "start", fill: PALETTE.muted, "font-size": 9.5 }, "Ratio"));
  }

  // Narrative & Disclaimer (strictly isolated EN/ID toggle)
  function renderNarrative() {
    const c = state.caseMap[state.activeCaseKey];
    if (!c) return;
    const sc = c.scenario;
    dom.telemetryTitle.textContent = sc.title || "Bridge telemetry";
    dom.telemetryLocation.textContent = sc.location_tag || sc.subtitle || "";
    dom.narrativeTitle.textContent = sc.title || "";
    dom.narrativeLocation.textContent = sc.location_tag || sc.subtitle || "";
    const isId = state.lang === "id";
    dom.narrativeLangBadge.textContent = isId ? "ID" : "EN";
    dom.narrativeText.textContent = isId ? (sc.narrative_id || sc.narrative_en) : (sc.narrative_en || "");
    dom.disclaimerText.textContent = isId ? (sc.disclaimer_id || sc.disclaimer_en) : (sc.disclaimer_en || "");

    dom.langEnBtn.classList.toggle("active", !isId);
    dom.langIdBtn.classList.toggle("active", isId);
    dom.langEnBtn.setAttribute("aria-pressed", String(!isId));
    dom.langIdBtn.setAttribute("aria-pressed", String(isId));
  }

  // Breakdown Card
  function renderBreakdown(groupMasses, subtitle, metricsList) {
    dom.breakdownSubtitle.textContent = subtitle;
    const keys = [
      ["chords", "Chords"],
      ["verticals", "Verticals"],
      ["local_braces", "Local Braces"],
      ["long_braces", "Long Braces"],
    ];
    const gm = groupMasses || {};
    const total = keys.reduce((acc, [k]) => acc + (isFiniteNum(gm[k]) ? gm[k] : 0), 0);

    dom.groupMassBody.innerHTML = keys
      .map(([k, label]) => {
        const val = gm[k];
        const massStr = isFiniteNum(val) ? formatMass(val) : "—";
        const pctStr = isFiniteNum(val) && total > 0 ? `${((val / total) * 100).toFixed(1)}%` : "—";
        return `<tr><td>${label}</td><td class="num">${massStr}</td><td class="num">${pctStr}</td></tr>`;
      })
      .join("");

    dom.clearanceBody.innerHTML = metricsList
      .map(([label, val]) => `<tr><td>${label}</td><td class="num">${val}</td></tr>`)
      .join("");
  }

  // Status Badge
  function renderStatusBadge() {
    let statusKey = "replay";
    let label = "REPLAY";
    if (state.mode === "live") {
      const s = state.live.status;
      if (s === "running") {
        statusKey = "running";
        label = "RUNNING";
      } else if (s === "cancelling") {
        statusKey = "cancelling";
        label = "CANCELLING";
      } else if (s === "completed") {
        statusKey = "completed";
        label = "COMPLETED";
      } else if (s === "cancelled") {
        statusKey = "cancelled";
        label = "CANCELLED";
      } else if (s === "error") {
        statusKey = "error";
        label = "ERROR";
      } else {
        statusKey = "ready";
        label = "READY";
      }
    }
    dom.runStatusBadge.dataset.status = statusKey;
    dom.runStatusBadge.textContent = label;
  }

  // Main Render Dispatch
  function renderAlgoReplayBar() {
    const showBar = state.mode === "replay" && Boolean(state.activeAlgorithmKey);
    if (!dom.algoReplayBar) return;
    dom.algoReplayBar.classList.toggle("hidden", !showBar);
    if (!showBar || !dom.algoReplayPills) return;

    const algos = state.algorithms.length
      ? state.algorithms
      : [
          { key: "structured_ga", label: "Structured GA" },
          { key: "es_1_plus_lambda", label: "(1+λ)-ES" },
          { key: "de_current_to_best", label: "DE/current-to-best/1" },
          { key: "pso", label: "PSO" },
          { key: "random_search", label: "Random Search" },
        ];
    dom.algoReplayPills.innerHTML = "";
    algos.forEach((entry) => {
      const btn = document.createElement("button");
      btn.type = "button";
      const active = entry.key === state.activeAlgorithmKey;
      btn.className = "ctrl-btn algo-pill" + (active ? " active" : "");
      btn.dataset.algoKey = entry.key;
      btn.setAttribute("aria-pressed", String(active));
      btn.textContent = entry.label || entry.key;
      btn.onclick = () => {
        openAlgorithmReplay(entry.key).catch((err) => showParamError(err.message));
      };
      dom.algoReplayPills.appendChild(btn);
    });
  }

  function renderReplayMode() {
    const isAlgoReplay = Boolean(state.activeAlgorithmKey);
    const bundle = isAlgoReplay
      ? state.algorithmReplayCache[state.activeAlgorithmKey]
      : state.replayCache[state.activeCaseKey];
    renderAlgoReplayBar();
    if (!bundle) return;

    const frames = bundle.frames || [];
    const idx = Math.max(0, Math.min(frames.length - 1, state.frameIdx));
    state.frameIdx = idx;
    const frame = frames[idx];
    const lastIdx = Math.max(0, frames.length - 1);
    const lastFrame = frames[lastIdx];
    const scenario = bundle.scenario;
    const metrics = bundle.metrics || {};
    const econ = bundle.economics || {};
    const totalGen = lastFrame ? lastFrame.generation : (isAlgoReplay ? 159 : 250);
    const ffGen = isFiniteNum(metrics.first_feasible_gen) ? metrics.first_feasible_gen : null;
    const algoLabel = bundle.algorithm_label || bundle.summary?.label || state.activeAlgorithmKey;

    if (isAlgoReplay) {
      const budgetStr = formatInt(bundle.bench_budget || 7680);
      dom.telemetryLocation.textContent = `Equal-Budget Benchmark · Seed ${bundle.seed ?? 2027} · ${budgetStr} FEA evals`;
      dom.telemetryTitle.textContent = `${algoLabel} — ${scenario.title || "Benchmark"}`;
      dom.stageCaseSubtitle.textContent = `${algoLabel} · 2D benchmark elevation`;
    }

    // Milestone pills + scrubber
    dom.frameScrubber.max = String(lastIdx);
    dom.frameScrubber.value = String(idx);
    const buttonCount = dom.milestonePills.childElementCount;
    while (dom.milestonePills.childElementCount > frames.length) {
      dom.milestonePills.lastElementChild.remove();
    }
    frames.forEach((f, i) => {
      const btn = i < buttonCount ? dom.milestonePills.children[i] : document.createElement("button");
      if (i >= buttonCount) {
        btn.type = "button";
        btn.className = "milestone-pill";
        btn.dataset.frameIdx = String(i);
        btn.onclick = () => {
          stopPlayback();
          state.frameIdx = i;
          renderAll();
        };
        dom.milestonePills.appendChild(btn);
      }
      btn.classList.toggle("active", i === idx);
      btn.setAttribute("aria-pressed", String(i === idx));
      btn.textContent = `Gen ${f.generation}`;
    });

    if (frame) {
      // KPIs
      dom.kpiStatusVal.textContent = frame.feasible
        ? "FEASIBLE (12/12)"
        : `INFEASIBLE (V=${frame.violation_str || formatViolation(frame.violation)})`;
      dom.kpiStatusVal.className = "kpi-value " + (frame.feasible ? "ok" : "bad");
      dom.kpiStatusSub.textContent = isAlgoReplay
        ? `${algoLabel} · Gen ${frame.generation} / ${totalGen}`
        : `Gen ${frame.generation} / ${totalGen}`;

      dom.kpiMassVal.textContent = formatMass(frame.mass_t);
      dom.kpiMassVal.className = "kpi-value";
      const pctSaved = econ.pct_saved_vs_ff ?? metrics["saving_vs_ff (%)"];
      if (idx === lastIdx && isFiniteNum(pctSaved) && pctSaved > 0) {
        dom.kpiMassSub.textContent = `${frame.active_members} members · -${pctSaved.toFixed(1)}% vs FF`;
      } else {
        dom.kpiMassSub.textContent = `${frame.active_members} active members`;
      }

      const costUsdM = frame.cost_usd_m;
      const costIdrB = isFiniteNum(frame.cost_idr_billion)
        ? frame.cost_idr_billion
        : costUsdM * (state.econModel.idr_per_usd / 1000);
      dom.kpiCostVal.textContent = isFiniteNum(costUsdM) ? `$${costUsdM.toFixed(2)}M` : "—";
      dom.kpiCostSub.textContent = isFiniteNum(costIdrB) ? `Rp ${costIdrB.toFixed(1)}B` : "—";

      const co2T = frame.co2_t;
      const carYrs = isFiniteNum(co2T)
        ? co2T / (state.econModel.car_co2_tonnes_per_year || 4.6)
        : null;
      dom.kpiCo2Val.textContent = isFiniteNum(co2T) ? `${formatInt(co2T)} tCO2e` : "—";
      dom.kpiCo2Sub.textContent = isFiniteNum(carYrs) ? `${formatInt(carYrs)} car-yrs equiv` : "—";

      const reqClr = safeNum(scenario.required_clearance, 22);
      const minClr = frame.min_clearance_m;
      const clrMargin = isFiniteNum(minClr) ? minClr - reqClr : null;
      dom.kpiClearanceVal.textContent = isFiniteNum(minClr) ? `${minClr.toFixed(2)} m` : "—";
      dom.kpiClearanceSub.textContent = isFiniteNum(clrMargin)
        ? `Req ${reqClr.toFixed(1)} m (${clrMargin >= 0 ? "+" : ""}${clrMargin.toFixed(2)} m)`
        : `Req ${reqClr.toFixed(1)} m`;

      const frameDisp = isFiniteNum(frame.max_disp_mm) ? frame.max_disp_mm : NaN;
      const winnerDisp = safeNum(metrics["max_disp (mm)"], NaN);
      const ratioStr = isFiniteNum(frame.max_ratio) ? frame.max_ratio.toFixed(3) : "N/A";
      let dispSub;
      if (isFiniteNum(frameDisp)) {
        dispSub = `Disp ${Math.round(frameDisp)} mm`;
      } else if (idx === lastIdx) {
        dispSub = isFiniteNum(winnerDisp) ? `Disp ${Math.round(winnerDisp)} mm` : "Disp —";
      } else {
        dispSub = isFiniteNum(winnerDisp) ? `Disp — (Winner: ${Math.round(winnerDisp)} mm)` : "Disp —";
      }
      dom.kpiCrownVal.textContent = formatSignedM(frame.crown_m, 2);
      dom.kpiCrownSub.textContent = `Ratio ${ratioStr} · ${dispSub}`;

      // Canvas
      showFrame(scenario, frame);

      // Convergence SVG
      const convPts = (bundle.convergence || []).map(normalizeConvergenceRow).filter(Boolean);
      const convSub = isAlgoReplay
        ? `${algoLabel} · ${formatInt(bundle.bench_budget || 7680)} FEA Evals · Cursor: Gen ${frame.generation}`
        : `Pre-computed 250-Gen History · Cursor: Gen ${frame.generation}`;
      renderConvergenceSvg(convPts, ffGen, frame.generation, convSub);

      // Constraints SVG & Breakdown subtitle
      let constraintsToShow = Array.isArray(frame.constraints) ? frame.constraints : bundle.winner_constraints;
      let constraintsSub = `Gen ${frame.generation} (limit = 1.00)`;
      let breakdownGroup = frame.group_masses_t || (bundle.group_masses_t && bundle.group_masses_t.winner) || {};
      let breakdownSub = isAlgoReplay ? `${algoLabel} · Gen ${frame.generation}` : `Gen ${totalGen} Winner`;

      if (!Array.isArray(frame.constraints)) {
        constraintsSub = `Gen ${totalGen} Winner (limit = 1.00)`;
        if (idx === 0 && Array.isArray(bundle.start_constraints)) {
          constraintsToShow = bundle.start_constraints;
          constraintsSub = "Gen 0 Start (limit = 1.00)";
          breakdownGroup = (bundle.group_masses_t && bundle.group_masses_t.start) || breakdownGroup;
          breakdownSub = "Gen 0 Start";
        } else if (idx > 0 && idx < lastIdx) {
          constraintsSub = `Reference: Gen ${totalGen} Winner (intermediate ratios not archived)`;
          breakdownSub = `Reference: Gen ${totalGen} Winner`;
        }
      }

      renderConstraintsSvg(constraintsToShow, constraintsSub);

      const maxGrade = isFiniteNum(frame.max_grade_pct)
        ? frame.max_grade_pct
        : (idx === lastIdx ? metrics["max_grade (%)"] : null);
      const dispDisplay = isFiniteNum(frameDisp)
        ? `${frameDisp.toFixed(1)} mm`
        : (idx === lastIdx && isFiniteNum(winnerDisp)
            ? `${winnerDisp.toFixed(1)} mm`
            : (isFiniteNum(winnerDisp) ? `— (Winner: ${Math.round(winnerDisp)} mm)` : "—"));
      renderBreakdown(breakdownGroup, breakdownSub, [
        ["Loaded Clearance", isFiniteNum(minClr) ? `${minClr.toFixed(2)} m` : "—"],
        ["Channel Margin", isFiniteNum(clrMargin) ? `${clrMargin >= 0 ? "+" : ""}${clrMargin.toFixed(2)} m` : "—"],
        ["Max Deflection", dispDisplay],
        ["Max Road Grade", isFiniteNum(maxGrade) ? `${maxGrade.toFixed(2)}%` : "—"],
        ["Active Members", String(frame.active_members ?? "—")],
      ]);
    }
  }

  function renderLiveMode() {
    renderAlgoReplayBar();
    const c = state.caseMap[state.activeCaseKey];
    const baseScenario = c ? c.scenario : {};
    const activeParams = state.editedParams || cloneCaseDefaults(state.activeCaseKey);
    const sameCaseLive = !state.live.caseKey || state.live.caseKey === state.activeCaseKey;
    const running = isLiveRunning() && sameCaseLive;
    const ev = sameCaseLive ? state.live.latestEvent : null;
    const algoKey = (ev && ev.algorithm) || (sameCaseLive && state.live.algorithm) || activeParams.algorithm || "structured_ga";
    const algoOption = dom.inputs.algorithm
      ? Array.from(dom.inputs.algorithm.options).find((opt) => opt.value === algoKey)
      : null;
    const algoLabel = (ev && ev.algorithm_label) || (sameCaseLive && state.live.algorithmLabel) || (algoOption && algoOption.textContent) || "Structured GA";
    const scForRender = state.live.scenario && (running || ev)
      ? buildScenarioForRender(baseScenario, state.live.scenario)
      : buildScenarioForRender(baseScenario, activeParams.scenario);

    const totalGen = safeNum(
      ev ? ev.total_generations : activeParams.ga_config.generations,
      250
    );

    // Controls state
    dom.startLiveBtn.disabled = running;
    dom.cancelLiveBtn.disabled = !running;
    dom.resetDefaultsBtn.disabled = running;
    setInputsDisabled(running);

    if (!ev) {
      // No live event yet: show ready state with current replay winner geometry as preview
      const bundle = state.replayCache[state.activeCaseKey];
      const previewFrame = bundle && bundle.frames && bundle.frames.length
        ? bundle.frames[bundle.frames.length - 1]
        : null;

      dom.liveProgressFill.style.width = "0%";
      dom.liveProgressBar.setAttribute("aria-valuenow", "0");
      if (state.live.status === "error" && state.live.errorMsg) {
        dom.liveProgressText.textContent = `Error: ${state.live.errorMsg}`;
      } else {
        dom.liveProgressText.textContent = `Ready · ${algoLabel} · Pop ${safeNum(activeParams.ga_config.population, 64)} · Gen 0 / ${totalGen}`;
      }

      dom.kpiStatusVal.textContent = "READY (LIVE)";
      dom.kpiStatusVal.className = "kpi-value";
      dom.kpiStatusSub.textContent = `${algoLabel} · Target ${totalGen} generations`;

      dom.kpiMassVal.textContent = "—";
      dom.kpiMassVal.className = "kpi-value";
      dom.kpiMassSub.textContent = "Click Start Live GA";
      dom.kpiCostVal.textContent = "—";
      dom.kpiCostSub.textContent = "—";
      dom.kpiCo2Val.textContent = "—";
      dom.kpiCo2Sub.textContent = "—";
      dom.kpiClearanceVal.textContent = "—";
      dom.kpiClearanceSub.textContent = `Req ${scForRender.required_clearance.toFixed(1)} m`;
      dom.kpiCrownVal.textContent = "—";
      dom.kpiCrownSub.textContent = `Min crown +${scForRender.road_crown_min.toFixed(1)} m`;

      showFrame(bundle?.scenario ?? scForRender, previewFrame, Boolean(previewFrame));
      renderConvergenceSvg([], null, null, `Awaiting ${algoLabel} live run`);
      renderConstraintsSvg(null, "Awaiting live optimization telemetry");
      renderBreakdown({}, `Awaiting ${algoLabel}`, [
        ["Loaded Clearance", "—"],
        ["Channel Margin", "—"],
        ["Max Deflection", "—"],
        ["Max Road Grade", "—"],
        ["Active Members", "—"],
      ]);
      return;
    }

    // Live telemetry available
    const pct = totalGen > 0 ? Math.min(100, Math.round((ev.generation / totalGen) * 100)) : 100;
    dom.liveProgressFill.style.width = `${pct}%`;
    dom.liveProgressBar.setAttribute("aria-valuenow", String(pct));

    const statusWord =
      state.live.status === "cancelled"
        ? "Cancelled"
        : state.live.status === "completed"
        ? "Completed"
        : state.live.status === "cancelling"
        ? "Cancelling..."
        : state.live.status === "error"
        ? "Error"
        : "Running";
    dom.liveProgressText.textContent = `${statusWord} · ${algoLabel} · Gen ${ev.generation} / ${totalGen} · ${safeNum(ev.elapsed_s, 0).toFixed(1)}s · ${formatInt(ev.fea_calls)} FEA calls`;

    dom.kpiStatusVal.textContent = ev.feasible
      ? "FEASIBLE (12/12)"
      : `INFEASIBLE (V=${ev.violation_str || formatViolation(ev.violation)})`;
    dom.kpiStatusVal.className = "kpi-value " + (ev.feasible ? "ok" : "bad");
    dom.kpiStatusSub.textContent = `${algoLabel} · Gen ${ev.generation} / ${totalGen}`;

    dom.kpiMassVal.textContent = formatMass(ev.mass_t);
    dom.kpiMassVal.className = "kpi-value";
    dom.kpiMassSub.textContent = `${ev.active_members ?? "—"} active members`;

    dom.kpiCostVal.textContent = isFiniteNum(ev.cost_usd_m) ? `$${ev.cost_usd_m.toFixed(2)}M` : "—";
    dom.kpiCostSub.textContent = isFiniteNum(ev.cost_idr_billion) ? `Rp ${ev.cost_idr_billion.toFixed(1)}B` : "—";

    const carYrs = isFiniteNum(ev.co2_t)
      ? ev.co2_t / (state.econModel.car_co2_tonnes_per_year || 4.6)
      : null;
    dom.kpiCo2Val.textContent = isFiniteNum(ev.co2_t) ? `${formatInt(ev.co2_t)} tCO2e` : "—";
    dom.kpiCo2Sub.textContent = isFiniteNum(carYrs) ? `${formatInt(carYrs)} car-yrs equiv` : "—";

    dom.kpiClearanceVal.textContent = isFiniteNum(ev.min_clearance_m) ? `${ev.min_clearance_m.toFixed(2)} m` : "N/A";
    dom.kpiClearanceSub.textContent = isFiniteNum(ev.ship_margin_m)
      ? `Req ${scForRender.required_clearance.toFixed(1)} m (${ev.ship_margin_m >= 0 ? "+" : ""}${ev.ship_margin_m.toFixed(2)} m)`
      : `Req ${scForRender.required_clearance.toFixed(1)} m`;

    const ratioStr = isFiniteNum(ev.max_ratio) ? ev.max_ratio.toFixed(3) : "N/A";
    const dispStr = isFiniteNum(ev.max_disp_mm) ? `${Math.round(ev.max_disp_mm)} mm` : "N/A";
    dom.kpiCrownVal.textContent = formatSignedM(ev.crown_m, 2);
    dom.kpiCrownSub.textContent = `Ratio ${ratioStr} · Disp ${dispStr}`;

    const frameForCanvas = ev.frame
      ? {
          ...ev.frame,
          generation: ev.generation,
          feasible: ev.feasible,
          violation: ev.violation,
          violation_str: ev.violation_str,
          crown_m: ev.crown_m,
          active_members: ev.active_members,
          min_clearance_m: ev.min_clearance_m,
        }
      : null;

    showFrame(scForRender, frameForCanvas);

    const convPts = state.live.history.map((h) => ({
      generation: h.generation,
      violation: h.violation,
      best_mass_t: h.mass_t,
      best_feasible_mass_t: h.best_feasible_mass_t,
      feasible: h.feasible,
    }));
    renderConvergenceSvg(
      convPts,
      ev.first_feasible_gen,
      ev.generation,
      `Live Stream · ${algoLabel} · Gen ${ev.generation} / ${totalGen}`
    );

    const hasFiniteRatio = Array.isArray(ev.constraints) && ev.constraints.some((x) => isFiniteNum(x.ratio));
    const constraintsSub = hasFiniteRatio
      ? `Live Gen ${ev.generation} (limit = 1.00)`
      : `Live Gen ${ev.generation} · Unstable FEA`;
    renderConstraintsSvg(ev.constraints, constraintsSub);

    renderBreakdown(ev.group_masses_t, `Live Gen ${ev.generation}`, [
      ["Loaded Clearance", isFiniteNum(ev.min_clearance_m) ? `${ev.min_clearance_m.toFixed(2)} m` : "N/A"],
      ["Channel Margin", isFiniteNum(ev.ship_margin_m) ? `${ev.ship_margin_m >= 0 ? "+" : ""}${ev.ship_margin_m.toFixed(2)} m` : "N/A"],
      ["Max Deflection", isFiniteNum(ev.max_disp_mm) ? `${ev.max_disp_mm.toFixed(1)} mm` : "N/A"],
      ["Max Road Grade", isFiniteNum(ev.max_grade_pct) ? `${ev.max_grade_pct.toFixed(2)}%` : "N/A"],
      ["Active Members", String(ev.active_members ?? "—")],
    ]);
  }

  function renderAll() {
    // Tabs
    const tabBtns = dom.caseTabs.querySelectorAll(".case-tab");
    tabBtns.forEach((btn) => {
      const active = !state.activeAlgorithmKey && btn.dataset.caseKey === state.activeCaseKey;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });

    // Mode toggle
    const isReplay = state.mode === "replay";
    dom.modeReplayBtn.classList.toggle("active", isReplay);
    dom.modeLiveBtn.classList.toggle("active", !isReplay);
    dom.modeReplayBtn.setAttribute("aria-pressed", String(isReplay));
    dom.modeLiveBtn.setAttribute("aria-pressed", String(!isReplay));
    dom.replayControls.classList.toggle("hidden", !isReplay);
    dom.liveControls.classList.toggle("hidden", isReplay);

    renderViewportControls();
    renderStatusBadge();
    renderNarrative();

    if (isReplay) {
      setInputsDisabled(false);
      renderReplayMode();
    } else {
      renderLiveMode();
    }
  }

  function renderViewportControls() {
    const view = state.views[state.mode];
    const is3D = view === "3d";
    for (const button of dom.viewModeGroup.querySelectorAll("button")) {
      const active = button.dataset.viewMode === view;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    }
    for (const button of dom.colorModeGroup.querySelectorAll("button")) {
      const active = button.dataset.colorMode === state.colorMode;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    }
    dom.trussCanvas.dataset.view = view;
    dom.trussCanvas.tabIndex = is3D ? 0 : -1;
    dom.trussCanvas.setAttribute("aria-label", is3D ? "Interactive 3D bridge. Arrow keys rotate. Plus and minus zoom." : "2D bridge elevation and clearance envelopes");
    if (is3D) dom.trussCanvas.setAttribute("aria-describedby", "viewNote");
    else dom.trussCanvas.removeAttribute("aria-describedby");
    dom.cameraControls.classList.toggle("hidden", !is3D);
    renderCanvasLegend();
  }

  function bindViewport() {
    const canvas = dom.trussCanvas;
    const is3D = () => state.views[state.mode] === "3d";
    let drag = null;
    let requestedPaint = 0;

    function queuePaint() {
      if (requestedPaint) return;
      requestedPaint = requestAnimationFrame(() => {
        requestedPaint = 0;
        paintViewport();
      });
    }

    function rotate(dx, dy) {
      state.camera.yaw += dx * 0.008;
      state.camera.pitch = Math.max(0.12, Math.min(1.24, state.camera.pitch + dy * 0.008));
      queuePaint();
    }

    function zoom(factor) {
      state.camera.zoom = Math.max(0.7, Math.min(3, state.camera.zoom * factor));
      queuePaint();
    }

    dom.viewModeGroup.addEventListener("click", (event) => {
      const button = event.target.closest("[data-view-mode]");
      if (!button) return;
      state.views[state.mode] = button.dataset.viewMode;
      renderViewportControls();
      queuePaint();
    });
    dom.resetCameraBtn.addEventListener("click", () => {
      state.camera = { ...DEFAULT_CAMERA };
      queuePaint();
    });
    dom.zoomOutBtn.addEventListener("click", () => zoom(1 / 1.15));
    dom.zoomInBtn.addEventListener("click", () => zoom(1.15));

    canvas.addEventListener("pointerdown", (event) => {
      if (!is3D() || event.button !== 0 || drag) return;
      drag = { id: event.pointerId, x: event.clientX, y: event.clientY };
      canvas.setPointerCapture(event.pointerId);
    });
    canvas.addEventListener("pointermove", (event) => {
      if (!is3D() || drag?.id !== event.pointerId) return;
      rotate(event.clientX - drag.x, event.clientY - drag.y);
      drag.x = event.clientX;
      drag.y = event.clientY;
    });
    canvas.addEventListener("lostpointercapture", (event) => {
      if (drag?.id === event.pointerId) drag = null;
    });
    canvas.addEventListener("wheel", (event) => {
      if (!is3D() || event.ctrlKey || event.metaKey) return;
      event.preventDefault();
      const delta = event.deltaY * (event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? canvas.clientHeight : 1);
      zoom(Math.exp(-delta * 0.0012));
    }, { passive: false });
    canvas.addEventListener("keydown", (event) => {
      if (!is3D()) return;
      switch (event.key) {
        case "ArrowLeft": rotate(-18, 0); break;
        case "ArrowRight": rotate(18, 0); break;
        case "ArrowUp": rotate(0, -18); break;
        case "ArrowDown": rotate(0, 18); break;
        case "+":
        case "=": zoom(1.15); break;
        case "-": zoom(1 / 1.15); break;
        default: return;
      }
      event.preventDefault();
    });
    new ResizeObserver(queuePaint).observe(canvas);

    const chartWidths = new WeakMap();
    const resizeCharts = new ResizeObserver((entries) => {
      let changed = false;
      for (const entry of entries) {
        const width = Math.round(entry.contentRect.width);
        if (width === chartWidths.get(entry.target)) continue;
        chartWidths.set(entry.target, width);
        changed = true;
      }
      if (changed && displayedFrame) scheduleRender();
    });
    resizeCharts.observe(dom.convergenceSvg);
    resizeCharts.observe(dom.constraintsSvg);
  }

  function bindFullScreen() {
    const stage = document.getElementById("trussStage");
    const button = document.getElementById("fullScreenBtn");
    const dialog = document.getElementById("stageDialog");
    const stagePosition = document.createComment("Bridge viewport");

    function isExpanded() {
      return document.fullscreenElement === stage || dialog.open;
    }

    function updateButton() {
      button.textContent = isExpanded() ? "Exit full screen" : "Full screen";
    }

    button.addEventListener("click", async () => {
      if (dialog.open) {
        dialog.close();
        return;
      }
      if (document.fullscreenElement === stage) {
        await document.exitFullscreen();
        return;
      }
      if (document.fullscreenEnabled && stage.requestFullscreen) {
        try {
          await stage.requestFullscreen();
          return;
        } catch {
          // A browser or embedded page can disallow native fullscreen.
        }
      }
      stage.before(stagePosition);
      dialog.append(stage);
      dialog.showModal();
      updateButton();
      button.focus();
    });

    document.addEventListener("fullscreenchange", updateButton);
    dialog.addEventListener("close", () => {
      stagePosition.replaceWith(stage);
      updateButton();
      button.focus({ preventScroll: true });
    });
  }

  function scheduleRender() {
    if (state.rafPending) return;
    state.rafPending = true;
    requestAnimationFrame(() => {
      state.rafPending = false;
      renderAll();
    });
  }

  // API Calls
  const pendingReplayBundles = new Map();
  const pendingAlgorithmBundles = new Map();

  async function loadReplayBundle(caseKey) {
    if (state.replayCache[caseKey]) {
      return state.replayCache[caseKey];
    }
    if (!pendingReplayBundles.has(caseKey)) {
      const request = (async () => {
        const resp = await fetch(`/api/cases/${encodeURIComponent(caseKey)}/replay`);
        if (!resp.ok) {
          throw new Error(`Failed to load replay for ${caseKey} (HTTP ${resp.status})`);
        }
        const data = await resp.json();
        state.replayCache[caseKey] = data;
        return data;
      })().finally(() => pendingReplayBundles.delete(caseKey));
      pendingReplayBundles.set(caseKey, request);
    }
    return pendingReplayBundles.get(caseKey);
  }

  async function loadAlgorithmReplayBundle(algoKey) {
    if (state.algorithmReplayCache[algoKey]) {
      return state.algorithmReplayCache[algoKey];
    }
    if (!pendingAlgorithmBundles.has(algoKey)) {
      const request = (async () => {
        const resp = await fetch(`/api/algorithms/${encodeURIComponent(algoKey)}/replay`);
        if (!resp.ok) {
          throw new Error(`Failed to load algorithm replay for ${algoKey} (HTTP ${resp.status})`);
        }
        const data = await resp.json();
        state.algorithmReplayCache[algoKey] = data;
        return data;
      })().finally(() => pendingAlgorithmBundles.delete(algoKey));
      pendingAlgorithmBundles.set(algoKey, request);
    }
    return pendingAlgorithmBundles.get(algoKey);
  }

  async function openAlgorithmReplay(algoKey) {
    stopPlayback();
    closeEventSource();
    showParamError(null);

    state.mode = "replay";
    state.activeCaseKey = "pulau_laut_crossing";
    state.activeAlgorithmKey = algoKey;

    const bundle = await loadAlgorithmReplayBundle(algoKey);
    const frames = bundle.frames || [];
    state.frameIdx = Math.max(0, frames.length - 1);
    renderAll();

    const title = document.getElementById("stageTitle");
    if (title) title.focus({ preventScroll: true });
    document.getElementById("trussStage")?.scrollIntoView({ block: "start" });
  }

  async function runAlgorithmLive(algoKey) {
    stopPlayback();
    showParamError(null);
    state.activeAlgorithmKey = null;
    state.activeCaseKey = "pulau_laut_crossing";
    state.editedParams = cloneCaseDefaults("pulau_laut_crossing");
    state.editedParams.algorithm = algoKey;
    writeParamsToInputs(state.editedParams);

    if (!isLiveRunning()) {
      state.live.status = "idle";
      state.live.runId = null;
      state.live.caseKey = null;
      state.live.algorithm = algoKey;
      state.live.algorithmLabel = algoKey;
      state.live.history = [];
      state.live.latestEvent = null;
      state.live.donePayload = null;
      state.live.errorMsg = null;
      state.live.scenario = null;
      state.live.gaConfig = null;
    }

    state.mode = "live";
    renderAll();
    await syncActiveRunFromHealth();

    const title = document.getElementById("stageTitle");
    if (title) title.focus({ preventScroll: true });
    document.getElementById("trussStage")?.scrollIntoView({ block: "start" });
  }

  async function selectCase(caseKey) {
    stopPlayback();
    closeEventSource();
    showParamError(null);

    state.mode = "replay";
    state.activeCaseKey = caseKey;
    state.activeAlgorithmKey = null;
    state.editedParams = cloneCaseDefaults(caseKey);
    writeParamsToInputs(state.editedParams);

    // Reset live view state when switching case tabs
    state.live.status = "idle";
    state.live.runId = null;
    state.live.caseKey = null;
    state.live.history = [];
    state.live.latestEvent = null;
    state.live.donePayload = null;
    state.live.errorMsg = null;
    state.live.scenario = null;
    state.live.gaConfig = null;

    const bundle = await loadReplayBundle(caseKey);
    const frames = bundle.frames || [];
    state.frameIdx = Math.max(0, frames.length - 1); // Land on final winner frame
    renderAll();
  }

  function attachEventSource(runId, streamUrl) {
    closeEventSource();
    const es = new EventSource(streamUrl);
    state.live.eventSource = es;

    es.addEventListener("generation", (evt) => {
      if (state.live.eventSource !== es) return;
      try {
        const data = JSON.parse(evt.data);
        state.live.latestEvent = data;
        // Deduplicate by generation index on replay/reconnect
        const last = state.live.history[state.live.history.length - 1];
        if (!last || data.generation > last.generation) {
          state.live.history.push(data);
        } else {
          const idx = state.live.history.findIndex((h) => h.generation === data.generation);
          if (idx >= 0) state.live.history[idx] = data;
        }
        scheduleRender();
      } catch (_err) {
        // Ignore malformed frame
      }
    });

    es.addEventListener("done", (evt) => {
      if (state.live.eventSource !== es) return;
      try {
        const payload = JSON.parse(evt.data);
        state.live.donePayload = payload;
        state.live.status = payload.status || (payload.cancelled ? "cancelled" : "completed");
        state.live.errorMsg = payload.error || null;
        if (payload.error) {
          showParamError(payload.error);
        }
      } catch (_err) {
        state.live.status = "completed";
      }
      closeEventSource();
      renderAll();
    });

    es.onerror = () => {
      if (state.live.eventSource !== es) return;
      if (es.readyState === EventSource.CLOSED) {
        closeEventSource();
        return;
      }
      // Reconcile once with snapshot endpoint rather than looping errors
      closeEventSource();
      fetch(`/api/runs/${encodeURIComponent(runId)}`)
        .then((r) => (r.ok ? r.json() : null))
        .then((snap) => {
          if (!snap) return;
          state.live.status = snap.status || "error";
          if (snap.latest_event) state.live.latestEvent = snap.latest_event;
          if (Array.isArray(snap.convergence_history) && snap.convergence_history.length) {
            state.live.history = snap.convergence_history;
          }
          if (snap.done_payload && snap.done_payload.error) {
            state.live.errorMsg = snap.done_payload.error;
            showParamError(snap.done_payload.error);
          }
          renderAll();
        })
        .catch(() => {
          renderAll();
        });
    };
  }

  function paramsFromRunSnapshot(caseKey, snap) {
    const base = cloneCaseDefaults(caseKey);
    if (snap && snap.algorithm) {
      base.algorithm = String(snap.algorithm);
    }
    if (snap && snap.scenario) {
      const s = snap.scenario;
      base.scenario = {
        entry: Number(s.entry ?? base.scenario.entry),
        exit: Number(s.exit ?? base.scenario.exit),
        high_water: Number(s.high_water ?? base.scenario.high_water),
        ship_height: Number(s.ship_height ?? base.scenario.ship_height),
        ship_margin: Number(s.ship_margin ?? base.scenario.ship_margin),
        channel: Array.isArray(s.channel)
          ? [Number(s.channel[0]), Number(s.channel[1])]
          : base.scenario.channel,
        ceiling_offset: Number(s.ceiling_offset ?? base.scenario.ceiling_offset),
        road_crown_min: Number(s.road_crown_min ?? base.scenario.road_crown_min),
      };
    }
    if (snap && snap.ga_config) {
      const g = snap.ga_config;
      base.ga_config = {
        seed: Number(g.seed ?? base.ga_config.seed),
        population: Number(g.population ?? base.ga_config.population),
        generations: Number(g.generations ?? base.ga_config.generations),
        crossover_rate: Number(g.crossover_rate ?? base.ga_config.crossover_rate),
        tournament_k: Number(g.tournament_k ?? base.ga_config.tournament_k),
      };
    }
    return base;
  }

  async function syncActiveRunFromHealth() {
    try {
      const resp = await fetch("/api/health");
      if (!resp.ok) return;
      const health = await resp.json();
      const activeId = health.active_run_id;

      if (!activeId) {
        if (state.live.runId && isLiveRunning()) {
          const prevRunId = state.live.runId;
          const snapResp = await fetch(`/api/runs/${encodeURIComponent(prevRunId)}`);
          if (snapResp.ok) {
            const snap = await snapResp.json();
            const snapCase = snap.case_key || state.live.caseKey;
            if (!snapCase || snapCase === state.activeCaseKey) {
              state.live.status = snap.status || "completed";
              state.live.caseKey = snapCase || state.activeCaseKey;
              if (snap.latest_event) state.live.latestEvent = snap.latest_event;
              if (Array.isArray(snap.convergence_history)) {
                state.live.history = snap.convergence_history;
              }
              state.live.donePayload = snap.done_payload || null;
              state.live.errorMsg = (snap.done_payload && snap.done_payload.error) || snap.error || null;
              if (state.live.errorMsg) {
                showParamError(state.live.errorMsg);
              }
            } else {
              state.live.status = "idle";
              state.live.runId = null;
              state.live.caseKey = null;
              state.live.history = [];
              state.live.latestEvent = null;
              state.live.donePayload = null;
              state.live.errorMsg = null;
              state.live.scenario = null;
              state.live.gaConfig = null;
            }
          } else {
            state.live.status = "idle";
            state.live.runId = null;
          }
          renderAll();
        }
        return;
      }

      const snapResp = await fetch(`/api/runs/${encodeURIComponent(activeId)}`);
      if (!snapResp.ok) return;
      const snap = await snapResp.json();
      if (snap.status === "running" || snap.status === "cancelling") {
        const runCaseKey = snap.case_key || state.activeCaseKey;
        if (runCaseKey !== state.activeCaseKey) {
          await loadReplayBundle(runCaseKey);
          state.activeCaseKey = runCaseKey;
        }
        state.editedParams = paramsFromRunSnapshot(runCaseKey, snap);
        writeParamsToInputs(state.editedParams);

        state.live.runId = activeId;
        state.live.caseKey = runCaseKey;
        state.live.algorithm = snap.algorithm || "structured_ga";
        state.live.algorithmLabel = snap.algorithm_label || "Structured GA";
        state.live.status = snap.status;
        state.live.donePayload = null;
        state.live.errorMsg = null;
        if (snap.scenario) state.live.scenario = snap.scenario;
        if (snap.ga_config) state.live.gaConfig = snap.ga_config;
        if (snap.latest_event) state.live.latestEvent = snap.latest_event;
        if (Array.isArray(snap.convergence_history)) {
          state.live.history = snap.convergence_history;
        }
        if (state.live.eventSource === null) {
          attachEventSource(activeId, `/api/runs/${encodeURIComponent(activeId)}/stream`);
        }
        renderAll();
      } else if (state.live.runId === activeId) {
        state.live.status = snap.status || "completed";
        if (snap.latest_event) state.live.latestEvent = snap.latest_event;
        if (Array.isArray(snap.convergence_history)) {
          state.live.history = snap.convergence_history;
        }
        state.live.donePayload = snap.done_payload || null;
        state.live.errorMsg = (snap.done_payload && snap.done_payload.error) || snap.error || null;
        renderAll();
      }
    } catch (_err) {
      // Non-fatal
    }
  }

  async function setMode(nextMode) {
    if (state.mode === nextMode) return;
    stopPlayback();
    syncParamsFromInputs();
    showParamError(null);

    if (nextMode === "replay") {
      closeEventSource();
      state.mode = "replay";
      if (state.activeAlgorithmKey) {
        await loadAlgorithmReplayBundle(state.activeAlgorithmKey);
      } else {
        await loadReplayBundle(state.activeCaseKey);
      }
      renderAll();
    } else {
      state.activeAlgorithmKey = null;
      state.mode = "live";
      renderAll();
      await syncActiveRunFromHealth();
    }
  }

  async function startLiveRun() {
    syncParamsFromInputs();
    showParamError(null);

    const sc = state.editedParams.scenario;
    const ga = state.editedParams.ga_config;
    if (dom.inputs.algorithm) {
      state.editedParams.algorithm = dom.inputs.algorithm.value || "structured_ga";
    }

    // Basic client-side NaN guard before sending JSON (JSON turns NaN into null)
    const numericPairs = [
      ["Entry Elev", sc.entry],
      ["Exit Elev", sc.exit],
      ["HHWL", sc.high_water],
      ["Ship Height", sc.ship_height],
      ["Ship Margin", sc.ship_margin],
      ["Channel Start", sc.channel[0]],
      ["Channel End", sc.channel[1]],
      ["Ceiling Offset", sc.ceiling_offset],
      ["Min Road Crown", sc.road_crown_min],
      ["Seed", ga.seed],
      ["Population", ga.population],
      ["Generations", ga.generations],
      ["Crossover Rate", ga.crossover_rate],
      ["Tournament k", ga.tournament_k],
    ];
    for (const [label, val] of numericPairs) {
      if (!Number.isFinite(val)) {
        showParamError(`Invalid numeric value for "${label}".`);
        return;
      }
    }

    const payload = {
      case_key: state.activeCaseKey,
      algorithm: state.editedParams.algorithm || "structured_ga",
      scenario: {
        entry: sc.entry,
        exit: sc.exit,
        high_water: sc.high_water,
        ship_height: sc.ship_height,
        ship_margin: sc.ship_margin,
        channel: [sc.channel[0], sc.channel[1]],
        ceiling_offset: sc.ceiling_offset,
        road_crown_min: sc.road_crown_min,
      },
      ga_config: {
        seed: Math.trunc(ga.seed),
        population: Math.trunc(ga.population),
        generations: Math.trunc(ga.generations),
        crossover_rate: ga.crossover_rate,
        tournament_k: Math.trunc(ga.tournament_k),
      },
    };

    dom.startLiveBtn.disabled = true;
    try {
      const resp = await fetch("/api/runs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok) {
        const failures = Array.isArray(data.precheck_failures) && data.precheck_failures.length
          ? ` (${data.precheck_failures.join("; ")})`
          : "";
        showParamError(`${data.error || "Run rejected"}${failures}`);
        dom.startLiveBtn.disabled = false;
        return;
      }

      state.live.status = "running";
      state.live.runId = data.run_id;
      state.live.caseKey = data.case_key || state.activeCaseKey;
      state.live.algorithm = data.algorithm || payload.algorithm;
      state.live.algorithmLabel = data.algorithm_label || state.live.algorithm;
      state.live.history = [];
      state.live.latestEvent = null;
      state.live.donePayload = null;
      state.live.errorMsg = null;
      state.live.scenario = data.scenario || payload.scenario;
      state.live.gaConfig = data.ga_config || payload.ga_config;

      renderAll();
      attachEventSource(data.run_id, data.stream_url || `/api/runs/${encodeURIComponent(data.run_id)}/stream`);
    } catch (err) {
      showParamError(`Network error starting run: ${err.message}`);
      dom.startLiveBtn.disabled = false;
    }
  }

  async function cancelLiveRun() {
    const runId = state.live.runId;
    if (!runId) return;
    dom.cancelLiveBtn.disabled = true;
    state.live.status = "cancelling";
    renderStatusBadge();
    try {
      const resp = await fetch(`/api/runs/${encodeURIComponent(runId)}/cancel`, {
        method: "POST",
      });
      if (resp.ok) {
        const data = await resp.json();
        if (data.status === "cancelled" || data.status === "completed") {
          state.live.status = data.status;
        }
      }
    } catch (_err) {
      // Stream done/onerror will reconcile
    }
    renderAll();
  }

  function resetCurrentCaseDefaults() {
    if (isLiveRunning()) return;
    showParamError(null);
    state.editedParams = cloneCaseDefaults(state.activeCaseKey);
    writeParamsToInputs(state.editedParams);
    if (state.mode === "live") {
      state.live.status = "idle";
      state.live.history = [];
      state.live.latestEvent = null;
      state.live.donePayload = null;
      state.live.errorMsg = null;
      state.live.scenario = null;
      state.live.gaConfig = null;
    }
    renderAll();
  }

  // Playback Controls
  function activeReplayBundle() {
    return state.activeAlgorithmKey
      ? state.algorithmReplayCache[state.activeAlgorithmKey]
      : state.replayCache[state.activeCaseKey];
  }

  function togglePlay() {
    if (state.mode !== "replay") return;
    const bundle = activeReplayBundle();
    const frames = (bundle && bundle.frames) || [];
    if (frames.length <= 1) return;

    if (state.playing) {
      stopPlayback();
      return;
    }

    // Pressing Play from the final winner frame wraps immediately to Gen 0
    if (state.frameIdx >= frames.length - 1) {
      state.frameIdx = 0;
      renderAll();
    }

    state.playing = true;
    dom.playPauseBtn.textContent = "Pause";
    state.playTimer = setInterval(() => {
      const curBundle = activeReplayBundle();
      const curFrames = (curBundle && curBundle.frames) || [];
      if (curFrames.length === 0) {
        stopPlayback();
        return;
      }
      state.frameIdx = (state.frameIdx + 1) % curFrames.length;
      renderAll();
    }, PLAY_SPEEDS_MS[state.speedIdx]);
  }

  function stepFrame(delta) {
    if (state.mode !== "replay") return;
    stopPlayback();
    const bundle = activeReplayBundle();
    const frames = (bundle && bundle.frames) || [];
    if (!frames.length) return;
    state.frameIdx = Math.max(0, Math.min(frames.length - 1, state.frameIdx + delta));
    renderAll();
  }

  // Event Listeners
  function bindEvents() {
    bindViewport();
    bindFullScreen();
    dom.caseTabs.addEventListener("click", (e) => {
      const btn = e.target.closest(".case-tab");
      if (!btn || !btn.dataset.caseKey) return;
      selectCase(btn.dataset.caseKey).catch((err) => showParamError(err.message));
    });

    dom.modeReplayBtn.addEventListener("click", () => {
      setMode("replay").catch((err) => showParamError(err.message));
    });
    dom.modeLiveBtn.addEventListener("click", () => {
      setMode("live").catch((err) => showParamError(err.message));
    });

    dom.langEnBtn.addEventListener("click", () => {
      state.lang = "en";
      renderNarrative();
    });
    dom.langIdBtn.addEventListener("click", () => {
      state.lang = "id";
      renderNarrative();
    });

    dom.colorModeGroup.addEventListener("click", (e) => {
      const btn = e.target.closest(".color-btn");
      if (!btn || !btn.dataset.colorMode) return;
      state.colorMode = btn.dataset.colorMode;
      renderViewportControls();
      paintViewport();
    });

    dom.playPauseBtn.addEventListener("click", togglePlay);
    dom.prevFrameBtn.addEventListener("click", () => stepFrame(-1));
    dom.nextFrameBtn.addEventListener("click", () => stepFrame(1));
    dom.speedBtn.addEventListener("click", () => {
      state.speedIdx = (state.speedIdx + 1) % PLAY_SPEEDS_MS.length;
      dom.speedBtn.textContent = PLAY_SPEED_LABELS[state.speedIdx];
      if (state.playing) {
        stopPlayback();
        togglePlay();
      }
    });
    dom.frameScrubber.addEventListener("input", (e) => {
      stopPlayback();
      state.frameIdx = Number(e.target.value);
      renderAll();
    });

    dom.startLiveBtn.addEventListener("click", startLiveRun);
    dom.cancelLiveBtn.addEventListener("click", cancelLiveRun);
    dom.resetDefaultsBtn.addEventListener("click", resetCurrentCaseDefaults);
    if (dom.exitAlgoReplayBtn) {
      dom.exitAlgoReplayBtn.addEventListener("click", () => {
        selectCase(state.activeCaseKey).catch((err) => showParamError(err.message));
      });
    }

    Object.entries(dom.inputs).forEach(([key, el]) => {
      if (!el) return;
      const evtName = key === "algorithm" ? "change" : "input";
      el.addEventListener(evtName, () => {
        syncParamsFromInputs();
        showParamError(null);
        if (key === "algorithm") {
          setInputsDisabled(isLiveRunning());
          if (state.mode === "live") renderLiveMode();
        }
      });
    });

    window.addEventListener("keydown", (e) => {
      if (e.defaultPrevented || e.target.closest?.("button, input, textarea, select, a, [contenteditable]")) return;
      if (state.mode !== "replay") return;
      if (e.code === "Space") {
        e.preventDefault();
        togglePlay();
      } else if (e.code === "ArrowRight") {
        e.preventDefault();
        stepFrame(1);
      } else if (e.code === "ArrowLeft") {
        e.preventDefault();
        stepFrame(-1);
      }
    });

    window.addEventListener("beforeunload", () => {
      stopPlayback();
      closeEventSource();
    });
  }

  // Boot
  async function init() {
    bindEvents();
    try {
      const resp = await fetch("/api/cases");
      if (!resp.ok) {
        throw new Error(`Failed to fetch /api/cases (HTTP ${resp.status})`);
      }
      const data = await resp.json();
      state.cases = Array.isArray(data.cases) ? data.cases : [];
      state.caseMap = {};
      state.cases.forEach((c) => {
        if (c && c.scenario && c.scenario.key) {
          state.caseMap[c.scenario.key] = c;
        }
      });
      if (data.spec) state.spec = data.spec;
      if (data.economics_model) state.econModel = data.economics_model;
      if (data.default_ga_config) state.defaultGaConfig = data.default_ga_config;
      if (Array.isArray(data.constraint_names) && data.constraint_names.length === 12) {
        state.constraintNames = data.constraint_names.slice();
      }
      state.algorithms = Array.isArray(data.algorithms) ? data.algorithms : [];
      mountComparison({
        cases: state.cases,
        benchmark: data.multiseed_benchmark,
        algorithms: state.algorithms,
        span: state.spec?.span ?? 320,
        loadReplay: loadReplayBundle,
        loadAlgorithmReplay: loadAlgorithmReplayBundle,
        openReplay: async (caseKey) => {
          try {
            await selectCase(caseKey);
            const title = document.getElementById("stageTitle");
            title.focus({ preventScroll: true });
            document.getElementById("trussStage").scrollIntoView({ block: "start" });
          } catch (err) {
            showParamError(err.message);
          }
        },
        openAlgorithmReplay: async (algoKey) => {
          try {
            await openAlgorithmReplay(algoKey);
          } catch (err) {
            showParamError(err.message);
          }
        },
        runAlgorithmLive: async (algoKey) => {
          try {
            await runAlgorithmLive(algoKey);
          } catch (err) {
            showParamError(err.message);
          }
        },
      });

      const initialKey = state.caseMap.pulau_laut_crossing
        ? "pulau_laut_crossing"
        : (state.cases[0] && state.cases[0].scenario.key) || "pulau_laut_crossing";

      await selectCase(initialKey);
    } catch (err) {
      showParamError(`Initialization error: ${err.message}`);
    }
  }

  init();
})();
