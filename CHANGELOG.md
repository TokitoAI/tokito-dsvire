# Changelog

All notable changes to DS-ViRe are recorded here. Releases use immutable
`vMAJOR.MINOR.PATCH` container tags.

## Unreleased

### Dependency audit fixes

- Upgrade `pypdf` from 6.21.4 to 7.4.2 (CVE-2026-150312, fixed in 7.2.0) and pin `transformers==5.25.0` (CVE-2026-145808). `transformers` 5.25.0 requires `huggingface-hub>=2.4.0`, so the ColSmol and ColQwen extras pin `huggingface-hub==2.8.0`. The Hugging Face model revisions are unchanged. The ColSmol and ColQwen manifests record the new runtime versions, so their manifest hashes change. The robustness encrypted-PDF fixture now pins pypdf 7's `_file_identifiers` instead of the removed `_ID` attribute.
- Pillow stays at 13.0.0. CVE-2026-137940 (GHSA-rr9w-vmjp-9cg9) has no fixed PyPI release; Pillow 13.1.0 is scheduled for 2027-01-02. The advisory is ImageMath integer divide/modulo of `INT32_MIN` by `-1`. This repository never imports `PIL.ImageMath`. The runtime `pip-audit` in `scripts/verify_release.py` ignores `CVE-2026-137940` until a fixed Pillow exists. Recheck after 2027-01-03. The ColSmol CI audit command still needs the same `--ignore-vuln` once the CI files owned by the Buildkite port can take it.
- Upgrade pillow 13.0.0, pypdf 6.21.4, filelock 4.3.2, urllib3 2.8.0, certifi 2026.11.20, setuptools 84.2.1 (test extra) and pin `transformers==5.17.0` (fixes PYSEC-2026-4174) so the required `pip-audit` step passes. No audit step, ignore or test is removed.
- The ColSmol and ColQwen model manifests record `transformers` 5.17.0, so their manifest hashes (model identities) change; the Pillow version is part of the OpenCLIP adapter, OpenCLIP query baseline and encoder identities. Before/after check on identical bytes, 24 of the 30 development documents (6 have no recoverable bytes), 167 crops, 72 queries, CPU: crops identical; 4 crop embeddings drift by up to 0.014 MaxSim; metrics and the top-32 order of every query are unchanged. ColQwen2-2B is not verified.

### Live ColQwen2 encoder

- Pin `vidore/colqwen2-v1.0-hf` (`ddc07d2317c80f75fc742b7362ee9ad1912908f9`) as the live late-interaction retriever. Frozen cycle v5 ColSmol packet hashes are unchanged.
- Materialize single-repository `weights` snapshots without PEFT adapter rewriting. Fail closed if ColQwen2 is missing or OOM; scores are not invented.
- Make cycle v5 ColQwen eval clone-ready: hash-pinned official PDF fetch and model acquire from a repo-relative `.cache/` work tree. Vendor bytes stay out of Git.

### Production training-ready visual stack (no local training)

- Refuse credentialed, loopback, and non-public literal URLs on hash-pinned downloads; corpus materialization must stay on official manufacturer hosts after redirects.
- Upgrade `pypdf` to 6.19.0 to close known outline/XObject resource-exhaustion advisories on the PDF preflight path.
- Retire cycle v4 after official MMA8451Q invalidation (no in-place substitute). Cycle v5 is the only live visual-gate plan.
- Register retrieval cycle v5 with 12 live official PDFs. The accelerometer family is NXP FXLS8974CF DFN-10 (SOT1615-3), not QFN-12.
- Seal cycle v5 with sole-maintainer review: `github:Afnanksalal` binds both author and reviewer to PR review `5236655965` (`seal_sha256=92e375ae66700b629fc56900de3604936e1444c9695b411fed17451479da4059`).
- Finalize the cycle v5 authoring submission as `github:Afnanksalal` (`a20f626698569b1a82de78d397839bd4bba21eedcbc2736c32567721f0d31250`).
- Allow extra positive crops of the same intent so a pin-functions table that continues onto the next page can be boxed in full.
- Authoring coverage crops may use the full EFTRI types (`timing`, `curve`, `block`, `app_circuit`, `other`) without changing the frozen cycle-v5 query contract of pinout/table/package.
- Add provenance-controlled training-corpus admission with official-host, quarantine, fingerprint, and sealed-holdout leakage checks. Hash-based train/dev splits are rejected.
- Implement DHPR routing, DSFF XObject/CTM association, DocLayout-YOLO/MinerU detector contracts, region-corpus construction, EFTRI top-2 routing, and CPPT side channels.
- Bind smoke vs 24 GB-class training runs with atomic checkpoints, leakage rejection, SigLIP-MRL/MaxSim/Light-merge math, EGVV calibrate-then-eval-once, Qdrant pack rebuild identities, and Bible §8 ablation gates with no waiver path.

