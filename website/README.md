# DS-ViRe website workspace

Owned web workspace for the browser-facing surface tracked in
[issue #188](https://github.com/TokitoAI/tokito-dsvire/issues/188) and planned
for the hosted review and contribution application in
[issue #159](https://github.com/TokitoAI/tokito-dsvire/issues/159).

**Status:** public landing page and interactive `tokito_ui` WebAssembly
walkthrough prototype. No tenant data, upload flows, API integration, or
deployment config is included in this folder yet. Automated generated-symbol
publication remains gated upstream (see [issue #182](https://github.com/TokitoAI/tokito-dsvire/issues/182)
and [`docs/STATUS.md`](../docs/STATUS.md)), so the page explicitly marks the
product as research & preview.

## Directory layout

```text
website/
├── README.md                  # Architecture, stack decision, build, and checks
├── .gitignore                 # Excludes built pkg/, target/, and *.wasm files
├── index.html                 # Semantic HTML landing page (accessible text fallback)
├── styles/
│   └── site.css               # Responsive dark theme aligned with tokito.dev / mcp.tokito.dev
├── js/
│   └── load-walkthrough.js    # Progressive loader with fallback if WASM fails
├── walkthrough/               # Rust/eframe WebAssembly crate reusing tokito_ui 1.0.0
│   ├── Cargo.toml             # Includes [profile.site] matching TokitoAI/ui
│   ├── Cargo.lock             # Locked dependency graph
│   └── src/
│       └── lib.rs             # Interactive Identify -> Retrieve -> Review walkthrough
└── assets/
    └── screenshots/           # Desktop, mobile, and interactive verification captures
        ├── desktop-1280x800.png
        ├── mobile-390x844.png
        ├── mobile-390x844-retrieve.png
        └── mobile-320x568.png
```

Built WebAssembly artifacts (`walkthrough/pkg/`, `walkthrough/target/`, and
`*.wasm`) are intentionally gitignored and reproduced from source.

## Screenshots

| Desktop (`1280×800`) | Mobile (`390×844`) |
| --- | --- |
| ![Desktop 1280x800](assets/screenshots/desktop-1280x800.png) | ![Mobile 390x844](assets/screenshots/mobile-390x844.png) |

| Mobile interactive (`Retrieve` clicked → Step 2 of 3) | Compact mobile (`320×568`) |
| --- | --- |
| ![Mobile interactive Retrieve step](assets/screenshots/mobile-390x844-retrieve.png) | ![Mobile 320x568](assets/screenshots/mobile-320x568.png) |

## Product and privacy boundaries

`dsvire.tokito.dev` is the hosted service boundary. The website keeps public
content strictly separate from tenant-scoped documents and review artifacts:

- **Public routes (`/` and `/docs/*`):** product overview, evidence contracts,
  evaluation policy, license/rights notices, and project status. Never contains
  uploaded PDFs, tenant crops, review artifacts, or service credentials.
- **Planned authenticated application (`/app/*`, issue #159):** tenant-scoped
  PDF upload, durable progress/reconnect, evidence preview and correction,
  validation, deterministic ZIP download, retention controls, and an explicit,
  separately confirmed public catalog contribution flow. Follow
  [`docs/SERVICE_ARCHITECTURE.md`](../docs/SERVICE_ARCHITECTURE.md).

## Frontend stack and TokitoUI fit

[TokitoUI](https://github.com/TokitoAI/ui) (`tokito_ui = "=1.0.0"`, MIT
license) is Rust UI code for `egui` 0.38, not a React or HTML component
package. This workspace compares the two viable paths:

| Path | Reuse of `tokito_ui` | Strengths | Limits |
| --- | --- | --- | --- |
| **Hybrid static HTML + `eframe` WASM island** (this prototype) | Direct reuse inside the canvas walkthrough | Fast first paint, SEO/semantic HTML, accessible numbered text steps even without WASM | `eframe` 0.38 does not yet expose the canvas accessibility tree to the DOM; adds ~1.35 MB gzip for the WASM bundle |
| **Conventional static web stack (e.g., Astro, matching `tokito.dev`)** | Reuses approved visual tokens and interaction patterns only | Native DOM accessibility, tiny bundle, straightforward OAuth/upload/form UX | Cannot import `tokito_ui` Rust widgets directly |

**Current recommendation for #159/#188:**

- Keep **public landing/docs** as semantic HTML (or static Astro following
  `tokito.dev`'s strict CSP and Playwright/axe audit conventions) so text,
  navigation, SEO, and screen-reader support never depend on WebAssembly.
- Reuse **TokitoUI WebAssembly** only for isolated interactive previews/demos
  (like this walkthrough) or evaluate it deliberately for canvas-heavy region
  review in `/app/*` once keyboard, screen-reader, touch, file-upload, and
  high-DPI behavior are proven on physical devices.
- Retain the MIT license notice for `tokito_ui` (and any bundled font/icon
  notices) whenever distributing compiled WebAssembly bundles.

## Build locally

Requires Rust `1.95.0` with the `wasm32-unknown-unknown` target and
[`wasm-bindgen-cli 0.2.130`](https://github.com/wasm-bindgen/wasm-bindgen/releases/tag/0.2.130)
matching `walkthrough/Cargo.toml`:

```sh
rustup toolchain install 1.95.0 --profile minimal --target wasm32-unknown-unknown
cargo +1.95.0 build \
  --manifest-path website/walkthrough/Cargo.toml \
  --locked \
  --target wasm32-unknown-unknown \
  --profile site
wasm-bindgen --target web --no-typescript \
  --out-dir website/walkthrough/pkg \
  target/wasm32-unknown-unknown/site/dsvire_website_walkthrough.wasm
```

*(If `CARGO_TARGET_DIR` is set in your environment, point `wasm-bindgen` at
`$CARGO_TARGET_DIR/wasm32-unknown-unknown/site/dsvire_website_walkthrough.wasm`.)*

Serve `website/` over HTTP from any static server to test locally:

```sh
python3 -m http.server --directory website 4173
```

## Verification summary

- **Optimized bundle size (`[profile.site]`):** `dsvire_website_walkthrough_bg.wasm`
  is **3.46 MB raw / 1.35 MB gzip** (down from ~35.2 MB unoptimized debug),
  with `dsvire_website_walkthrough.js` at ~73 KB.
- **Browser checks (headless Chromium):**
  - Viewports tested: `1280×800`, `390×844`, and `320×568` CSS pixels.
  - Horizontal overflow: none at any tested width.
  - Console errors / failed network requests: `0` / `0`.
  - Interactivity: clicking **Retrieve** inside the `tokito_ui` canvas at
    `390×844` transitions the panel from **Step 1 of 3** to **Step 2 of 3**
    ("Find the matching regions").
- **Known limits to test before production:**
  - High-DPI (`devicePixelRatio >= 2`) canvas backing-store scaling in
    headless/SwiftShader should be re-verified on physical phones and tablets.
  - Physical touch gestures, full keyboard focus traversal, and screen-reader
    testing remain open.
  - Because `eframe` 0.38 does not yet pass the canvas accessibility tree to
    the browser DOM, the semantic HTML steps above remain the primary
    accessible representation.

## CI and deployment constraints

- **No GitHub Actions added:** follows the active Buildkite migration in
  [PR #184](https://github.com/TokitoAI/tokito-dsvire/pull/184).
- **Deployment ownership:** this PR does not provision hosting or deploy to
  `dsvire.tokito.dev`. Frontend stack finalization, auth handoff, CSP headers,
  and Buildkite audit wiring for `website/` remain tracked with
  [issue #188](https://github.com/TokitoAI/tokito-dsvire/issues/188) and
  [issue #159](https://github.com/TokitoAI/tokito-dsvire/issues/159).
