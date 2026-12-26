# Usage

This guide covers local extraction, the private HTTP service, optional visual
models, and the repository verification workflow.

## Local setup

Install Python 3.11+ and uv 0.12.3, then resolve the committed lock without
updating it:

```bash
uv sync --locked --extra test
uv run --frozen --no-sync pytest
```

`uv.lock` is the universal development graph. `requirements/runtime.lock` is
the hash-pinned container export. CI rejects drift between them.

When intentionally changing dependencies:

```bash
uv lock --upgrade-package <package>
uv export --locked --format requirements.txt --no-dev \
  --no-emit-project --no-header --output-file requirements/runtime.lock
uv run --frozen --no-sync python scripts/check_dependency_lock.py
```

Review the dependency, license, vulnerability, model, and container impact in
the same pull request. Never hand-edit either lock.

## Extract evidence

```bash
uv run --frozen --no-sync dsvire extract-evidence datasheet.pdf \
  --manufacturer "Texas Instruments" \
  --mpn TPS5430DDAR \
  --package SO-PowerPAD-8 \
  --out ./artifacts
```

The output is a versioned evidence pack. Each accepted region includes its page,
normalized bounding box, type, crop URI/hash, verification policy, and score
semantics. The extractor fails if the exact document identity cannot be
grounded.

## Check pin consistency

```bash
dsvire check-pins datasheet.pdf --manufacturer "Acme" --mpn AX104 \
  --package SOIC-4 --out ./artifacts/pins
```

Open `report.html` offline or read `report.json`. The command checks the
manufacturer and exact part/package association first. A successful run exits
with 0 for all three verdicts. A contradiction includes both citations, even
when only the table and prose could be compared.

Each source is read without seeing the others' answers:

- **Pin table:** one name column and one number column, in either order. Shared
  numbers (`14, 15`), ranges, wrapped descriptions and `(continued)` pages work.
- **Pinout drawing:** a top view of a dual or quad package with an even lead count,
  under a pin configuration title. Labels may sit outside or inside the outline.
- **Prose:** explicit statements such as `Drive EN (pin 2).` or
  `REF and REF_RTN (pin 9 and pin 10 respectively)`.
- **Package caption:** an explicit line such as `Package drawing: SOIC-4 4 leads`.

Give `--package` with its lead count, for example `WQFN-20`. Without it, table
layouts and drawings cannot be checked for completeness and are not read.

The command does no OCR. Images of pinouts, ball grid arrays, SOT packages, tables
with one number column per package, and unlabelled sections in a multi-package
datasheet give `not_sure`, unless another conflict is visible. PDF text also loses
the bar drawn over an active-low name, so `RESET` against `RESET#` is `not_sure`.

`agree` means only that the readings are consistent. Check the original drawing
before using the pin assignments. Reports can contain PDF excerpts and crops.

## Compare two datasheet revisions

```bash
dsvire diff-pins old.pdf new.pdf --manufacturer "Acme" --mpn AX104 \
  --package SOIC-4 --out ./artifacts/pin-diff
```

The report lists every pin whose name changed, says where the old name went when
that is unambiguous, and shows a crop from both PDFs. Both PDFs must name the
exact part and package. The reading rules and limits are those of `check-pins`.

- `changed`: at least one pin clearly has another name, or was added or removed.
- `unchanged`: every source found was fully read in both revisions and matches.
- `not_sure`: a source was readable in one revision only, or a label changed in a
  way that may still mean the same signal, such as `EN` and `EN#`.

Only pin numbers and names are compared. `unchanged` says nothing about electrical
limits, timing or descriptions.

## Compare pins on two parts

```bash
dsvire check-replacement original.pdf candidate.pdf \
  --original-manufacturer Acme --original-mpn AX104 --original-package SOIC-4 \
  --candidate-manufacturer Bravo --candidate-mpn BX204 --candidate-package SOIC-4 \
  --out ./artifacts/replacement
```

