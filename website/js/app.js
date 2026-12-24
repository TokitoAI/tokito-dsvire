import {
  BENCH_CASES,
  PIPELINE_STAGES,
  BENCHMARK_METRICS,
  buildEvidenceJson,
} from "./bench-data.js";

const THEME_KEY = "dsvire-theme";
const root = document.documentElement;
const prefersReduced = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// ------------------------------------------------------------------
// Theme switcher (dark default matching tokito.dev; light matches ui.tokito.dev)
// ------------------------------------------------------------------
const themeBtn = document.querySelector("[data-theme-toggle]");
function applyTheme(theme) {
  root.dataset.theme = theme;
  if (themeBtn) {
    themeBtn.setAttribute("aria-label", `Switch to ${theme === "dark" ? "light" : "dark"} theme`);
    themeBtn.dataset.theme = theme;
  }
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch {}
}
let initialTheme = "dark";
try {
  const saved = localStorage.getItem(THEME_KEY);
  if (saved === "light" || saved === "dark") initialTheme = saved;
} catch {}
applyTheme(initialTheme);
themeBtn?.addEventListener("click", () => {
  applyTheme(root.dataset.theme === "dark" ? "light" : "dark");
});

// ------------------------------------------------------------------
// Floating frosted header scroll state
// ------------------------------------------------------------------
const header = document.querySelector("[data-header]");
const onScroll = () => header?.classList.toggle("is-scrolled", window.scrollY > 18);
onScroll();
window.addEventListener("scroll", onScroll, { passive: true });

const navToggle = document.querySelector("[data-nav-toggle]");
const primaryNav = document.getElementById("primary-nav");
function closeNavigation() {
  navToggle?.setAttribute("aria-expanded", "false");
  navToggle?.setAttribute("aria-label", "Open navigation");
  primaryNav?.classList.remove("is-open");
}
navToggle?.addEventListener("click", (event) => {
  const isOpen = navToggle.getAttribute("aria-expanded") === "true";
  navToggle.setAttribute("aria-expanded", String(!isOpen));
  navToggle.setAttribute("aria-label", isOpen ? "Open navigation" : "Close navigation");
  primaryNav?.classList.toggle("is-open", !isOpen);
  if (!isOpen && event.detail === 0) primaryNav?.querySelector("a")?.focus({ preventScroll: true });
});
header?.querySelectorAll("a").forEach((link) => link.addEventListener("click", closeNavigation));
document.addEventListener("click", (event) => {
  if (!header?.contains(event.target)) closeNavigation();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && primaryNav?.classList.contains("is-open")) {
    closeNavigation();
    navToggle?.focus();
  }
});
window.addEventListener("resize", () => {
  if (window.innerWidth > 800) closeNavigation();
});

// ------------------------------------------------------------------
// Scroll reveal + animated benchmark bars
// ------------------------------------------------------------------
const revealEls = [...document.querySelectorAll("[data-reveal]")];
if ("IntersectionObserver" in window && !prefersReduced()) {
  const io = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          io.unobserve(entry.target);
        }
      }
    },
    { threshold: 0.12, rootMargin: "0px 0px -32px 0px" }
  );
  revealEls.forEach((el) => io.observe(el));
} else {
  revealEls.forEach((el) => el.classList.add("is-visible"));
}

// ------------------------------------------------------------------
// Interactive Evidence Bench (with skeleton loading state)
// ------------------------------------------------------------------
let activeCase = BENCH_CASES[0];
let activeRegionId = activeCase.regions[0]?.id ?? null;
let layerVisible = { pinout: true, table: true, package: true };
let loadingTimer = null;

const partsRow = document.getElementById("bench-parts");
const rerunBtn = document.getElementById("bench-rerun");
const benchSkeleton = document.getElementById("bench-skeleton");
const benchBody = document.getElementById("bench-body");
const svgStage = document.getElementById("page-svg");
const regionDetail = document.getElementById("region-detail");
const copyBtn = document.getElementById("copy-json");
const jsonPanel = document.getElementById("json-panel-evidence");
const layerButtons = [...document.querySelectorAll("[data-layer]")];

function renderParts() {
  if (!partsRow) return;
  partsRow.replaceChildren(
    ...BENCH_CASES.map((c) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "part-pill";
      btn.setAttribute("aria-pressed", String(c.id === activeCase.id));
      if (c.outcome === "identity_mismatch") btn.dataset.tone = "warn";
      const main = document.createElement("span");
      main.textContent = c.label;
      const sub = document.createElement("small");
      sub.textContent = c.sublabel;
      btn.append(main, sub);
      btn.addEventListener("click", () => selectCase(c.id));
      return btn;
    })
  );
}

