# DSViRE project readiness

**Updated:** 2026-12-24

**Purpose:** one readable entry point for active issues, data rights, blockers,
and work that can start before the VPS or before spending AWS credits.

The GitHub issues linked here are the task records. A focused public Project is
tracked by [issue #189](https://github.com/TokitoAI/tokito-dsvire/issues/189).
The organization’s [Tokito — Roadmap & Work](https://github.com/orgs/TokitoAI/projects/1)
remains the broad roadmap. Until the DSViRE board is available, this page and
the linked issues are the public work index.

Start with the [VPS handoff checklist](research/dsvire-vps-handoff.md) for the
runner, CI, benchmark assets, and the first experiments.
See the [dataset, MCP, and API survey](research/dsvire-source-survey.md) for
reviewed candidates, lookup options, and integration limits.

## What the research found

- **Source quality is the first blocker.** The local December 24 intake check
  found 227 vendor PDFs matching their registered SHA-256 and 204 draft
  pinout or pin-table tasks across 128 documents. Those tasks are leads for
  human review. The intake had zero approved supervised training examples.
  A file hash verifies the revision. It does not grant permission to use it.
- **The original benchmark is incomplete.** Eight of the 30 development PDFs
  are missing. Six current downloads differed from the registered bytes and
  two sources denied access in the recovery check. Recover the exact files
  from approved backups, or register a separate cohort. Frozen evaluation
  stays separate. No new DSViRE baseline score has been produced.
- **Use the two Arduino PDFs for the next small pilot.** They exercise retrieval
  of a board pin diagram and the matching MCU pin-function table. Both have
  CC BY-SA 4.0 notices. Record per-file permission and have an electrical
  reviewer verify the actual regions, part numbers, and views before indexing.
  They cover board pinouts and cannot establish performance on physical
  package drawings or the wider semiconductor datasheet collection.
- **Keep publication gated.** Finding a similar-looking diagram does not verify
  the correct part. The existing held-out cycle fell below its predefined
  coverage requirement for automatic symbol publication. Continue to require
  verified evidence and review for downstream symbol generation.
  [Project status](STATUS.md) · [Symbol pipeline](TOKITO_SYMBOL_PIPELINE.md)

## How to improve retrieval

1. Start with the cheapest comparison. Run text/layout retrieval and pinned
   ColQwen2 on the same frozen questions and regions. Keep ColSmol on its
   separately registered path. Start with model weights as published.
2. Review where each miss starts. If the right crop is absent, improve region
   detection. If a sibling part, package or top/bottom view is accepted, fix
   identity checks. If the right crop is present but ranked low, test the
   ranking. If a correct result is rejected or a wrong one accepted, review
   the verifier. Include hard negatives and cases with no matching evidence
   when expanding the pilot.
3. Test the full path from PDF to evidence after comparing ranking on fixed
   regions. Record the source hash, revision, exact part, view, page and region
   for every accepted result. Measure ranking, wrong-part acceptance, indexing
   time, query latency, memory, and storage on the same candidate pool.
4. Expand to more rights-reviewed semiconductor families before drawing wider
   conclusions. Consider a small adapter only when a larger human-reviewed
   dataset and baseline errors show that ranking or model behavior is the
   specific bottleneck.

## Current product state

The repo reports DSViRE v0.6.3 with authenticated upload/job/SSE, evidence
bundles, a pinned ColQwen2-2B encoder, and source-free evaluation registries.
The hosted hostname has an API but not the browser review product. Automated
symbol publication remains disabled because the last held-out visual cycle
missed its preregistered positive-coverage floor. See [Project status](STATUS.md)
and [service architecture](SERVICE_ARCHITECTURE.md) for implementation detail.

## Active work and blockers

| Issue | Work | Current state | Next gate |
|---|---|---|---|
| [#187](https://github.com/TokitoAI/tokito-dsvire/issues/187) | N-01: rights-reviewed STM32H747 pinout pilot | Plan opened; both exact PDFs are already in local auxiliary intake. Their PDFs state CC BY-SA 4.0, while the local rights ledger still says per-file review and training remains disabled. | Complete rights ledger review, human regions and queries, and a new source-free manifest before scoring. |
| [#176](https://github.com/TokitoAI/tokito-dsvire/issues/176) | Recover exact-hash development datasheets | Blocked: 22/30 development documents match locally; 8 are missing. The affected sources cover 56 cases and 24 queries. | Recover exact bytes by registered hash or create a separate preregistered cohort. Never substitute current PDFs in the frozen split. |
| [#182](https://github.com/TokitoAI/tokito-dsvire/issues/182) | Calibrated visual verifier (EGVV) | Blocks generated-symbol publication. Existing production evidence is heuristic; the published status says the last held-out cycle missed its 50% coverage floor. | Complete the permitted cycle-v5 human review and produce calibrated evidence that clears the frozen gate. |
| [#183](https://github.com/TokitoAI/tokito-dsvire/issues/183) | MCP provenance compatibility | Open contract mismatch between DSViRE’s closed verifier schema and MCP’s public provenance shape. | Choose the authenticated full-record path or update the public-shape allowlist with the MCP owner. |
| [#186](https://github.com/TokitoAI/tokito-dsvire/issues/186) | Wave D packer fixture | Waiting on `tokito-mcp#160`; the acceptance fixture must become a Git repo and use the new packer flags. | Update the fixture after the MCP packer change merges. |
| [#158](https://github.com/TokitoAI/tokito-dsvire/issues/158) | Standalone CLI and MCP evidence workflows | Open product work. | Finish versioned upload, job, evidence, validation, and bundle workflows with shared contracts. |
| [#159](https://github.com/TokitoAI/tokito-dsvire/issues/159) | Hosted review and contribution application | Open product work; API/data plane exists, browser review does not. | Deliver tenant-scoped upload, review, correction, validation, and private-by-default contribution flow. |
| [#160](https://github.com/TokitoAI/tokito-dsvire/issues/160) | Supported self-hosted profile | Open product work. | Define and verify install, upgrade, backup, restore, retention, and safe cleanup. |
| [#188](https://github.com/TokitoAI/tokito-dsvire/issues/188) | Website workspace and TokitoUI integration | Plan opened. | Choose a browser stack and record how TokitoUI, authentication, routes, accessibility, and deployment fit. |
| [#189](https://github.com/TokitoAI/tokito-dsvire/issues/189) | Focused public DSViRE Project | Blocked by organization Project write permission in the current session. | An organization owner or project administrator creates the board or grants project-write access. |

PR [#184](https://github.com/TokitoAI/tokito-dsvire/pull/184) is the active
Buildkite migration context. New website work should follow the CI decision
there instead of adding a competing GitHub Actions workflow.

## Data register and allowed use

| Data | Present and documented | Planned use | Rights and boundary |
|---|---|---|---|
| `datasets/corpus-v1` | 635 registered documents / 25,324 registered pages. The local intake matched 227 exact PDFs / 4,190 registered pages. | Local research and reviewed annotation candidates only | Vendor bytes are not in Git. The data card says manufacturer terms still need review before commercial training or model publication. Catalog names are weak labels, not human ground truth. |
| DocLayNet v1.1 | One 2,393-page shard, all finance reports | Generic document-layout auxiliary work | CDLA-Permissive-1.0 with attribution. Not semiconductor evidence or a DSViRE benchmark. |
| Arduino auxiliary pinout intake | 67 board-pinout PDFs; 47 records have a CC BY-SA 4.0 license hint and 20 remain in manual review | The two STM32H747 sources in [the N-01 plan](research/stm32h747-rights-cleared-pilot.md) are proposed for evaluation after exact per-file review | Existing entries are `training_eligible=false`. The two pilot PDFs contain CC BY-SA 4.0 notices, but their rights-ledger entries still require a final recorded decision. |
| Frozen visual development split | 30 documents; 22 exact local sources present and 8 missing | Preserve as its own benchmark cohort | Do not replace a source, revise a hash, or silently score a reduced cohort. See #176. |
| Frozen calibration/evaluation and cycle v5 | Separate sealed identities and human review rules | Keep outside N-01 | Do not author queries, move identities between splits, or inspect held-out outcomes for this pilot. |
| OpenTitan Earl Grey docs | Apache-2.0 source docs with a block diagram and a separate pinout table | Not selected for N-01 | Useful rights-cleared documentation, but it lacks the physical package drawing needed for this pinout pilot. |
| KiCad libraries | CC BY-SA 4.0 plus a stated exception for generated electronic designs | Optional synthetic parser/retrieval fixtures | Not a datasheet set and not a replacement for semiconductor document evaluation. |
| ST STM32 open pin data | Structured package pin and alternate-function XML | Optional cross-check for the selected STM32 variants | Pin the release and verify the license and package mapping before use. It does not supply PDF crops or view labels. [Source](https://github.com/STMicroelectronics/STM32_open_pin_data) |
| Infineon datasheetindex benchmark | Public claim-verification examples and grading code | Optional reference for how to test evidence and no-answer cases | Verify source-document terms separately. It is not the STM32 pilot or a source of training labels. [Source](https://github.com/Infineon/datasheetindex/tree/main/benchmark) |
| ViDoRe industrial and generic layout/table sets | External document retrieval, layout, or table tasks | Defer until a baseline shows a specific retrieval or layout problem | Review document rights separately from labels. Generic document results cannot establish pin or package accuracy. [ViDoRe Industrial](https://huggingface.co/datasets/vidore/vidore_v3_industrial) |
| Research-only vendor archives and schematic or simulation sets | Candidates reviewed in the data survey | Keep out of the DSViRE pilot and training queue | Vendor rights and project provenance may differ per asset. Schematic examples and simulation outcomes serve separate Tokito tests. |

No new dataset download is planned. The two candidate Arduino files are
already present locally and pinned by exact hashes. This PR adds only public
plans, source references, and task metadata; it contains no PDFs, rendered
pages, crops, or credentials.

## Work that must finish before spending the AWS credits

1. Complete N-01’s per-file source-rights record, MPN/package checks, human
   labels, leakage checks, and new pilot manifest.
2. Keep #176’s frozen source identities intact. Recover exact hashes if
   authorized bytes exist; otherwise separate the new cohort.
3. Confirm the $5,000 credits cover the planned AWS GPU service and verify
   region, service quota, run-time limit, and automatic stop controls.
4. Prepare a text/layout baseline and a reproducible result schema for the
   pilot. Do not read or change sealed evaluation outcomes.
5. Keep website work in #188 for later. It is independent of the VPS and retrieval gates.

## Work after the credits and gates are confirmed

1. Run the pinned ColQwen2-2B retrieval baseline on the approved GPU against
   the frozen N-01 cohort.
2. Compare with the CPU text/layout baseline on the same candidate pool. Record
   retrieval accuracy, indexing time, query latency, peak memory, and index
   storage.
3. Spend on focused retrieval ablations only where the pilot shows a measurable
   problem. Stop if the two-document cohort cannot support the planned claim.
4. Consider LoRA or other training only after a larger, rights-approved,
   human-reviewed corpus exists and retrieval results show a specific gap.

The current product state does not justify using the first AWS run for
fine-tuning. Retrieval evaluation comes first.
