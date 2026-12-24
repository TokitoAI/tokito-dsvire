# Dataset, MCP, and API findings

This is the public summary of the DSViRE source survey. Use the
[readiness page](../PROJECT_READINESS.md) for local intake counts and current
blockers, and the [VPS checklist](dsvire-vps-handoff.md) for what to run.
Survey entries are candidates. Each new use needs its own source, revision,
and permission check.

## Dataset decisions

| Sources reviewed | How to use them |
| --- | --- |
| Vendor corpus v1, frozen development registry, and the [Arduino STM32H747 pilot files](stm32h747-rights-cleared-pilot.md) | Start with the two Arduino PDFs already on hand after rights and label review. Use the vendor corpus as an annotation queue after per-document review. Keep the original benchmark blocked until its eight exact missing PDFs are recovered or a distinct cohort is registered. |
| [STM32 open pin data](https://github.com/STMicroelectronics/STM32_open_pin_data), [Microchip device packs](https://packs.download.microchip.com), [LibrePCB Base](https://github.com/LibrePCB-Libraries/LibrePCB_Base.lplib), [KiCad Symbols](https://gitlab.com/kicad/libraries/kicad-symbols), [Fritzing Parts](https://github.com/fritzing/fritzing-parts), [Pinout.xyz](https://github.com/pinout-xyz/Pinout.xyz), [Horizon Pool](https://github.com/horizon-eda/horizon-pool), CircuitBase, partinfo, and family-specific pin data | Cross-check part numbers, packages, or pins where the exact release and source terms allow. Keep PDF region labels tied to the original document. Pin matches alone cannot establish interchangeability. |
| [OpenTitan docs](https://github.com/lowRISC/opentitan), [Infineon datasheetindex benchmark](https://github.com/Infineon/datasheetindex/tree/main/benchmark), [SamePinout](https://huggingface.co/datasets/shimmerhuang/same-pinout) and [On Board](https://huggingface.co/datasets/shimmerhuang/same-pinout-on-board) | Borrow examples for structured annotation, evidence verification, and similar-looking negative cases. Each has a different task from retrieving an exact pinout region. |
| [ViDoRe V3 Industrial](https://huggingface.co/datasets/vidore/vidore_v3_industrial), DocLang-ViDoRe, SPIQA, PDFQA, and other ViDoRe subsets | Consider a small pinned external evaluation subset if the pilot identifies a visual retrieval gap. Check the licenses for the original documents separately from the annotations. |
| [DocLayNet](https://huggingface.co/datasets/docling-project/DocLayNet-v1.2), [SynthTabNet OTSL](https://huggingface.co/datasets/docling-project/SynthTabNet_OTSL), PubTables-1M, FinTabNet, and PubLayNet | Layout and table structure aids if a baseline identifies that bottleneck. The local DocLayNet shard contains finance pages. None of these supplies semiconductor ground truth. |
| ColPali training set, VisRAG, DocVQA, MP-DocVQA, MMLongBench-Doc, Docmatix, PinDef, and the semiconductor datasheet JSON/screenshot set | Leave outside the acquisition queue. The survey found weak domain fit, unresolved source or training rights, or both. |
| KiCad project and rebuild tests, SKY130, AnalogGym, PCBSchemaGen, Open Schematics, SchGen, KiCad Netlist SFT, OmniSch/OmniLayout, and EDA-bench | Possible separate Tokito schematic, simulation, or verifier experiments. Review each source's terms and original project provenance. These do not supply DSViRE's pin-region labels or Tokito-specific decision outcomes. |

No new dataset download is needed for the DSViRE pilot. The missing ingredient
is human-reviewed examples pairing the right pin diagram and pin-function table
with an exact manufacturer, part number, package, view, PDF revision, and page
region. Include a similar but wrong candidate and cases where no suitable
evidence exists. Record permission for processing and publication separately.

## MCP and API findings

### Tokito and DSViRE

- **Tokito MCP is the catalog lookup.** In a read-only check on December 24,
  2026, `/v1/health` reported success and `/v1/manifest` reported 22,756
  symbols in 222 libraries. The MCP session listed seven tools, including
  symbol search, exact MPN resolution, symbol retrieval, and provenance.
  The service also exposed REST catalog and generated-symbol lookup. These
  observations describe that catalog snapshot. [Tokito MCP endpoint](https://mcp.tokito.dev/mcp) ·
  [Public manifest](https://mcp.tokito.dev/v1/manifest)
- **DSViRE HTTP is the evidence service.** It documents authenticated upload,
  job status and streaming updates, and evidence bundle retrieval. The
  authenticated `POST /v1/evidence/symbol` path returns source-backed
  evidence for a supplied PDF and exact part identity. The dedicated DSViRE
  MCP evidence workflow is tracked separately.
  [Service architecture](../SERVICE_ARCHITECTURE.md) · [CLI and MCP issue](https://github.com/TokitoAI/tokito-dsvire/issues/158)
- **The provenance contract needs agreement.** DSViRE expects a closed
  verification schema. Tokito MCP's public provenance payload has a different
  shape. Agree with the MCP owner on the authenticated full record or the
  approved public contract, then verify an actual lookup end to end.
  [Provenance issue](https://github.com/TokitoAI/tokito-dsvire/issues/183)

### External lookups from the survey

| Services | Potential use |
| --- | --- |
| [Analog Devices MCP](https://www.analog.com/en/resources/ai-assisted-design/mcp-server.html), [Renesas MCP](https://www.renesas.com/en/design-resources/renesas-mcp-server), [datasheets.md MCP](https://datasheets.md/docs/integrations/mcp) | Find vendor documents, candidate sections, figures, and parts where available. Verify the original PDF revision and page region before using the result as evidence. |
| [DigiKey](https://developer.digikey.com/api-user-agreement), [Mouser](https://www.mouser.com/en/api-hub/), [Nexar](https://nexar.com/api), [TI](https://www.ti.com/tool/API-PORTAL), [Microchip](https://www.microchip.com/en-us/support/api-documentation), SheetsData, and Solder MCP | Look up parts, document links, or offers when the service permits the request. Keep stored copies and bulk acquisition subject to the provider's terms. |
| SnapMagic, Ultra Librarian, JLCSearch/EasyEDA, and Infineon datasheetindex | Commercial symbol or footprint lookups, unofficial component lookup, and document tooling. Verify the service and upstream data terms separately. |
| [PCB Skill](https://github.com/daishuge/pcb-skill) | Later PCB workflow reference for independent output verification. The EasyEDA integration is outside the DSViRE pilot. |

Recommended lookup order for a future integration:

1. Search the Tokito catalog for candidates. For generated symbols, resolve by
   manufacturer, exact part number, and package. Treat availability hints from
   part-offer lookup as search leads.
2. If evidence is missing, use a permitted vendor lookup for public part
   identifiers. Match the expected document revision and verify the original
   diagram or table before adding any region to the evidence pack.
3. Keep source identity and uncertainty attached to the returned candidate.
   Ask for review if the part, package, view, or provenance cannot be verified.

None of the external services are required for the two-file Arduino pilot.
API or MCP access is for lookup under the applicable terms. Permission to
store, redistribute, or train on the returned material needs separate review.