function setLoading(isLoading) {
  if (!benchSkeleton || !benchBody) return;
  benchSkeleton.hidden = !isLoading;
  benchBody.hidden = isLoading;
}

function selectCase(id, { instant = false } = {}) {
  const next = BENCH_CASES.find((c) => c.id === id);
  if (!next) return;
  activeCase = next;
  activeRegionId = next.regions[0]?.id ?? null;
  [...partsRow.children].forEach((button, index) => {
    button.setAttribute("aria-pressed", String(BENCH_CASES[index].id === id));
  });

  clearTimeout(loadingTimer);
  const delay = instant || prefersReduced() ? 0 : 340;
  if (delay > 0) {
    setLoading(true);
    loadingTimer = setTimeout(() => {
      renderBench();
      setLoading(false);
    }, delay);
  } else {
    renderBench();
    setLoading(false);
  }
}

function renderSvgPage(c) {
  if (!svgStage) return;
  const ns = "http://www.w3.org/2000/svg";
  const el = (tag, attrs = {}, text = "") => {
    const node = document.createElementNS(ns, tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
    if (text) node.textContent = text;
    return node;
  };

  svgStage.replaceChildren();
  const W = 520;
  const H = 370;
  svgStage.setAttribute("viewBox", `0 0 ${W} ${H}`);

  // Paper chrome is a local illustration; it is not a rendered datasheet.
  svgStage.append(
    el("rect", { x: 10, y: 10, width: W - 20, height: H - 20, rx: 10, class: "doc-paper" }),
    el("rect", { x: 26, y: 24, width: 150, height: 8, rx: 3, class: "doc-bar doc-bar-strong" }),
    el("rect", { x: 380, y: 24, width: 114, height: 6, rx: 3, class: "doc-bar" })
  );

  // Subtle decorative text lines across page background
  for (let i = 0; i < 6; i++) {
    svgStage.append(
      el("rect", {
        x: 36,
        y: 62 + i * 16,
        width: i === 5 ? 92 : 138,
        height: 4,
        rx: 2,
        class: "doc-bar-soft",
      })
    );
  }

  if (c.outcome === "identity_mismatch") {
    svgStage.append(
      el("rect", {
        x: 70,
        y: 120,
        width: W - 140,
        height: 150,
        rx: 12,
        class: "abstain-box",
      }),
      el(
        "text",
        { x: W / 2, y: 184, "text-anchor": "middle", class: "abstain-title" },
        "Identity mismatch example"
      ),
      el(
        "text",
        { x: W / 2, y: 210, "text-anchor": "middle", class: "abstain-sub" },
        `Example mismatch: ${c.mpn} does not match ${c.package}`
      ),
      el(
        "text",
        { x: W / 2, y: 234, "text-anchor": "middle", class: "abstain-code" },
        "expected result: abstain · no check was run"
      )
    );
    return;
  }

  // Draw crisp schematic IC illustration inside pinout bbox
  const pinRegion = c.regions.find((r) => r.type === "pinout");
  if (pinRegion) {
    const px = pinRegion.bbox[0] * W;
    const py = pinRegion.bbox[1] * H;
    const pw = (pinRegion.bbox[2] - pinRegion.bbox[0]) * W;
    const ph = (pinRegion.bbox[3] - pinRegion.bbox[1]) * H;
    const bx = px + pw * 0.32;
    const by = py + ph * 0.24;
    const bw = pw * 0.36;
    const bh = ph * 0.56;
    svgStage.append(
      el("rect", { x: bx, y: by, width: bw, height: bh, rx: 4, class: "ic-body" }),
      el("circle", { cx: bx + 11, cy: by + 11, r: 3.5, class: "ic-dot" }),
      el(
        "text",
        {
          x: bx + bw / 2,
          y: by + bh / 2 + 3,
          "text-anchor": "middle",
          class: "ic-label",
        },
        c.label.slice(0, 7)
      )
    );
    for (let i = 0; i < 4; i++) {
      const ly = by + 12 + i * ((bh - 24) / 3);
      svgStage.append(
        el("line", { x1: bx - 16, y1: ly, x2: bx, y2: ly, class: "ic-pin" }),
        el("line", { x1: bx + bw, y1: ly, x2: bx + bw + 16, y2: ly, class: "ic-pin" })
      );
      const lp = c.pins[i];
      const rp = c.pins[7 - i];
      if (lp) {
        svgStage.append(
          el("text", { x: bx - 20, y: ly + 3, "text-anchor": "end", class: "ic-pin-text" }, `${lp[0]} ${lp[1]}`)
        );
      }
      if (rp) {
        svgStage.append(
          el("text", { x: bx + bw + 20, y: ly + 3, "text-anchor": "start", class: "ic-pin-text" }, `${rp[1]} ${rp[0]}`)
        );
      }
    }
  }

  // Draw crisp schematic rows inside table bbox
  const tableRegion = c.regions.find((r) => r.type === "table");
  if (tableRegion) {
    const tx = tableRegion.bbox[0] * W + 12;
    const ty = tableRegion.bbox[1] * H + 26;
    const tw = (tableRegion.bbox[2] - tableRegion.bbox[0]) * W - 24;
    for (let r = 0; r < 4; r++) {
      svgStage.append(
        el("line", {
          x1: tx,
          y1: ty + r * 18,
          x2: tx + tw,
          y2: ty + r * 18,
          class: "doc-rule",
        })
      );
      svgStage.append(
        el("rect", {
          x: tx + 6,
          y: ty + r * 18 + 6,
          width: 44,
          height: 5,
          rx: 2,
          class: "doc-bar-soft",
        }),
        el("rect", {
          x: tx + 74,
          y: ty + r * 18 + 6,
          width: 96,
          height: 5,
          rx: 2,
          class: "doc-bar",
        }),
        el("rect", {
          x: tx + 210,
          y: ty + r * 18 + 6,
          width: 140,
          height: 5,
          rx: 2,
          class: "doc-bar-soft",
        })
      );
    }
  }

  // Draw orderable row block
  const pkgRegion = c.regions.find((r) => r.type === "package");
  if (pkgRegion) {
    const kx = pkgRegion.bbox[0] * W + 12;
    const ky = pkgRegion.bbox[1] * H + 30;
    const kw = (pkgRegion.bbox[2] - pkgRegion.bbox[0]) * W - 24;
    svgStage.append(
      el("rect", { x: kx, y: ky, width: kw, height: 30, rx: 4, class: "pkg-row-highlight" }),
      el("text", { x: kx + 8, y: ky + 12, class: "ic-pin-text" }, c.mpn),
      el("text", { x: kx + 8, y: ky + 24, class: "ic-pin-text" }, c.package),
      el("rect", { x: kx, y: ky + 34, width: kw * 0.85, height: 6, rx: 2, class: "doc-bar-soft" }),
      el("rect", { x: kx, y: ky + 50, width: kw * 0.72, height: 6, rx: 2, class: "doc-bar-soft" }),
      el("rect", { x: kx, y: ky + 68, width: kw * 0.9, height: 6, rx: 2, class: "doc-bar-soft" })
    );
  }

  // Interactive clickable bounding-box overlays
  for (const r of c.regions) {
    if (!layerVisible[r.type]) continue;
    const x = r.bbox[0] * W;
    const y = r.bbox[1] * H;
    const w = (r.bbox[2] - r.bbox[0]) * W;
    const h = (r.bbox[3] - r.bbox[1]) * H;
    const isActive = r.id === activeRegionId;
    const tagLabel = r.label;
    const tagWidth = Math.min(164, Math.max(80, tagLabel.length * 7 + 14));
    const g = el("g", {
      class: `bbox bbox-${r.type}${isActive ? " is-active" : ""}`,
      tabindex: "0",
      role: "button",
      "aria-label": `Illustrative ${r.label} region`,
      "aria-pressed": String(isActive),
      "data-region-id": r.id,
    });
    g.append(
      el("rect", { x, y, width: w, height: h, rx: 6, class: "bbox-rect" }),
      el("rect", { x, y: y - 15, width: tagWidth, height: 15, rx: 4, class: "bbox-tag-bg" }),
      el("text", { x: x + 7, y: y - 4, class: "bbox-tag-text" }, tagLabel)
    );
    const selectRegion = () => {
      activeRegionId = r.id;
      renderSvgPage(c);
      renderRegionDetail(c);
      const selected = [...svgStage.querySelectorAll(".bbox")].find((item) => item.getAttribute("data-region-id") === r.id);
      selected?.focus({ preventScroll: true });
    };
    g.addEventListener("click", selectRegion);
    g.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        selectRegion();
      }
    });
    svgStage.append(g);
  }
}

