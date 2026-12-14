"""Record a choreographed 1080p animated UI demo of BridgeEvo Studio with visible cursor."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright


SCRATCH_DIR = Path(
    r"C:\Users\Farhan\.gemini\antigravity\brain\a32e7d00-9b43-476e-a871-fe6c6dceac5c\scratch\demo_vid"
)
RAW_VIDEO_DIR = SCRATCH_DIR / "raw"

CURSOR_INIT_SCRIPT = """
(() => {
  const init = () => {
    if (document.getElementById("__demoCursor")) return;
    const style = document.createElement("style");
    style.textContent = `
      html { scroll-behavior: auto !important; }
      #__demoCursor {
        position: fixed;
        left: 960px;
        top: 540px;
        width: 32px;
        height: 32px;
        z-index: 2147483647;
        pointer-events: none;
        transform: translate(-2px, -2px);
        filter: drop-shadow(0 2px 6px rgba(5, 81, 239, 0.75)) drop-shadow(0 1px 2px rgba(0, 0, 0, 0.9));
      }
      .__demoRipple {
        position: fixed;
        width: 18px;
        height: 18px;
        border-radius: 999px;
        border: 3px solid #6D9DFF;
        background: rgba(5, 81, 239, 0.28);
        pointer-events: none;
        z-index: 2147483646;
        transform: translate(-50%, -50%) scale(0.4);
        opacity: 1;
        transition: transform 420ms cubic-bezier(0.22, 1, 0.36, 1), opacity 420ms ease-out;
      }
    `;
    (document.head || document.documentElement).appendChild(style);

    const el = document.createElement("div");
    el.id = "__demoCursor";
    el.innerHTML = `<svg viewBox="0 0 28 28" width="30" height="30" xmlns="http://www.w3.org/2000/svg">
      <path d="M4 3 L23 13 L14.5 15.6 L18.5 23.5 L15 25.2 L11 17.3 L5.2 21.8 Z"
            fill="#FFFFFF" stroke="#0D1117" stroke-width="2" stroke-linejoin="round"/>
    </svg>`;
    document.body.appendChild(el);

    const state = { x: 960, y: 540, anim: null };
    window.__demoCursor = {
      setPos(x, y) {
        state.x = x;
        state.y = y;
        el.style.left = x + "px";
        el.style.top = y + "px";
      },
      moveTo(tx, ty, durationMs) {
        return new Promise((resolve) => {
          const sx = state.x;
          const sy = state.y;
          const dx = tx - sx;
          const dy = ty - sy;
          const t0 = performance.now();
          const dur = Math.max(80, durationMs || 480);
          const step = (now) => {
            const u = Math.min(1, (now - t0) / dur);
            const ease = u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2;
            const cx = sx + dx * ease;
            const cy = sy + dy * ease;
            this.setPos(cx, cy);
            if (u < 1) {
              requestAnimationFrame(step);
            } else {
              resolve();
            }
          };
          requestAnimationFrame(step);
        });
      },
      clickEffect(x, y) {
        const rip = document.createElement("div");
        rip.className = "__demoRipple";
        rip.style.left = (x ?? state.x) + "px";
        rip.style.top = (y ?? state.y) + "px";
        document.body.appendChild(rip);
        requestAnimationFrame(() => {
          rip.style.transform = "translate(-50%, -50%) scale(2.8)";
          rip.style.opacity = "0";
        });
        setTimeout(() => rip.remove(), 460);
      },
      smoothScrollTo(targetY, durationMs) {
        return new Promise((resolve) => {
          const sy = window.scrollY;
          const dy = targetY - sy;
          const t0 = performance.now();
          const dur = Math.max(120, durationMs || 700);
          const step = (now) => {
            const u = Math.min(1, (now - t0) / dur);
            const ease = u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2;
            window.scrollTo(0, sy + dy * ease);
            if (u < 1) requestAnimationFrame(step);
            else resolve();
          };
          requestAnimationFrame(step);
        });
      },
    };
  };
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
"""


class Choreographer:
    def __init__(self, page: Page, t0: float) -> None:
        self.page = page
        self.t0 = t0

    def wait_until(self, target_sec: float) -> None:
        while True:
            rem = (self.t0 + target_sec) - time.monotonic()
            if rem <= 0:
                return
            self.page.wait_for_timeout(min(int(rem * 1000) + 10, 250))

    def move_to_xy(self, x: float, y: float, duration_ms: int = 550) -> None:
        self.page.evaluate("([x, y, d]) => window.__demoCursor.moveTo(x, y, d)", [x, y, duration_ms])
        self.page.mouse.move(x, y)

    def scroll_into_view(self, selector: str, pad_top: int = 120, duration_ms: int = 650) -> None:
        target_y = self.page.evaluate(
            """([sel, pad]) => {
              const el = document.querySelector(sel);
              if (!el) return null;
              const r = el.getBoundingClientRect();
              if (r.top >= 40 && r.bottom <= window.innerHeight - 40) return null;
              return Math.max(0, window.scrollY + r.top - pad);
            }""",
            [selector, pad_top],
        )
        if target_y is not None:
            self.page.evaluate("([y, d]) => window.__demoCursor.smoothScrollTo(y, d)", [target_y, duration_ms])

    def smooth_scroll_y(self, y: float, duration_ms: int = 750) -> None:
        self.page.evaluate("([y, d]) => window.__demoCursor.smoothScrollTo(y, d)", [y, duration_ms])

    def _center(self, selector: str, timeout_ms: int = 3000) -> tuple[float, float] | None:
        try:
            loc = self.page.locator(selector).first
            loc.wait_for(state="visible", timeout=timeout_ms)
            box = loc.bounding_box(timeout=timeout_ms)
        except Exception:
            return None
        if not box:
            return None
        return (box["x"] + box["width"] / 2.0, box["y"] + box["height"] / 2.0)

    def hover_focus(self, selector: str, move_ms: int = 600, offset_x: float = 0.0, offset_y: float = 0.0) -> None:
        self.scroll_into_view(selector, duration_ms=500)
        c = self._center(selector, timeout_ms=2500)
        if not c:
            return
        x, y = c[0] + offset_x, c[1] + offset_y
        self.move_to_xy(x, y, duration_ms=move_ms)

    def glide_and_click(self, selector: str, move_ms: int = 520) -> None:
        self.scroll_into_view(selector, duration_ms=480)
        c = self._center(selector, timeout_ms=3000)
        if not c:
            print(f"WARN: selector not found or invisible: {selector}", file=sys.stderr)
            return
        x, y = c
        self.move_to_xy(x, y, duration_ms=move_ms)
        self.page.evaluate("([x, y]) => window.__demoCursor.clickEffect(x, y)", [x, y])
        self.page.mouse.click(x, y)

    def drag_3d(self, dx: float = 240.0, dy: float = -40.0, steps: int = 36, step_ms: int = 45) -> None:
        c = self._center("#trussCanvas")
        if not c:
            return
        sx, sy = c[0] - dx * 0.35, c[1] + 20.0
        self.move_to_xy(sx, sy, duration_ms=420)
        self.page.evaluate("([x, y]) => window.__demoCursor.clickEffect(x, y)", [sx, sy])
        self.page.mouse.move(sx, sy)
        self.page.mouse.down()
        for i in range(1, steps + 1):
            u = i / steps
            ease = u * u * (3 - 2 * u)
            nx = sx + dx * ease
            ny = sy + dy * ease
            self.page.mouse.move(nx, ny)
            self.page.evaluate("([x, y]) => window.__demoCursor.setPos(x, y)", [nx, ny])
            self.page.wait_for_timeout(step_ms)
        self.page.mouse.up()


def run_smoke(ch: Choreographer) -> None:
    ch.wait_until(1.2)
    ch.glide_and_click("#langIdBtn", move_ms=420)
    ch.wait_until(2.8)
    ch.glide_and_click('#milestonePills [data-frame-idx="0"]', move_ms=420)
    ch.wait_until(4.4)
    ch.glide_and_click('#milestonePills [data-frame-idx="5"]', move_ms=420)
    ch.wait_until(6.0)


def run_full_choreography(ch: Choreographer, duration_sec: float) -> None:
    # 0-7s: Greeting -> switch to ID narrative on Selat Laut (Gen 250 showcase)
    ch.wait_until(2.5)
    ch.glide_and_click("#langIdBtn", move_ms=500)
    ch.wait_until(7.5)

    # 7.5-18s: Intro 320 m maritime crossing -> move pointer smoothly across bridge silhouette
    ch.hover_focus("#trussCanvas", move_ms=700, offset_x=-260, offset_y=-30)
    ch.wait_until(13.5)
    ch.hover_focus("#trussCanvas", move_ms=900, offset_x=240, offset_y=-30)

    # 19-33s: 543 mixed variables (deck, upper/lower chords, 414 pipes)
    ch.wait_until(19.5)
    ch.hover_focus("#trussCanvas", move_ms=800, offset_x=0, offset_y=20)
    ch.wait_until(25.5)
    ch.hover_focus("#stageMembers", move_ms=550)
    ch.wait_until(29.5)
    ch.hover_focus("#trussCanvas", move_ms=700, offset_x=-140, offset_y=-70)

    # 34-54s: FEA 2D + 12 constraints -> hover KPI cards & envelope
    ch.wait_until(34.5)
    ch.hover_focus("#kpiStatusVal", move_ms=550)
    ch.wait_until(41.5)
    ch.hover_focus("#kpiClearanceVal", move_ms=550)
    ch.wait_until(46.5)
    ch.hover_focus("#kpiCrownVal", move_ms=550)
    ch.wait_until(50.5)
    ch.hover_focus("#trussCanvas", move_ms=650, offset_x=180, offset_y=-110)

    # 55-75s: "Pada Generasi 0 yang tampil di layar..." -> click Gen 0 milestone!
    ch.wait_until(55.4)
    ch.glide_and_click('#milestonePills [data-frame-idx="0"]', move_ms=550)
    ch.wait_until(62.2)
    ch.hover_focus("#kpiStatusVal", move_ms=550)
    ch.wait_until(67.5)
    ch.hover_focus("#trussCanvas", move_ms=800, offset_x=0, offset_y=15)

    # 76-90s: Phase 1 Gen 0 -> Gen 57 feasibility-first Deb ranking
    ch.wait_until(81.5)
    ch.glide_and_click('#milestonePills [data-frame-idx="1"]', move_ms=480)  # Gen 25
    ch.wait_until(90.4)
    ch.glide_and_click('#milestonePills [data-frame-idx="2"]', move_ms=480)  # Gen 57 First Feasible!
    ch.wait_until(93.5)
    ch.hover_focus("#kpiMassVal", move_ms=550)
    ch.wait_until(98.5)
    ch.hover_focus("#trussCanvas", move_ms=750, offset_x=0, offset_y=45)

    # 106-132s: Phase 2 Gen 57 -> 250 mass minimization (-65.8%, 2,329.3 t, 279 active)
    ch.wait_until(106.8)
    ch.glide_and_click('#milestonePills [data-frame-idx="3"]', move_ms=460)  # Gen 125
    ch.wait_until(111.5)
    ch.glide_and_click('#milestonePills [data-frame-idx="4"]', move_ms=460)  # Gen 187
    ch.wait_until(116.5)
    ch.glide_and_click('#milestonePills [data-frame-idx="5"]', move_ms=460)  # Gen 250 Winner!
    ch.wait_until(119.5)
    ch.hover_focus("#kpiMassVal", move_ms=520)
    ch.wait_until(125.5)
    ch.hover_focus("#stageMembers", move_ms=520)

    # 133-149.5s: Utilization mode -> Diameter mode -> 3D view + smooth rotate!
    ch.wait_until(132.8)
    ch.glide_and_click('[data-color-mode="utilization"]', move_ms=480)
    ch.wait_until(135.5)
    ch.hover_focus("#trussCanvas", move_ms=650, offset_x=-80, offset_y=0)
    ch.wait_until(139.4)
    ch.glide_and_click('[data-color-mode="diameter"]', move_ms=480)
    ch.wait_until(144.0)
    ch.glide_and_click('[data-view-mode="3d"]', move_ms=480)
    ch.wait_until(145.0)
    ch.drag_3d(dx=250.0, dy=-35.0, steps=42, step_ms=65)

    # 150.5-183s: Switch back 2D/Structure cleanly & scroll to Convergence + 12 Constraints + Breakdown
    ch.wait_until(150.0)
    ch.glide_and_click('[data-view-mode="2d"]', move_ms=420)
    ch.glide_and_click('[data-color-mode="structure"]', move_ms=400)
    ch.wait_until(151.4)
    ch.scroll_into_view("#convergenceCard", pad_top=90, duration_ms=700)
    ch.wait_until(153.5)
    ch.hover_focus("#convergenceCard", move_ms=600, offset_x=-140, offset_y=-10)
    ch.wait_until(161.5)
    ch.hover_focus("#convergenceCard", move_ms=800, offset_x=130, offset_y=45)

    ch.wait_until(167.3)
    ch.hover_focus("#constraintsCard", move_ms=600, offset_x=-60, offset_y=-30)
    ch.wait_until(174.5)
    ch.hover_focus("#breakdownCard", move_ms=600, offset_x=0, offset_y=55)

    # 183.5-194s: 5 random seeds reliability -> briefly highlight narrative/metrics
    ch.wait_until(184.0)
    ch.scroll_into_view("#narrativeCard", pad_top=120, duration_ms=650)
    ch.hover_focus("#narrativeCard", move_ms=550)

    # 194-241s: Scroll to Compare -> 3 Case Studies (Bridge Designs tab)
    ch.wait_until(194.5)
    ch.scroll_into_view("#comparison", pad_top=60, duration_ms=700)
    ch.wait_until(203.2)
    ch.hover_focus('.comparison-design:nth-child(1)', move_ms=550)
    ch.wait_until(209.2)
    ch.hover_focus('.comparison-design:nth-child(2)', move_ms=550)
    ch.wait_until(216.6)
    ch.hover_focus('.comparison-design:nth-child(3)', move_ms=550)
    ch.wait_until(234.8)
    ch.hover_focus('.comparison-design:nth-child(1) .design-metrics', move_ms=550, offset_y=65)

    # 242.8-294s: Switch to Algorithms tab -> inspect 5 algorithms -> open replay if desired
    ch.wait_until(242.8)
    ch.glide_and_click('#comparisonModes [data-comparison="algorithms"]', move_ms=480)
    ch.wait_until(246.0)
    ch.hover_focus("#algorithmComparison table", move_ms=650)
    ch.wait_until(256.0)
    ch.hover_focus('.comparison-algo-card[data-algo-key="random_search"]', move_ms=600)
    ch.wait_until(260.0)
    ch.hover_focus('.comparison-algo-card[data-algo-key="de_current_to_best"]', move_ms=500)
    ch.wait_until(264.0)
    ch.hover_focus('.comparison-algo-card[data-algo-key="pso"]', move_ms=500)
    ch.wait_until(269.4)
    ch.hover_focus('.comparison-algo-card[data-algo-key="es_1_plus_lambda"]', move_ms=550)
    ch.wait_until(283.8)
    ch.hover_focus('.comparison-algo-card[data-algo-key="structured_ga"]', move_ms=550)
    ch.wait_until(290.4)
    ch.hover_focus('#algorithmComparison', move_ms=700, offset_x=0, offset_y=-40)

    # 294.8-313s: Live GA mode -> inspect editable parameters -> start a real Live GA run!
    ch.wait_until(294.8)
    ch.smooth_scroll_y(0, duration_ms=700)
    ch.wait_until(296.0)
    ch.glide_and_click("#modeLiveBtn", move_ms=480)
    ch.wait_until(299.8)
    ch.scroll_into_view("#paramsCard", pad_top=90, duration_ms=650)
    ch.hover_focus("#param_ceiling_offset", move_ms=450)
    ch.wait_until(302.5)
    ch.hover_focus("#param_algorithm", move_ms=450)
    # Use a fast demo run (Pop=16, Gen=30) so SSE streaming clearly progresses and completes nicely
    ch.page.fill("#param_population", "16")
    ch.page.dispatch_event("#param_population", "input")
    ch.page.fill("#param_generations", "30")
    ch.page.dispatch_event("#param_generations", "input")
    ch.wait_until(305.5)
    ch.smooth_scroll_y(0, duration_ms=600)
    ch.wait_until(306.5)
    ch.glide_and_click("#startLiveBtn", move_ms=480)
    ch.wait_until(310.0)
    ch.hover_focus("#liveProgressText", move_ms=550)

    # 313.5-end: Closing + academic disclaimer at 326.5s
    ch.wait_until(326.2)
    ch.scroll_into_view(".disclaimer-box", pad_top=140, duration_ms=650)
    ch.hover_focus(".disclaimer-box", move_ms=600)
    ch.wait_until(341.0)
    ch.smooth_scroll_y(0, duration_ms=700)
    ch.hover_focus("#trussCanvas", move_ms=600)
    ch.wait_until(duration_sec)


def run_segment2(page: Page, t_video_open: float, start_offset: float, duration_sec: float) -> None:
    """Prep page to #comparison state, print exact trim timestamp, then record 242.5..347.2s."""
    # Move directly to ID mode & #comparison so segment 2 starts seamlessly where part 1 cut off
    page.locator("#langIdBtn").click()
    page.wait_for_timeout(120)
    page.evaluate(
        """() => {
          const el = document.querySelector('#comparison');
          if (el) window.scrollTo(0, Math.max(0, window.scrollY + el.getBoundingClientRect().top - 60));
        }"""
    )
    page.wait_for_timeout(150)

    prep_end = time.monotonic() - t_video_open
    print(f"SEG2_TRIM_START: {prep_end:.3f}", flush=True)

    # Set timeline origin so t = start_offset maps to right now!
    t0 = time.monotonic() - start_offset
    ch = Choreographer(page, t0)

    # 242.8-294s: Switch to Algorithms tab -> inspect 5 algorithms
    ch.glide_and_click('#comparisonModes [data-comparison="algorithms"]', move_ms=450)
    ch.wait_until(246.0)
    ch.hover_focus("#algorithmComparison table", move_ms=650)
    ch.wait_until(256.0)
    ch.hover_focus('.comparison-algo-card[data-algo-key="random_search"]', move_ms=580)
    ch.wait_until(260.0)
    ch.hover_focus('.comparison-algo-card[data-algo-key="de_current_to_best"]', move_ms=500)
    ch.wait_until(264.0)
    ch.hover_focus('.comparison-algo-card[data-algo-key="pso"]', move_ms=500)
    ch.wait_until(269.4)
    ch.hover_focus('.comparison-algo-card[data-algo-key="es_1_plus_lambda"]', move_ms=550)
    ch.wait_until(283.8)
    ch.hover_focus('.comparison-algo-card[data-algo-key="structured_ga"]', move_ms=550)
    ch.wait_until(290.4)
    ch.hover_focus('#algorithmComparison', move_ms=650, offset_x=0, offset_y=-40)

    # 294.8-313s: Live GA mode -> inspect editable parameters -> start a real Live GA run!
    ch.wait_until(294.8)
    ch.smooth_scroll_y(0, duration_ms=700)
    ch.wait_until(296.0)
    ch.glide_and_click("#modeLiveBtn", move_ms=480)
    ch.wait_until(299.8)
    ch.scroll_into_view("#paramsCard", pad_top=90, duration_ms=650)
    ch.hover_focus("#param_ceiling_offset", move_ms=450)
    ch.wait_until(302.5)
    ch.hover_focus("#param_algorithm", move_ms=450)
    ch.page.fill("#param_population", "16")
    ch.page.dispatch_event("#param_population", "input")
    ch.page.fill("#param_generations", "30")
    ch.page.dispatch_event("#param_generations", "input")
    ch.wait_until(305.5)
    ch.smooth_scroll_y(0, duration_ms=600)
    ch.wait_until(306.5)
    ch.glide_and_click("#startLiveBtn", move_ms=480)
    ch.wait_until(310.0)
    ch.hover_focus("#liveProgressText", move_ms=550)

    # 313.5-end: Closing + academic disclaimer at 326.2s
    ch.wait_until(326.2)
    ch.scroll_into_view(".disclaimer-box", pad_top=140, duration_ms=650)
    ch.hover_focus(".disclaimer-box", move_ms=600)
    ch.wait_until(341.0)
    ch.smooth_scroll_y(0, duration_ms=700)
    ch.hover_focus("#trussCanvas", move_ms=600)
    ch.wait_until(duration_sec)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8080")
    parser.add_argument("--duration", type=float, default=347.2)
    parser.add_argument("--start-offset", type=float, default=242.5)
    parser.add_argument("--smoke", action="store_true", help="Run fast 6s smoke verification")
    parser.add_argument("--segment2", action="store_true", help="Record 242.5..347.2s segment cleanly")
    args = parser.parse_args()

    RAW_VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    for old in RAW_VIDEO_DIR.glob("*.webm"):
        old.unlink(missing_ok=True)

    video_path: Path | None = None
    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome",
            headless=True,
        )
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            record_video_dir=str(RAW_VIDEO_DIR),
            record_video_size={"width": 1920, "height": 1080},
            device_scale_factor=1,
        )
        t0 = time.monotonic()
        page = context.new_page()
        page.add_init_script(CURSOR_INIT_SCRIPT)
        try:
            page.goto(args.url, wait_until="networkidle")
            page.wait_for_selector("#milestonePills button", timeout=15000)
            page.wait_for_timeout(300)
            ch = Choreographer(page, t0)
            if args.smoke:
                run_smoke(ch)
            elif args.segment2:
                run_segment2(page, t0, args.start_offset, args.duration)
            else:
                run_full_choreography(ch, args.duration)
        finally:
            if page.video:
                video_path = Path(page.video.path())
            context.close()
            browser.close()

    if video_path and video_path.exists():
        print(f"RECORDED_VIDEO: {video_path} size={video_path.stat().st_size}")
    else:
        raise RuntimeError("No video output generated by Playwright.")


if __name__ == "__main__":
    main()
