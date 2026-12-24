// Public, local-only examples based on the identity registry in
// evaluation/identity_registry.v1.json. No PDF bytes, crops, or live calls.
const sampleNote =
  "Illustrative UI data only. No PDF was loaded and no identity or region was evaluated.";

const region = (id, type, label, page, bbox, caption) => ({
  id,
  type,
  label,
  page,
  bbox,
  caption,
});

export const BENCH_CASES = [
  {
    id: "lm358",
    label: "LM358DR",
    sublabel: "SOIC-8",
    manufacturer: "Texas Instruments",
    mpn: "LM358DR",
    package: "SOIC-8",
    datasheetId: "ti-lm358-rev-ab-2024-10",
    revision: "Rev. AB · Oct 2024",
    sha256: "ef646b009b0524a8c564406095632cbe1d2ebe26a399d845565241d2cfaad038",
    outcome: "demo_only",
    regions: [
      region("r_pinout_01", "pinout", "Pinout", "example 1", [0.09, 0.14, 0.56, 0.56], "Illustrative pinout area"),
      region("r_pin_table_01", "table", "Pin table", "example 2", [0.09, 0.61, 0.91, 0.89], "Illustrative pin table area"),
      region("r_package_01", "package", "Orderable row", "example 3", [0.60, 0.14, 0.91, 0.56], "Illustrative package row"),
    ],
    pins: [
      ["1", "1OUT", "output"],
      ["2", "1IN-", "input"],
      ["3", "1IN+", "input"],
      ["4", "GND", "power"],
      ["5", "2IN+", "input"],
      ["6", "2IN-", "input"],
      ["7", "2OUT", "output"],
      ["8", "VCC", "power"],
    ],
  },
  {
    id: "tps5430",
    label: "TPS5430DDAR",
    sublabel: "SO-PowerPAD-8",
    manufacturer: "Texas Instruments",
    mpn: "TPS5430DDAR",
    package: "SO-PowerPAD-8",
    datasheetId: "ti-tps5430-rev-l-2026-04",
    revision: "Rev. L · Apr 2026",
    sha256: "88c98e6e51851285fbbfc17837d002b29af7cd3fe30442fa7e4612c5179985da",
    outcome: "demo_only",
    regions: [
      region("r_pinout_01", "pinout", "Pinout", "example 1", [0.09, 0.14, 0.53, 0.54], "Illustrative pinout area"),
      region("r_pin_table_01", "table", "Pin table", "example 2", [0.09, 0.59, 0.91, 0.90], "Illustrative pin table area"),
      region("r_package_01", "package", "Orderable row", "example 3", [0.57, 0.14, 0.91, 0.54], "Illustrative package row"),
    ],
    pins: [
      ["1", "BOOT", "passive"],
      ["2", "NC", "passive"],
      ["3", "NC", "passive"],
      ["4", "VSENSE", "input"],
      ["5", "ENA", "input"],
      ["6", "GND", "power"],
      ["7", "VIN", "power"],
      ["8", "PH", "output"],
    ],
  },
  {
    id: "ne555",
    label: "NE555DR",
    sublabel: "SOIC-8",
    manufacturer: "Texas Instruments",
    mpn: "NE555DR",
    package: "SOIC-8",
    datasheetId: "ti-ne555-rev-k",
    revision: "Rev. K",
    sha256: "dae2be1a919b0cfe2d34e120cbbda2d638204e3000b1555004c4c76cf5c1f30f",
    outcome: "demo_only",
    regions: [
      region("r_pinout_01", "pinout", "Pinout", "example 1", [0.09, 0.15, 0.55, 0.57], "Illustrative pinout area"),
      region("r_pin_table_01", "table", "Pin table", "example 2", [0.09, 0.62, 0.91, 0.89], "Illustrative pin table area"),
      region("r_package_01", "package", "Orderable row", "example 3", [0.59, 0.15, 0.91, 0.57], "Illustrative package row"),
    ],
    pins: [
      ["1", "GND", "power"],
      ["2", "TRIG", "input"],
      ["3", "OUT", "output"],
      ["4", "RESET", "input"],
      ["5", "CONT", "input"],
      ["6", "THRES", "input"],
      ["7", "DISCH", "output"],
      ["8", "VCC", "power"],
    ],
  },
  {
    id: "abstain",
    label: "Wrong package",
    sublabel: "Expected abstention",
    manufacturer: "Texas Instruments",
    mpn: "LM358DR",
    package: "TSSOP-8",
    datasheetId: "ti-lm358-rev-ab-2024-10",
    revision: "Rev. AB · Oct 2024",
    sha256: "ef646b009b0524a8c564406095632cbe1d2ebe26a399d845565241d2cfaad038",
    outcome: "identity_mismatch",
    regions: [],
    pins: [],
    abstainReason: "identity_package_mismatch",
    abstainDetail: "Example only: the requested package does not match the registered part.",
  },
];

export const PIPELINE_STAGES = [
  {
    id: "input",
    step: "01",
    name: "Input",
    status: "live",
    summary: "Accept a datasheet with the exact part identity to check.",
  },
  {
    id: "identity",
    step: "02",
    name: "Identity",
    status: "live",
    summary: "Match manufacturer, exact MPN, and package against the document.",
  },
  {
    id: "retrieval",
    step: "03",
    name: "Retrieval",
    status: "partial",
    summary: "Find candidate pinouts, tables, and package regions. Visual verification is in progress.",
  },
  {
    id: "evidence",
    step: "04",
    name: "Evidence",
    status: "live",
    summary: "Return source identity and typed regions with page bounds and source hashes.",
  },
];

export const BENCHMARK_METRICS = [
  {
    label: "ColSmol dev nDCG@5",
    value: "0.417",
    pct: 41.7,
    targetPct: null,
    tone: "mint",
  },
  {
    label: "ColSmol dev R@5",
    value: "0.544",
    pct: 54.4,
    targetPct: null,
    tone: "indigo",
  },
  {
    label: "Held-out positive coverage",
    value: "46.7%",
    pct: 46.7,
    targetPct: 50.0,
    tone: "amber",
  },
  {
    label: "Wrong figures / identities accepted",
    value: "0",
    pct: 100,
    targetPct: null,
    tone: "safe",
  },
];

export function buildEvidenceJson(c) {
  return {
    demo_only: true,
    note: sampleNote,
    schema_reference: "dsvire.symbol-evidence.v2",
    datasheet: {
      id: c.datasheetId,
      content_sha256: c.sha256,
      manufacturer: c.manufacturer,
      mpn: c.mpn,
      package: c.package,
    },
    identity_verification: {
      status: "not_run",
      expected_result: c.outcome === "identity_mismatch" ? "abstain" : "requires_real_evidence",
    },
    regions: c.regions.map((r) => ({
      region_id: r.id,
      type: r.type,
      sample_page: r.page,
      illustrative_bbox_norm: r.bbox,
      crop: "not_loaded",
      verification: "not_run",
      caption: r.caption,
    })),
  };
}

