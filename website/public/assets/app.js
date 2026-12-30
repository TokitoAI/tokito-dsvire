import { BENCH_CASES, buildEvidenceJson } from "./bench-data.js";

const byId = (id) => document.getElementById(id);
const menu = byId("menu");
const nav = byId("nav");
function setMenu(open) {
  nav.classList.toggle("open", open);
  menu.setAttribute("aria-expanded", String(open));
  menu.textContent = open ? "Close" : "Menu";
}
menu.hidden = false;
menu.onclick = () => setMenu(!nav.classList.contains("open"));
nav.onclick = () => setMenu(false);
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && nav.classList.contains("open")) {
    setMenu(false);
    menu.focus();
  }
});

function enableCopy(button, source) {
  if (!navigator.clipboard) return;
  button.hidden = false;
  const label = button.textContent;
  let timer;
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(source.textContent);
      button.textContent = "Copied";
    } catch {
      const range = document.createRange();
      range.selectNodeContents(source);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      button.textContent = "Select and copy";
    }
    clearTimeout(timer);
    timer = setTimeout(() => (button.textContent = label), 2000);
  };
}
enableCopy(byId("copy"), byId("command"));

let part = BENCH_CASES[0];
let view = 0;
let pin = "1";
const views = document.querySelectorAll(".views button");
const detail = byId("detail");
const drawing = byId("drawing");

// The diagram is a top view. The right-hand leads run from 8 down to 5.
function drawPackage() {
  if (!part.pins.length) {
    drawing.innerHTML =
      '<div class="mismatch"><b>Package mismatch</b><p>LM358DR is registered for SOIC-8. The request specified TSSOP-8. No regions would be returned.</p></div>';
    return;
  }
  const leads = part.pins
    .map(([number, name, type]) => {
      const left = number <= 4;
      const y = 76 + (left ? number - 1 : 8 - number) * 56;
      const x = left ? 149 : 451;
      return `<g class="${type}" data-pin="${number}">
      <rect x="${left ? 174 : 388}" y="${y - 13}" width="38" height="26" rx="3" fill="url(#lead)"/>
      <path d="M${x} ${y}h${left ? 25 : -25}" stroke="currentColor" stroke-width="2"/>
      <circle cx="${x}" cy="${y}" r="4" fill="currentColor"/>
      <text x="${left ? 135 : 465}" y="${y + 7}" text-anchor="${left ? "end" : "start"}" fill="currentColor" font-size="21">${name}</text>
      <text x="${left ? 234 : 366}" y="${y + 6}" font-size="17">${number}</text></g>`;
    })
    .join("");
  drawing.innerHTML = `<svg viewBox="0 0 600 320" role="img" aria-label="${part.mpn} top view, pin 1 at upper left. Pin names are in the table.">
    <defs><linearGradient id="lead"><stop stop-color="#778599"/><stop offset=".45" stop-color="#e0e6ef"/><stop offset="1" stop-color="#8596ac"/></linearGradient></defs>
    <path d="M19 42V20H41 M559 20h22v22 M581 278v22h-22 M41 300H19v-22" stroke="var(--accent)" stroke-width="2" fill="none"/>
    <rect x="210" y="31" width="180" height="258" rx="10" fill="var(--body-fill)" stroke="var(--line-strong)" stroke-width="2"/>
    <path d="M284 32a16 16 0 0 0 32 0" fill="var(--stage)" stroke="var(--line-strong)" />
    <circle cx="232" cy="49" r="5" fill="var(--muted)"/>
    <text transform="translate(307 160) rotate(-90)" fill="var(--muted)" font-size="21" letter-spacing="2">${part.mpn}</text>
    ${leads}</svg>`;
}

