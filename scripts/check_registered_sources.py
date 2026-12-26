"""Check registered benchmark PDFs in local caches without downloading anything."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from dsvire.eval_sources import check_registered_sources
from dsvire.visual_metrics import ALLOWED_SPLITS
from dsvire.visual_registry import load_visual_registry_data

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--registry", type=Path, default=ROOT / "evaluation/visual_registry.v1.json"
    )
    parser.add_argument("--cache-root", type=Path, action="append", required=True)
    parser.add_argument("--split", choices=sorted(ALLOWED_SPLITS), default="development")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()

    try:
        registry = load_visual_registry_data(json.loads(args.registry.read_text(encoding="utf-8")))
        documents = check_registered_sources(args.cache_root, registry, args.split)
        counts = {
            status: sum(doc["status"] == status for doc in documents)
            for status in ("ok", "missing", "damaged")
        }
        ready = counts["ok"] == len(documents)
        if args.json_out is not None:
            output: Path = args.json_out
            if (
                output.suffix.lower() == ".pdf"
                or output.resolve() == args.registry.resolve()
                or output.is_symlink()
                or (output.exists() and output.stat().st_nlink > 1)
            ):
                raise ValueError("--json-out must be a separate report file")
            report = {
                "schema_version": "dsvire.source-preflight.v1",
                "registry_sha256": registry.content_sha256,
                "split": args.split,
                "ready": ready,
                "counts": counts,
                "documents": documents,
            }
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    for doc in documents:
        warning = ", ".join(doc["damaged_paths"])
        detail = f" (damaged: {warning})" if warning else ""
        print(f"{doc['document_id']}: {doc['status']}{detail}")
    print(f"{len(documents)} documents: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    return 0 if ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
