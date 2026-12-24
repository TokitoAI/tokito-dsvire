# DSViRE VPS handoff

Use this checklist when the Linux VPS is available. The first job is to get
repeatable checks and collect evidence. The benchmark jobs, release checks, and
new research pilot each have different inputs. The website can wait.

## Before the VPS is ready

- [ ] **Project lead** Assign a VPS owner, a data owner, an electrical reviewer,
  and a retrieval owner. Record who can approve access to benchmark data and
  model files.
- [ ] **Data owner and electrical reviewer** Finish the two Arduino files'
  rights records and region labels. Record permission for viewing, rendering,
  indexing, annotation, VPS processing, and sharing separately. Freeze the
  pilot queries and labels before scoring. No new dataset is needed for this
  pilot. [Pilot plan](stm32h747-rights-cleared-pilot.md)
- [ ] **Data owner** Search authorized backups for the eight missing development
  PDFs. Verify each against its registered SHA-256. If recovery fails, register
  a separate benchmark cohort. The original 30-document run remains blocked.
  [Source recovery issue](https://github.com/TokitoAI/tokito-dsvire/issues/176)
- [ ] **Retrieval owner** Prepare the CPU text/layout run for the new two-document
  manifest. Define how each method receives the same candidate regions and
  where the run will record misses. Run on an approved local host once the data
  and labels are ready.

## Bring the VPS and Buildkite up

| Task | Owner | Evidence to save |
| --- | --- | --- |
| [ ] Start a test build on the Linux queue from a clean checkout. Confirm repository access, Bash, Python 3.12, uv 0.12.3, Docker for container checks, and access to the approved package index and advisory feed. | CI owner | Build URL, checked-out commit, OS and tool versions. |
| [ ] Verify the build can write to its scratch and artifact locations. Keep the shared source/model cache read-only for jobs. Restore only approved data and use checksums to verify restored files. | CI and data owners | Cache inventory, checksums, rights approval, and available disk/RAM. |
| [ ] Read the failed Buildkite build's own logs and check queue assignment and dispatcher inputs. Record the failing step when logs are available. | CI owner | First failing step and log link. [Build #4](https://buildkite.com/tokito/tokito-dsvire/builds/4) |
| [ ] Confirm which checks Buildkite will own and which will still run on GitHub. Keep the required GitHub check in place until its replacement runs the same gates, reports on the correct commit, and fails on an audit error. | Project and CI owners | Agreed check names, triggers, reviewer, and a passing/failing run pair. |

The committed [Buildkite bootstrap](../../.buildkite/upload.sh) expects either
`TASK=query-ranking` or `TASK=openclip-query`. Those jobs run the registered
development benchmarks. They audit their installed environments, while the
[GitHub release workflow](../../.github/workflows/ci.yml) also audits the
separate frozen ColSmol and hashed runtime profiles. Treat these as distinct
checks. A benchmark job can only count as complete if it produces its result
JSON and checksum.

- [ ] **CI and data owners** Verify the cache contains the full registered
  development set before dispatching either benchmark. The benchmark scripts
  can download missing sources into scratch. Confirm that any such fetches are
  permitted, or keep the jobs blocked until the verified cache is complete.
  `openclip-query` also needs its pinned OpenCLIP weights. These jobs do not
  evaluate the new Arduino pilot.
  [Text job](../../.buildkite/steps/query-ranking.sh) ·
  [OpenCLIP job](../../.buildkite/steps/openclip-query.sh)

## Run the release checks

- [ ] **CI owner** In a clean checkout, start with these commands. Record the
  commit, UTC timestamp, and exit code for each audit. A failing audit is
  actionable evidence. Capture it as a failed check and keep its follow-up open.

```bash
git rev-parse HEAD
uv --version
uv sync --locked --python 3.12 --extra test --extra visual
uv run --frozen --no-sync python --version
uv run --frozen --no-sync python scripts/check_dependency_lock.py
uv run --frozen --no-sync pip-audit \
  --requirement requirements/colsmol.lock \
  --no-deps --disable-pip --strict \
  --ignore-vuln PYSEC-2026-3804 \
  --ignore-vuln PYSEC-2026-3929
uv run --frozen --no-sync pip-audit \
  --requirement requirements/runtime.lock --strict --require-hashes
```

- [ ] **Dependency and retrieval owners** Follow up on three findings from
  the recorded audit. The pypdf update has been prototyped locally and needs
  Linux verification. The Transformers candidate needs compatible ColSmol and
  ColQwen manifests and a smoke test with the approved real weights. Recheck
  Pillow's published patch and audit status. Keep the existing strict checks.
  [Dependency findings and task list](https://github.com/TokitoAI/tokito-dsvire/pull/191)
- [ ] **CI owner** Run the rest of the pinned workflow. Save the model-boundary
  tests, release verification, hybrid query, PDF resource-limit and service-load
  results. Run the container rebuild, reproducibility, and health checks if
  evaluating full replacement of the required job. Record any skipped step and
  its reason before claiming equivalent coverage.
  [Full job and artifact definitions](../../.github/workflows/ci.yml)

## Run the DSViRE research when inputs are ready

| Task | Owner | Completion evidence |
| --- | --- | --- |
| [ ] Verify access to the pinned ColQwen2 snapshot, available CPU/RAM or GPU/VRAM, and permission to process the pilot data on this host. Use AWS only if the VPS lacks the needed capacity and credit eligibility, quotas, region, and stop controls are confirmed. | Data and retrieval owners | Approved asset list, model digest, hardware, and runtime versions. |
| [ ] Compare text/layout and pinned ColQwen2 on the same reviewed Arduino queries and candidate regions. Add page versus crop retrieval or a hybrid comparison only to answer a specific question from the baseline. | Retrieval owner | Run ID and pilot manifest, exact match and wrong-part results, ranking metrics, time, memory, and index size. |
| [ ] Run a separate PDF-to-evidence check. Count missing region proposals as misses. Ask for review when the part or view is ambiguous, or the matching table is missing. | Retrieval and electrical reviewers | Reviewed error examples and counts by stage. |
| [ ] Use those errors to choose the next change. Keep the held-out results and automatic publication gate separate. | Project and retrieval owners | Decision to keep the baseline, fix a pipeline stage, or plan a larger reviewed experiment. |

Store reproducible run settings, allowed summaries and checksums with the build.
Keep source PDFs, crops, restricted query text, and credentials in approved
storage. A two-document pilot checks whether the pipeline works and helps
identify how it fails. A broader accuracy or training claim needs a larger,
independently reviewed and rights-approved dataset.
