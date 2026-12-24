# DS-ViRe website workspace

This folder contains the public DS-ViRe landing page and a small TokitoUI
WebAssembly walkthrough. It is the web workspace planned in
[issue #188](https://github.com/TokitoAI/tokito-dsvire/issues/188); it does not
implement the authenticated review application tracked by
[issue #159](https://github.com/TokitoAI/tokito-dsvire/issues/159).

The evidence bench is a local UI sample. It loads no datasheet PDFs, makes no
retrieval request, and does not validate or publish evidence. Its page boxes
are illustrative. The measured results farther down the page come from the
committed evaluation files and are separate from the sample.

## Public and private surfaces

- `/` and future `/docs/*` pages contain public product documentation,
  versioned contracts, evaluation metadata, license notices, and project
  status. Do not put uploaded PDFs, tenant crops, review artifacts, or
  credentials here.
- `/app/*` is a planned authenticated review workspace. It is not implemented
  in this folder. Upload, review, retention, and contribution behavior must
  follow the service boundary in
  [`docs/SERVICE_ARCHITECTURE.md`](../docs/SERVICE_ARCHITECTURE.md).

This folder contains no API integration, authentication flow, or deployment
configuration.

## Frontend and TokitoUI

The landing page uses semantic HTML, CSS, and small browser modules. The
numbered workflow steps remain ordinary HTML. A Rust/`eframe` WebAssembly
island provides the optional interactive walkthrough through the MIT-licensed
`tokito_ui` crate. TokitoUI is not a DOM component library, so it is not used
for navigation, forms, or the evidence sample. The page continues to work
when the WASM module is unavailable.

Keep these behaviors in the HTML and browser modules:

- responsive mobile navigation with a working keyboard path;
- dark and light themes, persisted only in local browser storage;
- reduced-motion support;
- loading skeletons for the local sample and optional WASM island;
- explicit labeling of sample data, measured results, and unavailable
  product flows.

## Files

```text
website/
├── index.html
├── styles/site.css
├── js/app.js
├── js/bench-data.js
├── js/load-walkthrough.js
├── walkthrough/                 Rust / eframe WASM source and lockfile
└── assets/
    ├── tokito-mark.svg
    └── screenshots/             Current browser captures
```

Generated WASM files and build output are ignored; build them from the locked
crate sources.

## Build the optional walkthrough

The crate pins Rust `1.95.0`, `wasm32-unknown-unknown`, and
`wasm-bindgen-cli 0.2.130` in `walkthrough/Cargo.toml`.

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

Serve the website over HTTP while reviewing it:

```sh
python3 -m http.server --directory website 4173
```

## CI and deployment

Do not add a competing GitHub Actions workflow while the repository's Buildkite
migration in [PR #184](https://github.com/TokitoAI/tokito-dsvire/pull/184) is
open. The website has no deployment configuration. The repository and
organization owners still need to assign the hosting owner and configure its
deployment and Buildkite checks under issue #188.

## Screenshots

The PNGs in `assets/screenshots/` are browser captures of the current branch.
They cover the desktop landing view, mobile landing view, open mobile menu,
mobile evidence card, and a narrow 320 px viewport.

| File | View |
| --- | --- |
| `desktop-1280x800.png` | Desktop landing page |
| `mobile-390x844.png` | Mobile landing page |
| `mobile-390x844-menu.png` | Mobile navigation open |
| `mobile-390x844-evidence.png` | Evidence card on mobile |
| `mobile-320x568.png` | Narrow mobile landing page |
