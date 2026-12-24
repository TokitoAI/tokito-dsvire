# STM32H747 pinout retrieval pilot

**Status:** Proposed evaluation-only pilot. The exact source documents and their
license notices are identified; the local per-file rights ledger and human
labels still need review before indexing or scoring.

**Tracking:** [N-01 issue #187](https://github.com/TokitoAI/tokito-dsvire/issues/187)

## Decision

Use the two existing Arduino pinout documents for the STM32H747 family as a
small pipeline pilot. They are already present in the local Arduino auxiliary
intake, so this plan does not require a new dataset download.

Both PDFs state the Creative Commons Attribution-ShareAlike 4.0 International
license. This is clear rights evidence for copying and adapting the documents
with attribution and share-alike terms. The local per-file ledger still records
`rights=review_per_file` and `training_eligible=false`; update that ledger after
a maintainer checks the exact source artifacts and records allowed uses. Keep
the pilot evaluation-only. Do not enable training from these documents or their
annotations in this workstream.

This pilot covers **board pinout and microcontroller pin-function retrieval**.
It does not contain a physical package drawing and is not an ST semiconductor
datasheet benchmark. Treat it as an ingestion and retrieval smoke pilot, not a
claim of broad vendor-datasheet accuracy.

## Exact source cohort

| Board document | Semiconductor identity | Package identity | Document identity | License evidence |
|---|---|---|---|---|
| Arduino Nicla Vision, ABX00051 | STM32H747AII6 | UFBGA 169, 7 × 7 mm, 0.5 mm pitch | Full Pinout, updated 2022-08-03; local SHA-256 `c9990c6022153559b26f360c83009b48381b767bbaed6f2e64fbab407eb164ed` | PDF pages state CC BY-SA 4.0 |
| Arduino GIGA R1 WiFi, ABX00063 | STM32H747XIH6 | TFBGA 240+25, 14 × 14 mm, 0.8 mm pitch | Full Pinout, updated 2023-02-21; local SHA-256 `8addb3c21912216de663da5ab2a4c0a4bf60e3aa0b8be587070d1316ebe2dc1d` | PDF pages state CC BY-SA 4.0 |

The local auxiliary intake pins both files to the Arduino documentation commit
[`dba041d3f8036873c6a01161e57fa585298e04bb`](https://github.com/arduino/docs-content/tree/dba041d3f8036873c6a01161e57fa585298e04bb):

- [Nicla Vision full pinout at the pinned source commit](https://github.com/arduino/docs-content/blob/dba041d3f8036873c6a01161e57fa585298e04bb/content/hardware/nicla/boards/nicla-vision/downloads/ABX00051-full-pinout.pdf)
- [GIGA R1 WiFi full pinout at the pinned source commit](https://github.com/arduino/docs-content/blob/dba041d3f8036873c6a01161e57fa585298e04bb/content/hardware/mega/boards/giga-r1-wifi/downloads/ABX00063-full-pinout.pdf)
- [Nicla Vision full pinout](https://content.arduino.cc/assets/ABX00051-full-pinout.pdf)
- [GIGA R1 WiFi full pinout](https://content.arduino.cc/assets/ABX00063-full-pinout.pdf)
- ST product identity: [STM32H747AII6](https://estore.st.com/en/stm32h747aii6-cpn.html) and [STM32H747XIH6](https://www.st.com/en/microcontrollers-microprocessors/stm32h747xi.html)
- [CC BY-SA 4.0 license text](https://creativecommons.org/licenses/by-sa/4.0/)

The exact PDF hashes above identify the locally inventoried files. If the
upstream bytes change, stop and register a separate source version. Do not
replace either file silently.

## Rights and storage rules

| Use | Pilot decision |
|---|---|
| Keep the exact source PDFs in the existing local intake | Allowed only with the source URL, exact hash, license notice, and attribution recorded in the rights ledger |
| Render and index for pilot evaluation | Proceed after per-file review is recorded; keep the document identity and license attached to every result |
| Share source-derived labels or crops | Keep crops out of Git. Any shared derivative must carry Arduino/document attribution and CC BY-SA 4.0 terms in a separate data artifact |
| Train or publish model weights | Out of scope; keep `training_eligible=false` until a separate maintainer decision addresses training and model-release terms |
| Commit PDF bytes, rendered pages, or crops to this repository | Do not commit them; repository contribution rules keep datasheet bytes out of Git |

Do not copy Arduino logos or other brand artwork into DSViRE’s website or
examples. The pilot needs only source identity, license, region labels, and
retrieval results.

## Annotation and retrieval protocol

1. Reconfirm each local PDF hash against the pinned source record. Record the
   source URL, final URL, exact board revision, document update date, exact
   MPN, package, and available views in the pilot manifest.
2. Have a human reviewer identify the board pinout region and the matching
   microcontroller pin-function table for each exact MPN. Record page and
   normalized bounding box only; keep rendered pixels outside Git.
3. Write a small score-free query set, balanced across the two exact MPNs and
   the intents `board_pinout`, `microcontroller_pin_functions`, and `view`.
   Freeze relevance judgments before running either retrieval system.
4. Include hard negatives for the sibling STM32H747 MPN/package, wrong top or
   bottom view, and a visually salient region with the wrong intent. Never
   label a board diagram as a physical package drawing.
5. Check both exact source URLs, hashes, and MPNs against all frozen calibration
   and evaluation registries. If a source overlaps a sealed family, stop and
   create a separately versioned cohort instead of editing a frozen cycle.
6. Freeze a new pilot manifest and run the same candidate universe through the
   current text/layout baseline and the pinned ColQwen2 hybrid retrieval path.
   Do not train an adapter for this pilot.

Report Recall@1 and Recall@5, MRR, nDCG@5, exact-MPN/package correctness,
wrong-identity acceptance, indexing time, query p50/p95 latency, peak memory,
and stored index size. Report cold and warm query latency separately if the
runtime supports both. With two source documents, results are pipeline evidence
only; they do not estimate performance on the wider semiconductor market.

## Work before AWS credits

- Complete the per-file rights and attribution record for both PDFs.
- Verify the exact MPN/package mapping using ST’s official product records.
- Have a human review the positive regions, query text, and hard negatives.
- Freeze the source-free manifest and check for sealed-family leakage.
- Run the CPU text/layout baseline if the above gates pass.
- Confirm the AWS credits cover the chosen GPU service and that quota,
  region, run-time cap, and stop controls are in place.
- Keep all vendor PDFs and crops out of the PR.

## Work after AWS credits are confirmed

1. Run the pinned ColQwen2 retrieval baseline once on an appropriately sized
   GPU; record the model revision and hardware in the result artifact.
2. Compare it with the text/layout baseline on the same frozen pilot and
   candidate pool. Measure retrieval quality, indexing cost, latency, memory,
   and storage.
3. Run only ablations tied to observed errors. Stop if the pilot is too small
   to support the proposed claim or the model does not improve the measured
   target.
4. Consider training only after an adequately sized, rights-approved,
   independently reviewed dataset exists and the frozen baseline shows a
   specific error that training could address.

The AWS-credit gate is for retrieval experiments first. Fine-tuning is a later
decision, not the first use of the budget.