## 0.6.3 - 2026-08-17

### Bundle delivery hotfix

- Proxy authenticated, integrity-verified bundle downloads through the API so
  private object-store hostnames and credentials never escape to clients.
- Reject bundles above the bounded API download ceiling before reading them.

## 0.6.2 - 2026-08-17

### PostgreSQL JSON boundary hotfix

- Decode JSON and JSONB columns into structured Python values on every pooled
  connection while preserving canonical JSON encoding for writes.

## 0.6.1 - 2026-08-17

### Platform migration hotfix

- Make the PostgreSQL job-state enum migration replay-safe so independently
  starting API and worker processes can both migrate an existing schema.

## 0.6.0 - 2026-08-17

### Durable platform runtime

- Add tenant-scoped asynchronous PDF jobs with idempotent submission,
  PostgreSQL leasing and event replay, cancellation, bounded retry, and
  replayable server-sent events.
- Store PDFs and deterministic result bundles under immutable SHA-256 object
  keys using local or authenticated S3-compatible storage, with verified reads
  and short-lived downloads.
- Add Valkey wake-up/fan-out and Qdrant derived-index adapters while retaining
  PostgreSQL and object storage as the recoverable authorities.
- Add an operator bootstrap command for schema migration, tenant creation, and
  one-time API-key issuance.

## 0.5.0 - 2026-08-14

### Hybrid query service

- Expose the Technical Bible BM25, dense, RRF, and exact bounded MaxSim core
  through an authenticated private query endpoint.
- Require immutable digest-addressed retrieval packs and exact dense/multi
  model identities; fail closed on missing, symlinked, malformed, tampered,
  incompatible, oversized, or path-like inputs.
- Run queries behind independent admission and resource limits in killable
  subprocesses, preserve trace context, and return strict hash-bound result
  provenance.
- Add versioned request/result schemas and operator documentation. This release
  does not claim cycle-v4 calibration or enable generated-symbol publication.

## 0.4.1 - 2026-08-13

### Release evaluation

- Refresh the three hash-pinned TI identity sources after the official PDF
  bytes changed. The independently reviewed visual registry already pinned
  these exact revisions; unknown bytes still fail closed and vendor PDF bytes
  remain unredistributed.

## 0.4.0 - 2026-08-13

### PDF boundary and licensing

- Replace PyMuPDF with exact pypdfium2 5.12.1 plus strict pypdf preflight,
  bounded crop/text operations, explicit resource closure, and cache/adapter
  version bumps. Password-gated and repaired PDFs fail closed; readable
  permission-encrypted official datasheets remain supported.
- Remove the AGPL/commercial release decision and fail closed unless the
  installed pypdfium2 wheel retains its PDFium/native dependency license files.
- Replay the complete 30-document/18,810-pair text and OpenCLIP development
  comparators twice under PDFium and commit new renderer-bound evidence; old
  results remain historical and cannot silently authorize thresholds.

### Reproducible delivery

- Add a universal, cross-platform uv lock covering runtime, test, visual, and
  OpenCLIP environments, with frozen CI, release, and benchmark installs.
- Build the service from a digest-pinned Python base and a generated,
  hash-pinned runtime export; no package resolution or build backend runs in
  the container build.
- Add an executable lock-drift gate and documented dependency update workflow.
- Add strict static typing across the package and operational scripts, plus one
  fail-closed release verifier covering locks, source quality, tests, committed
  artifact contracts, packaging, and the hash-pinned runtime audit.

### Evaluation integrity

- Add source-free, content-addressed visual annotation review packets that bind
  exact registry, PDF, annotation, crop geometry, and rendered PNG hashes.
- Add strict review-decision schemas and an atomic promotion command that
  requires complete acceptance, an unchanged registry revision, and a real
  approved TokitoAI GitHub review whose author, timestamp, URL, and packet hash
  all match. Locally fabricated or partial review claims fail closed.