function selectPin(number) {
  pin = number;
  document.querySelectorAll("[data-pin]").forEach((el) => {
    const selected = el.dataset.pin === pin;
    el.classList.toggle("selected", selected);
    if (el.tagName === "BUTTON") el.setAttribute("aria-pressed", String(selected));
  });
  byId("status").textContent = pin ? "Pin " + pin + " · " + part.pins[pin - 1][1] : "No match";
}
function showRegion(index) {
  const region = part.regions[index];
  const [left, top, right, bottom] = region.bbox;
  const x = 186 + left * 228,
    y = 10 + top * 300;
  const w = (right - left) * 228,
    h = (bottom - top) * 300;
  drawing.innerHTML = `<svg viewBox="0 0 600 320" role="img" aria-label="${region.caption}, normalized bounds ${region.bbox.join(", ")}">
    <defs><pattern id="lines" width="200" height="10" patternUnits="userSpaceOnUse">
    <path d="M0 5h188" stroke="var(--line-strong)" stroke-width="3"/></pattern></defs>
    <rect x="186" y="10" width="228" height="300" rx="4" fill="var(--body-fill)" stroke="var(--line-strong)"/>
    <text x="300" y="37" font-size="16">${part.mpn}</text>
    <path d="M205 52h92v125h-92zM305 52h90v125h-90zM205 193h190v89h-190z" fill="url(#lines)"/>
    <rect x="${x}" y="${y}" width="${w}" height="${h}" fill="var(--accent)" fill-opacity=".18" stroke="var(--accent)" stroke-width="2"/>
    <path d="M${x + w} ${y + h / 2}H450" stroke="var(--accent)" stroke-dasharray="4 3"/>
    <text x="515" y="${y + h / 2 + 5}" font-size="16" fill="var(--accent)">${region.label}</text>
  </svg>`;
  byId("legend").textContent = "Bounds · " + region.bbox.join(" / ");
  byId("status").textContent = region.label + " · " + region.page;
  detail
    .querySelectorAll("[data-region]")
    .forEach((button, i) => button.setAttribute("aria-pressed", String(i === index)));
}

function showDetail() {
  views.forEach((button, i) => button.setAttribute("aria-pressed", String(i === view)));
  if (view === 0) {
    detail.innerHTML = part.pins.length
      ? part.pins
          .map(
            ([number, name, type]) =>
              `<button class="row ${type}" data-pin="${number}"><span>${number}</span><strong>${name}</strong><span>${type}</span></button>`,
          )
          .join("")
      : "<p>Pin table withheld. Check the orderable part number and package before continuing.</p>";
  } else if (view === 1) {
    detail.innerHTML = `<dl><dt>Manufacturer</dt><dd>${part.manufacturer}</dd><dt>Document</dt><dd>${part.datasheetId}</dd><dt>Revision</dt><dd>${part.revision}</dd><dt>Document SHA-256</dt><dd><code>${part.sha256}</code></dd><dt>Example regions</dt><dd>${part.regions.map((r, i) => `<button class="region" data-region="${i}">${r.label}</button>`).join("") || "None"}</dd></dl>`;
  } else {
    detail.innerHTML = '<button class="button" hidden>Copy JSON</button><pre tabindex="0"></pre>';
    detail.querySelector("pre").textContent = JSON.stringify(buildEvidenceJson(part), null, 2);
    enableCopy(detail.querySelector("button"), detail.querySelector("pre"));
  }
  if (view === 1 && part.regions.length) {
    detail
      .querySelectorAll("[data-region]")
      .forEach((button, i) => (button.onclick = () => showRegion(i)));
    showRegion(0);
    return;
  }
  byId("legend").innerHTML = [...new Set(part.pins.map((p) => p[2]))]
    .map((type) => `<span class="${type}">${type}</span>`)
    .join("");
  drawPackage();
  selectPin(pin);
}
function choose(item) {
  part = item;
  pin = item.pins.length ? "1" : null;
  byId("part").textContent = item.mpn;
  byId("package").textContent = item.package;
  for (const button of byId("parts").children)
    button.setAttribute("aria-pressed", String(button.value === item.id));
  showDetail();
}
for (const item of BENCH_CASES) {
  const button = document.createElement("button");
  button.value = item.id;
  button.textContent = item.pins.length ? item.mpn : "Mismatch";
  button.onclick = () => choose(item);
  byId("parts").append(button);
}
views.forEach(
  (button, i) =>
    (button.onclick = () => {
      view = i;
      showDetail();
    }),
);
byId("explorer").onclick = (event) => {
  const lead = event.target.closest("[data-pin]");
  if (!lead) return;
  selectPin(lead.dataset.pin);
  if (view !== 0) {
    view = 0;
    showDetail();
  }
};
choose(part);
byId("explorer").hidden = false;