function renderRegionDetail(c) {
  if (!regionDetail) return;
  regionDetail.replaceChildren();
  if (c.outcome === "identity_mismatch") {
    const p = document.createElement("p");
    p.textContent = c.abstainDetail;
    regionDetail.append(p);
    return;
  }
  const region = c.regions.find((r) => r.id === activeRegionId) || c.regions[0];
  if (!region) return;

  const head = document.createElement("div");
  head.className = "region-head";
  const title = document.createElement("strong");
  title.textContent = region.label;
  const pill = document.createElement("span");
  pill.className = "method-pill method-demo";
  pill.textContent = "Example";
  head.append(title, pill);
  regionDetail.append(head);
}

function renderJson(c) {
  if (!jsonPanel) return;
  jsonPanel.textContent = JSON.stringify(buildEvidenceJson(c), null, 2);
}

function renderBench() {
  const c = activeCase;
  renderSvgPage(c);
  renderRegionDetail(c);
  renderJson(c);
}

rerunBtn?.addEventListener("click", () => selectCase(activeCase.id));

for (const btn of layerButtons) {
  btn.addEventListener("click", () => {
    const key = btn.dataset.layer;
    layerVisible[key] = !layerVisible[key];
    btn.setAttribute("aria-pressed", String(layerVisible[key]));
    renderSvgPage(activeCase);
  });
}