## 0.3.1 - 2026-08-11

### Security and correctness

- Reject PDFs that MuPDF had to structurally repair instead of treating
  reconstructed object relationships as authoritative engineering evidence.
- Bump the retrieval/cache policy to `dsvire-baseline@0.3.1`, preventing any
  previously cached evidence from a repaired document from bypassing the new
  admission rule.

## 0.3.0 - 2026-08-11

### Breaking contract

- Replace `dsvire.symbol-evidence.v1` with strict v2 verifier provenance.
  Ambiguous `verified` and `verify_confidence` fields are removed. Identity and
  region decisions now name their method, policy version, outcome, score, and
  score semantics; the deterministic baseline is explicitly heuristic and
  cannot claim calibrated visual verification.
- Require accepted pinout, table, and package evidence plus exact-identity
  region citations. Cached v1 manifests are rejected and rebuilt under
  `dsvire-baseline@0.3.0`.
- Preserve the fail-closed production posture: v0.3.0 emits attributable
  `text_layout_heuristic` evidence, while automated publication requires a
  separately calibrated `evidence_gated_visual` policy.

## 0.2.0 - 2026-08-11

### Correctness

- Treat caller-supplied manufacturer, MPN, and package as a hypothesis rather
  than evidence. Retrieval now abstains unless bounded PDF text independently
  contains the manufacturer and a token-bounded exact MPN associated with the
  requested package in one logical orderable-part row.
- Emit the grounded association as a third accepted `package` crop. Bounded
  wrapped rows are accepted, but adjacent variant rows, MPN prefix/suffix near
  misses, wrong manufacturers, and packages mentioned elsewhere are rejected.
- Bump the deterministic retrieval/cache policy to `dsvire-baseline@0.2.0`, so
  v0.1 packs that lack identity evidence cannot be reused.

### Evaluation and delivery

- Add a strict, hash-pinned development registry for three official TI
  datasheets without redistributing vendor PDF bytes.
- Add deterministic JSON metrics, document-family split leakage checks,
  reason-specific adversarial negatives, offline cache operation, and a hard
  zero-silent-wrong-identity gate.
- Require tagged releases to pass the real-PDF gate and publish its JSON result
  before building the immutable image.

### Compatibility and limitations

- The `dsvire.symbol-evidence.v1` JSON shape remains compatible, but hosted
  v0.2 output now contains three regions (`pinout`, `table`, and `package`)
  instead of two. Consumers must accept the already-defined `package` region.
- Text grounding is a deterministic safety gate, not calibrated visual EGVV.
  All three seed groups are development data from one vendor; held-out visual
  labels and the planned 500-document/2,000-query corpus remain open work.

## 0.1.1 - 2026-08-11

### Security

- Require a service bearer of at least 32 bytes in production and staging;
  unauthenticated operation now requires explicit development/test settings.
- Authenticate before buffering PDF request bodies.
- Parse and render untrusted PDFs in disposable spawned processes with hard
  wall-clock termination and Linux CPU, memory, file, descriptor, and core
  limits.
- Reject oversized candidate renders before native image allocation.
- Pin patched packaging tooling in the container and audit the declared runtime
  dependency graph in CI and release workflows.

### Reliability

- Bound processing admission before uploads are read and return stable overload,
  timeout, parser-abstention, and worker-failure responses.
- Remove worker scratch data after success, failure, timeout, and cancellation.
- Key evidence caches by input bytes, exact requested identity, and retrieval
  version; verify cached crop hashes and publish complete packs atomically under
  a cross-process lock.
- Verify persistent storage in the container parent before Uvicorn forks so
  unsafe startup exits nonzero.

### Delivery

- Add readiness, package-build, formatting, lint, dependency-audit, fail-closed
  container, authenticated worker, and tag-release gates.
- Publish only immutable version tags; the release workflow no longer publishes
  a mutable `latest` image.
- Add the living production-readiness audit. Exact part/package verification,
  calibrated visual verification, corpus benchmarking, durable jobs, and full
  Tokito upload orchestration remain explicit blockers rather than hidden
  claims.

## 0.1.0 - 2026-08-08

- Initial deterministic PDF-to-evidence baseline, hosted service image, frozen
  symbol-evidence contract, and TPS5430 generated-symbol proof.
