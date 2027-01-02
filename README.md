# DS-ViRe

**Find the pinout, pin table and package for an exact orderable part in a semiconductor datasheet.**
DS-ViRe returns cropped figures with page numbers, coordinates and SHA-256
hashes. You can trace a pin assignment back to the document and inspect the
evidence before you use it in a schematic.

[Evidence explorer](https://tokito.dev/dsvire/) · [Quick start](#quick-start) · [Extract evidence](#extract-evidence-from-a-pdf) · [Results](#measured-baseline) · [Contributing](CONTRIBUTING.md) · [Apache 2.0](LICENSE)

![TPS5430 pinout and pin table alongside the compiled schematic symbol](docs/assets/product-workflow.png)

The crops on the left come from page 3 of the Texas Instruments TPS5430
datasheet. The right side shows the rendered `symbol.tokito_sym` file.
In this [Tokito workflow](docs/TOKITO_SYMBOL_PIPELINE.md), DS-ViRe locates
the evidence, Tokito's extractor reads approved crops and a Rust compiler
generates the symbol geometry.

The [website](website/README.md) includes three interactive examples and a package mismatch. They run locally in your browser with illustrative data. No PDF or API key is required.

## Quick start

Use Python 3.11+ and [uv](https://docs.astral.sh/uv/). From a source
checkout, install the locked dependencies once. This step may need network
access.

```bash
git clone https://github.com/TokitoAI/tokito-dsvire.git
cd tokito-dsvire
uv sync --locked
```

### Score a sample ranking offline

Run these commands from the repository root. They use the checked-in
rankings and relevance judgments. No PDF, model download, GPU or account
is needed.

```bash
uv run --offline --frozen --no-sync python scripts/evaluate_query_rankings.py \
  evaluation/results/query-ranking-canary.v1.json --json-out artifacts/scores.json
uv run --offline --frozen --no-sync python -c "import json; print(json.load(open('artifacts/scores.json'))['metrics'])"
```

Expect `queries` to be **90** and both `ndcg_at_5` and `recall_at_5` to
be **1.0**. Compare [the reference report](examples/query-ranking-canary.json)
with `artifacts/scores.json` to inspect individual query results. The sample
puts known relevant regions first by construction. It checks the evaluator.
For measured model performance, see [the benchmark](#measured-baseline).

### Extract evidence from a PDF

The installed `tokito-dsvire` package includes the `dsvire` CLI. The scoring
scripts, registries and example reports above are only in the source tree.
If you already installed the package in an active Python environment, run
`dsvire` directly in place of `uv run --frozen --no-sync dsvire`.

Supply your own local PDF. This example expects a TPS5430 datasheet saved
as `datasheet.pdf`. For another part, change all three identity fields.

```bash
uv run --frozen --no-sync dsvire extract-evidence datasheet.pdf \
  --manufacturer "Texas Instruments" \
  --mpn TPS5430DDAR \
  --package SO-PowerPAD-8 \
  --out ./artifacts
```

On success, the CLI prints JSON and writes a pack under `artifacts/` with
`evidence.json` and three WebP crops. Each entry in `regions` records a
one-based page, normalized bounding box, crop hash and verification method.

The extractor checks the manufacturer, exact part number and associated
package against text in the PDF. It can reject scans without readable text,
ambiguous package options or an unsupported layout. The filename supplies
no evidence. Region scores are heuristic and cannot tell you how likely it is
that a pin assignment is correct. Review the crops before using them.

## Use as a private service

```bash
export DSVIRE_ENVIRONMENT=production
export DSVIRE_SERVICE_TOKEN="$(uv run --frozen --no-sync python -c 'import secrets; print(secrets.token_hex(32))')"
uv run --frozen --no-sync uvicorn dsvire.api:app --host 127.0.0.1 --port 8081
```

Open [Symbol Studio](http://127.0.0.1:8081/) on this local service to work with your own document. Keep the token private.

Send raw `application/pdf` bytes to `POST /v1/evidence/symbol` with exact
`manufacturer`, `mpn`, and `package` query parameters and a bearer token.
Production refuses to start without authentication. PDF work runs in disposable
subprocesses with bounded admission, time, memory, output, and file size.

See [Usage](docs/USAGE.md) for the complete CLI, service, model, and dependency
workflow.

## Architecture

```text
PDF + exact part hypothesis
        │
        ▼
strict PDF boundary ── identity and package grounding
        │
        ▼
page render ── region proposals ── hybrid retrieval ── verification
        │
        ▼
typed evidence pack: page + bbox + crop hash + provenance
        │
        ├── retrieval API / benchmark consumers
        └── Tokito extraction → validated SymbolSpec → deterministic compiler
```

Heavy parsing and indexing stay off the interactive query path. Packs are
content- and model-versioned; late-interaction MaxSim is bounded to a small
candidate set. The complete design and SLO rationale are in the
[Technical Architecture](docs/TECHNICAL_BIBLE.md).

The standalone service supports tenant-scoped PDF jobs, cancellation,
replayable progress events and integrity-checked bundle downloads. See
[Standalone service architecture](docs/SERVICE_ARCHITECTURE.md) for storage,
indexing and deployment details.

## Measured baseline

![Development retrieval benchmark](docs/assets/benchmark-overview.svg)

The held-out run accepted no wrong figures or identities, but covered only
46.7% of positives. That fell short of the 50% publication threshold.
The development scores below measure ranking on a separate candidate set.

| Measurement | Result | Scope |
|---|---:|---|
| Corpus | 40 families, 279 regions | Source-free registry; 30 development, 5 calibration, 5 evaluation |
| ColSmol development nDCG@5 | 0.417 | 90 template development queries over 209 candidates |
| ColSmol development R@5 | 0.544 | Same closed development universe |
| Target GPU MaxSim p95 | 254 ms | GTX 1650, top-32 candidate cap |
| Held-out safety | 0 wrong figures / identities accepted | Previous frozen cycle |
| Held-out positive coverage | 46.7% | Missed the frozen 50% floor; publication stayed disabled |

The benchmark graphic and numbers are generated from committed JSON evidence.
See [Evaluation](evaluation/README.md) for data provenance, split isolation,
leakage controls, and exact reproduction commands.

The separate training-corpus registry now contains 635 verified manufacturer
datasheets (25,324 pages) plus 2,393 licensed DocLayNet auxiliary pages. Its
public metadata, hashes, weak-label tiers, source review, and contribution
workflow live under [`datasets/corpus-v1`](datasets/corpus-v1/). These training
candidates are not mixed into the frozen benchmark splits.

## Project status

The deterministic baseline, authenticated service boundary, retrieval packs,
hybrid query core, ColSmol adapter, reproducible builds, and Tokito integration
contracts are implemented. Automated catalog publication remains disabled
until cycle v5 receives genuine independent human review and passes its frozen
held-out quality gates. Cycle v4 stays frozen; do not substitute a mirror for
MMA8451Q.

See [Project status](docs/STATUS.md) for supported capabilities and remaining
gates. Follow [open issues](https://github.com/TokitoAI/tokito-dsvire/issues) for current work.

## Documentation

- [Board scan symbol drafts](docs/BOARD_SYMBOLS.md) — dataset audit, reviewed tenant bindings, and optional Tokito app generation

- [Usage](docs/USAGE.md) — CLI, service deployment, models, and verification
- [Technical architecture](docs/TECHNICAL_BIBLE.md) — system design, retrieval cascade, packs, and SLOs
- [Standalone service architecture](docs/SERVICE_ARCHITECTURE.md) — product surfaces, store ownership, publication, caching, tenancy, and deployment
- [Tokito integration](docs/TOKITO_SYMBOL_PIPELINE.md) — evidence-to-symbol responsibility boundaries
- [Contracts](docs/CONTRACTS.md) — versioned machine-facing schemas
- [Evaluation](evaluation/README.md) — corpus, benchmark, and leakage policy
- [Training datasets](datasets/README.md) — provenance manifests, data card, and contribution workflow
- [Project status](docs/STATUS.md) — implemented surface and honest remaining gates
- [Contributing](CONTRIBUTING.md) and [security policy](SECURITY.md)

## Reproduce the release gate

From the source checkout, install the test tools before running the verifier.

```bash
uv sync --locked --extra test
uv run --frozen --no-sync python scripts/generate_docs_assets.py
uv run --frozen --no-sync python scripts/verify_release.py \
  --json-out release-verification.json
```

The release verifier checks dependency locks, strict typing, lint and format,
tests, generated documentation assets, hostile-PDF/resource behavior, runtime
licenses, package construction, and known vulnerabilities.

## License

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE). See also [third-party notices](THIRD_PARTY_NOTICES.md).

Manufacturer PDFs and model weights are download-only and are never
redistributed by this repository. The workflow image includes only the two
small factual regions needed to demonstrate grounded retrieval; evaluation
fixtures otherwise use source-free hashes, geometry, annotations, and results.

If you use DS-ViRe in research, see [CITATION.cff](CITATION.cff).
