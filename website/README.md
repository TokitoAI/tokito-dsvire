# DS-ViRe website

Choose an orderable part and select a pin to see where it sits on the package.
Open **Source** to highlight a pinout, table or orderable row on a schematic
page. **JSON** shows the same normalized bounds in left, top, right, bottom
order. Try **Mismatch** to see why a package disagreement withholds the result.

The page uses illustrative data. It never opens a PDF, accepts a token, sends
an inference request or stores a session. For reproducible results with real
inputs, use the [CLI guide](../docs/USAGE.md) and [evaluation protocol](../evaluation/README.md).

## Preview and test

From the repository root, serve only the public directory.

```sh
python -m http.server 8080 --bind 127.0.0.1 --directory website/public
```

Open http://127.0.0.1:8080/. The static server only needs this directory.
The [private service](../README.md#use-as-a-private-service) is a separate
process on port 8081. Its root still opens Symbol Studio in this checkout.

Build the static archive and test its extracted contents with Playwright.
The test intercepts all page requests and reads the local files directly.
It covers narrow and wide layouts, both color schemes, keyboard interaction,
package mismatch, and network silence after load.

```sh
tools=$(mktemp -d)
bash website/tests/package.sh "$tools/site.tar.gz"
mkdir "$tools/site"
tar -xzf "$tools/site.tar.gz" -C "$tools/site"
npm install --prefix "$tools" --no-save playwright@1.63.0
"$tools/node_modules/.bin/playwright" install chromium
SITE_ROOT="$tools/site" NODE_PATH="$tools/node_modules" node website/tests/browser.cjs
```

## Routes and ownership

| Path | Responsibility |
| --- | --- |
| [Public explorer](https://tokito.dev/dsvire/) | Public examples, fonts, styles, scripts and license notices. |
| [Quick start](https://tokito.dev/dsvire/#start) | Local setup and links to the repository guides. |
| Private service root | Symbol Studio on the operator’s local service. Compiling a symbol requires a bearer token in production. |
| `/v1/*` | Existing [API contracts](../docs/CONTRACTS.md), independent of the example. |
| `/app/*` | Reserved for [tenant review](https://github.com/TokitoAI/tokito-dsvire/issues/159). No upload, login or handoff is implemented here. |

DS-ViRe maintainers own the sample data and the local example in
`website/public/`. The [Tokito product site](https://tokito.dev/oss/) hosts
the explorer under `/dsvire/`. It bundles a reviewed copy of the example.
When updating the examples here, sync the browser logic and sample data
with the product site and check the published page after its next release.
The Python wheel, private service and API routes remain independent.

## Design and attribution

HTML keeps navigation, setup and results readable without JavaScript. CSS
adapts to screen width and system color preferences. The interactive controls
use browser buttons with keyboard focus and pressed states. TokitoUI's egui
widgets need a WebAssembly runtime on the web. For this small example the
browser already supplies the controls, so no Rust or Node build is needed.

- Navaneeth V Vinod contributed the example data and Tokito mark in the
  [original prototype](https://github.com/TokitoAI/tokito-dsvire/pull/192).
- Typography and base styles follow [Tokito MCP](https://github.com/TokitoAI/tokito-mcp/tree/07a3035cd79e077ccceefdd16259f64536c20c69/crates/server/assets).
  The [MIT notice](public/assets/tokito-mcp-MIT.txt) ships with the site.
- IBM Plex Sans and Mono are served locally under the
  [SIL Open Font License](public/assets/ibm-plex-OFL.txt).