Open `report.html` offline or read `report.json`. The command checks each PDF
against its own part details, then compares tables with tables and drawings
with drawings. All three verdicts exit with 0. Invalid inputs exit with 2.

- `pins_match` requires complete, consistent readings, matching names at every
  pin number and identical package names.
- `pins_differ` means a complete comparison found a different name or a
  non-thermal pin on only one part.
- `not_sure` covers the remaining cases, including unreadable sources, unclear
  labels, a thermal pad on one side or different packages alone.

Check name differences such as VIN and VCC by hand. Voltage and current limits,
pin functions, footprint dimensions and behaviour were not compared.

## Run the service

Explicit loopback-only development mode:

```bash
DSVIRE_ENVIRONMENT=development DSVIRE_ALLOW_INSECURE_DEV=true \
  uv run uvicorn dsvire.api:app --host 127.0.0.1 --port 8081
```

Authenticated mode:

```bash
DSVIRE_ENVIRONMENT=production \
DSVIRE_SERVICE_TOKEN="replace-with-at-least-32-random-bytes" \
  uv run uvicorn dsvire.api:app --host 127.0.0.1 --port 8081
```

Example request:

```bash
curl --fail-with-body \
  -H "Authorization: Bearer $DSVIRE_SERVICE_TOKEN" \
  -H "Content-Type: application/pdf" \
  --data-binary @datasheet.pdf \
  "http://127.0.0.1:8081/v1/evidence/symbol?manufacturer=Texas%20Instruments&mpn=TPS5430DDAR&package=SO-PowerPAD-8"
```

The private endpoint is intended for Tokito Cloud or another trusted service,
not direct desktop/browser exposure. Request size, page count, concurrency,
admission wait, wall time, CPU, memory, output, and scratch space are bounded.

## Compile a standalone symbol

Open the local studio page at `http://127.0.0.1:8081/` while the service is
running. Upload a datasheet PDF (manufacturer, MPN, and package are optional
when the document names exactly one part). The response is a schematic SVG plus
`dsvire.symbol-result.v1` JSON. Crops remain citations. `.tokito_sym` compilation
is unchanged and still a later Tokito plug-in.

```bash
uv run --frozen --no-sync dsvire compile-symbol datasheet.pdf --out ./artifacts
```

## Query an immutable retrieval pack

The online cascade reads only content-addressed packs stored at
`$DSVIRE_DATA_DIR/retrieval-packs/<payload_sha256>.json`. The request repeats
the exact dense and multi-vector model identities; any missing, tampered,
symlinked, or model-incompatible pack fails closed. Query vectors must come
from those same pinned encoders—the service never substitutes a generic or
global-vector fallback.

```bash
curl --fail-with-body \
  -H "Authorization: Bearer $DSVIRE_SERVICE_TOKEN" \
  -H "Content-Type: application/json" \
  --data-binary @query.json \
  http://127.0.0.1:8081/v1/query
```

`query.json` contains `pack_sha256`, `models.dense`, `models.multi`, the
natural-language `query`, `dense_vector`, and token-level `multi_vectors`.
Optional `top_n`, `maxsim_k`, and `limit` values are bounded by the core. The
response binds every hit to pack/source/model/content hashes, page, normalized
box, region type, and the component scores. Query execution has separate
admission and timeout controls (`DSVIRE_MAX_CONCURRENT_QUERIES`,
`DSVIRE_QUERY_TIMEOUT_SECONDS`, and `DSVIRE_MAX_QUERY_BYTES`) and runs in a
killable resource-limited subprocess.

This endpoint exposes the implemented deterministic cascade. It does not make
the encoder calibrated, pass retrieval cycle v4, or authorize generated-symbol
publication.

## Cycle v5, corpus, and training-ready commands

These commands prepare production training and the live visual gate. They do not
train weights, author queries, or enable publication. Cycle v4 is retired.

