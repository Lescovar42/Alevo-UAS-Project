const HALF_DECK_WIDTH = 6;
export const BRACING_COLOR = "#a8bad1";
export const DEFAULT_CAMERA = Object.freeze({ yaw: 0.50, pitch: 0.53, zoom: 1 });

export function drawBridge3D(ctx, width, height, scenario, frame, options) {
  const { span, deckThickness, camera, memberColor, channelColor } = options;
  const sinYaw = Math.sin(camera.yaw);
  const cosYaw = Math.cos(camera.yaw);
  const sinPitch = Math.sin(camera.pitch);
  const cosPitch = Math.cos(camera.pitch);
  const water = scenario.high_water;
  const nodes = frame?.nodes ?? [];
  const deck = frame?.deck ?? [];
  const roof = scenario.channel_roof;
  const [channelStart, channelEnd] = scenario.channel ?? [];
  const hasChannel = channelStart < channelEnd && channelStart >= 0 && channelEnd <= span && roof >= water;
  const top = Math.max(hasChannel ? roof : water, ...nodes.map(([, y]) => y));
  const bottom = Math.min(water, ...nodes.map(([, y]) => y));
  const centerY = (top + bottom) / 2;
  const waterHalfWidth = Math.min(34, span / 8);

  function rotate(x, y, z) {
    const dx = x - span / 2;
    const dy = y - centerY;
    const away = -dx * sinYaw + z * cosYaw;
    return {
      x: dx * cosYaw + z * sinYaw,
      y: -dy * cosPitch - away * sinPitch,
      depth: away * cosPitch - dy * sinPitch,
    };
  }

  // Fit in screen space so the equally scaled model fits at any viewing angle.
  const corners = [];
  for (const x of [0, span]) {
    for (const y of [bottom, top]) {
      for (const z of [-waterHalfWidth, waterHalfWidth]) corners.push(rotate(x, y, z));
    }
  }
  const extentX = Math.max(...corners.map(p => Math.abs(p.x)));
  const extentY = Math.max(...corners.map(p => Math.abs(p.y)));
  const scale = camera.zoom * Math.min((width - 36) / (2 * extentX), (height - 28) / (2 * extentY));
  function project(x, y, z) {
    const p = rotate(x, y, z);
    return { x: width / 2 + p.x * scale, y: height / 2 + p.y * scale, depth: p.depth };
  }

  function paintFace(points, fill, border) {
    ctx.beginPath();
    ctx.moveTo(points[0].x, points[0].y);
    points.slice(1).forEach(p => ctx.lineTo(p.x, p.y));
    ctx.closePath();
    ctx.fillStyle = fill;
    ctx.fill();
    if (border) {
      ctx.strokeStyle = border;
      ctx.lineWidth = 0.75;
      ctx.stroke();
    }
  }

  function paintLine(a, b, color, lineWidth, dashed) {
    if (dashed) ctx.setLineDash([5, 4]);
    ctx.strokeStyle = color;
    ctx.lineWidth = lineWidth;
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    ctx.lineTo(b.x, b.y);
    ctx.stroke();
    if (dashed) ctx.setLineDash([]);
  }

  if (!frame || !nodes.length) {
    ctx.fillStyle = "#bbc5d5";
    ctx.font = "13px 'Segoe UI', system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("Awaiting bridge geometry", width / 2, height / 2);
    return;
  }

  ctx.lineCap = "round";
  ctx.lineJoin = "round";

  const surfaces = [];
  function queueFace(points, fill, border) {
    const depth = points.reduce((sum, point) => sum + point.depth, 0) / points.length;
    surfaces.push({ depth, points, fill, border });
  }
  function queueLine(a, b, color, lineWidth, opacity = 1, dashed = false) {
    surfaces.push({ depth: (a.depth + b.depth) / 2, a, b, color, lineWidth, opacity, dashed });
  }

  // Split the water grid at the channel boundaries so the highlight uses the modeled span.
  const lowZ = -waterHalfWidth;
  const highZ = waterHalfWidth;
  const marks = Array.from({ length: 17 }, (_, i) => i * span / 16);
  if (hasChannel) marks.push(channelStart, channelEnd);
  const stations = [...new Set(marks)].sort((a, b) => a - b);
  for (let i = 1; i < stations.length; i++) {
    const a = stations[i - 1];
    const b = stations[i];
    const inChannel = hasChannel && a >= channelStart && b <= channelEnd;
    queueFace([
      project(a, water, lowZ), project(b, water, lowZ),
      project(b, water, highZ), project(a, water, highZ),
    ], inChannel ? "#183b4b" : "#122135", inChannel ? "#31576c" : "#263c57");
  }
  if (hasChannel) {
    const footprint = [
      [channelStart, -HALF_DECK_WIDTH], [channelEnd, -HALF_DECK_WIDTH],
      [channelEnd, HALF_DECK_WIDTH], [channelStart, HALF_DECK_WIDTH],
    ];
    for (const [i, [x, z]] of footprint.entries()) {
      const [nextX, nextZ] = footprint[(i + 1) % footprint.length];
      const corner = project(x, roof, z);
      queueLine(corner, project(nextX, roof, nextZ), channelColor, 1.15, 0.9, true);
      queueLine(corner, project(x, water, z), channelColor, 1, 0.72, true);
    }
  }

  const front = nodes.map(([x, y]) => project(x, y, -HALF_DECK_WIDTH));
  const back = nodes.map(([x, y]) => project(x, y, HALF_DECK_WIDTH));
  const frontLight = 0.76 + 0.17 * cosYaw;
  for (const [i, [a, b]] of (frame.edges ?? []).entries()) {
    if (!front[a] || !front[b]) continue;
    const diameter = frame.diam_mm?.[i] ?? 610;
    const lineWidth = Math.max(0.8, Math.min(5, (0.48 + diameter / 760) * Math.sqrt(scale)));
    const color = memberColor(frame, i);
    queueLine(back[a], back[b], color, lineWidth, 1.48 - frontLight);
    queueLine(front[a], front[b], color, lineWidth, frontLight);
  }

  // Node stations are ordered deck, upper chord, lower chord in the 2D frame.
  // Cross ties and alternating diagonals complete each illustrative lateral truss.
  const stationCount = deck.length;
  if (stationCount > 1 && nodes.length === stationCount * 3) {
    for (const [start, opacity] of [[stationCount, 0.9], [stationCount * 2, 0.72]]) {
      const braceWidth = Math.max(0.85, Math.min(2.3, 0.85 * Math.sqrt(scale)));
      for (let bay = 0; bay < stationCount; bay++) {
        const i = start + bay;
        queueLine(front[i], back[i], BRACING_COLOR, braceWidth, opacity);
        if (bay === stationCount - 1) continue;
        const [a, b] = bay % 2 ? [back[i], front[i + 1]] : [front[i], back[i + 1]];
        queueLine(a, b, BRACING_COLOR, braceWidth, opacity);
      }
    }
  }

  for (let i = 1; i < deck.length; i++) {
    const [x1, y1] = deck[i - 1];
    const [x2, y2] = deck[i];
    const left1 = project(x1, y1, -HALF_DECK_WIDTH);
    const left2 = project(x2, y2, -HALF_DECK_WIDTH);
    const right1 = project(x1, y1, HALF_DECK_WIDTH);
    const right2 = project(x2, y2, HALF_DECK_WIDTH);
    queueFace([left1, left2, right2, right1], "#3c4b63");
    queueFace([
      left1, left2, project(x2, y2 - deckThickness, -HALF_DECK_WIDTH),
      project(x1, y1 - deckThickness, -HALF_DECK_WIDTH),
    ], "#263950");
    queueFace([
      right1, right2, project(x2, y2 - deckThickness, HALF_DECK_WIDTH),
      project(x1, y1 - deckThickness, HALF_DECK_WIDTH),
    ], "#202e44");
    queueLine(left1, left2, "#d9e7ff", 1.25, 0.95);
    queueLine(right1, right2, "#a5b9d6", 1.1, 0.90);
  }

  surfaces.sort((a, b) => b.depth - a.depth);
  for (const surface of surfaces) {
    if (surface.points) paintFace(surface.points, surface.fill, surface.border);
    else {
      ctx.globalAlpha = surface.opacity;
      paintLine(surface.a, surface.b, surface.color, surface.lineWidth, surface.dashed);
      ctx.globalAlpha = 1;
    }
  }
}