copyBtn?.addEventListener("click", async () => {
  if (!jsonPanel) return;
  try {
    await navigator.clipboard.writeText(jsonPanel.textContent || "");
    const orig = copyBtn.textContent;
    copyBtn.textContent = "Copied";
    setTimeout(() => (copyBtn.textContent = orig), 1400);
  } catch {}
});

// ------------------------------------------------------------------
// Interactive pipeline explorer
// ------------------------------------------------------------------
const pipelineGrid = document.getElementById("pipeline-stages");
const pipelineDetail = document.getElementById("pipeline-detail");
let activeStageId = PIPELINE_STAGES[0].id;

function renderPipeline() {
  if (!pipelineGrid || !pipelineDetail) return;
  pipelineGrid.replaceChildren(
    ...PIPELINE_STAGES.map((s) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "stage-card";
      btn.setAttribute("aria-pressed", String(s.id === activeStageId));
      btn.dataset.status = s.status;

      const top = document.createElement("div");
      top.className = "stage-top";
      const num = document.createElement("span");
      num.className = "stage-step";
      num.textContent = s.step;
      const dot = document.createElement("span");
      dot.className = `status-dot status-${s.status}`;
      dot.setAttribute("aria-hidden", "true");
      top.append(num, dot);

      const name = document.createElement("strong");
      name.textContent = s.name;
      btn.append(top, name);
      btn.addEventListener("click", () => {
        activeStageId = s.id;
        for (const card of pipelineGrid.children) {
          card.setAttribute("aria-pressed", String(card === btn));
        }
        renderStageDetail();
      });
      return btn;
    })
  );

  renderStageDetail();
}

function renderStageDetail() {
  const stage = PIPELINE_STAGES.find((s) => s.id === activeStageId) || PIPELINE_STAGES[0];
  pipelineDetail.replaceChildren();
  const h = document.createElement("h3");
  h.textContent = stage.name;

  const summary = document.createElement("p");
  summary.textContent = stage.summary;
  pipelineDetail.append(h, summary);
}

// ------------------------------------------------------------------
// Measured benchmarks renderer (real README / STATUS.md values)
// ------------------------------------------------------------------
const benchGrid = document.getElementById("benchmark-cards");
if (benchGrid) {
  benchGrid.replaceChildren(
    ...BENCHMARK_METRICS.map((m) => {
      const card = document.createElement("article");
      card.className = "metric-card";
      const label = document.createElement("span");
      label.className = "metric-label";
      label.textContent = m.label;
      const val = document.createElement("strong");
      val.className = `metric-value tone-${m.tone}`;
      val.textContent = m.value;

      const track = document.createElement("div");
      track.className = "metric-track";
      const fill = document.createElement("div");
      fill.className = `metric-fill tone-${m.tone}`;
      fill.style.setProperty("--pct", `${m.pct}%`);
      track.append(fill);
      if (m.targetPct !== null) {
        const floor = document.createElement("div");
        floor.className = "metric-floor";
        floor.style.left = `${m.targetPct}%`;
        floor.title = `Frozen floor: ${m.targetPct}%`;
        track.append(floor);
      }

      card.append(label, val, track);
      return card;
    })
  );
}

// Initial paint
renderParts();
renderBench();
renderPipeline();
// Expose helper for deterministic screenshot verification
window.__dsvireBench = { selectCase, setLoading };