```bash
uv run --frozen --no-sync dsvire cycle-v5-status
uv run --frozen --no-sync dsvire corpus-audit datasets/corpus-v1/corpus.jsonl
uv run --frozen --no-sync dsvire training-bind \
  --run-id smoke-1 --scale smoke \
  --corpus-sha256 <64 hex> --model-sha256 <64 hex> --runtime-sha256 <64 hex> \
  --vram-mb 4096 --max-steps 1
uv run --frozen --no-sync dsvire ablation-gates evaluation/results/ablation.json
```

`training-bind --scale production` requires the Technical Bible
`index.gpu.standard` profile (>=20 GB). A 4 GB GPU is smoke-only. Cycle v5 is
the live visual-gate plan. Score access stays closed until Human A authors
queries and Human B seals them.
Vendor PDFs stay in a private content-addressed cache; Git holds manifests.

## Live ColQwen2 profile

The live late-interaction encoder is hash-pinned ColQwen2-2B
(`vidore/colqwen2-v1.0-hf`). Frozen cycle v5 still names ColSmol; do not rewrite
those packet hashes. ColSmol remains an edge/historical extra.

Vendor PDFs and model weights are download-only. They are not in Git. `.cache/`
is gitignored.

### GPU VPS clone (cycle v5 ColQwen comparator)

Needs ~8–12 GB VRAM (or `device_map=auto` with CPU RAM spill). Official PDFs
and the 2B checkpoint are fetched by hash at runtime.

```bash
git clone https://github.com/TokitoAI/tokito-dsvire.git
cd tokito-dsvire
uv sync --locked --extra colqwen --extra visual
python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'cpu')"
```

If CUDA is false, install a CUDA wheel for the pinned Torch version without
editing `uv.lock`, then:

```bash
python scripts/run_cycle_v5_eval.py --colqwen-device auto
```

That command:

1. downloads the 12 sealed official PDFs into `.cache/cycle-v5-work/sources/`
2. exports score registries into `.cache/cycle-v5-work/eval/`
3. acquires `vidore/colqwen2-v1.0-hf` into `.cache/colqwen2-offline/` if missing
4. calibrates, then evaluates once

Results land in `.cache/cycle-v5-work/eval/cycle-v5-colqwen-{calibration,evaluation}.json`.
Copy those files off the VPS. Scores are never invented on download or OOM
failure. A 4 GB card is the wrong host.

```bash
uv sync --locked --extra colqwen
python scripts/acquire_model.py \
  --manifest evaluation/models/colqwen2-v1.0-hf.json \
  --destination .cache/colqwen2-offline
python scripts/evaluate_full_corpus_colqwen.py \
  --device auto \
  --model-root .cache/colqwen2-offline \
  --cache-root .cache/dsvire-eval \
  --offline \
  --json-out colqwen-development.json
```

The ColQwen/ColSmol extras and the OpenCLIP extra are mutually exclusive
because their verified Torch stacks differ.

```bash
uv sync --locked --extra colsmol
python scripts/acquire_model.py \
  --manifest evaluation/models/colsmol-256m.v1.json \
  --destination .cache/colsmol-offline
```

## Real-PDF regression gate

Official PDFs remain local and are verified against the registry hashes:

```bash
python scripts/evaluate_identity.py \
  --cache-dir .cache/dsvire-eval \
  --json-out identity-eval.json
```

Use `--offline` once the exact sources are present. Hash, identity, package, or
expected-negative drift fails closed.

## Documentation and release verification

```bash
python scripts/generate_docs_assets.py
git diff --exit-code -- examples docs/assets
python scripts/verify_release.py --json-out release-verification.json
```

The benchmark graphic is generated from committed result JSON. The workflow
raster is a reviewed composition of the actual TPS5430 page-3 regions and the
renderer output from the compiled Tokito symbol; it must not be replaced by a
synthetic datasheet drawing.
