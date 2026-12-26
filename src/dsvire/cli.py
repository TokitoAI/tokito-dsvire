"""DS-ViRe command line interface."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from .ablation_gates import AblationGateError
from .check_pins import check_pins
from .cycle_execution import CycleExecutionError
from .pin_diff import diff_pins
from .pipeline import (
    MAX_PDF_BYTES,
    DatasheetIdentity,
    IdentityAmbiguous,
    IdentityHint,
    RetrievalError,
    retrieve_symbol_evidence,
)
from .replacement import check_replacement
from .symbol_compile import compile_symbol, public_candidates, write_symbol_bundle
from .training_cli import add_training_commands, run_training_command
from .training_corpus import TrainingCorpusError
from .training_runtime import TrainingRunError


async def _platform_init(slug: str, label: str) -> str:
    from .platform_config import PlatformConfig
    from .platform_db import PlatformDatabase

    config = PlatformConfig.from_env()
    database = await PlatformDatabase.connect(config.database_url, maximum=2)
    try:
        await database.migrate()
        tenant_id = await database.ensure_tenant(slug)
        return await database.issue_api_key(tenant_id, label)
    finally:
        await database.close()


def _read_pdf(path: Path) -> bytes:
    with path.open("rb") as handle:
        payload = handle.read(MAX_PDF_BYTES + 1)
    if len(payload) < 8 or len(payload) > MAX_PDF_BYTES:
        raise RetrievalError(f"PDF size outside 8..={MAX_PDF_BYTES} bytes")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(prog="dsvire")
    commands = parser.add_subparsers(dest="command", required=True)
    evidence = commands.add_parser("extract-evidence")
    evidence.add_argument("pdf", type=Path)
    evidence.add_argument("--manufacturer", required=True)
    evidence.add_argument("--mpn", required=True)
    evidence.add_argument("--package", required=True)
    evidence.add_argument("--source-url")
    evidence.add_argument("--out", type=Path, required=True)
    check = commands.add_parser("check-pins", help="compare cited pin assignments in a PDF")
    check.add_argument("pdf", type=Path)
    check.add_argument("--manufacturer", required=True)
    check.add_argument("--mpn", required=True)
    check.add_argument("--package", required=True)
    check.add_argument("--out", type=Path, required=True)
    diff = commands.add_parser("diff-pins", help="show which pins changed between two revisions")
    diff.add_argument("old_pdf", type=Path)
    diff.add_argument("new_pdf", type=Path)
    diff.add_argument("--manufacturer", required=True)
    diff.add_argument("--mpn", required=True)
    diff.add_argument("--package", required=True)
    diff.add_argument("--out", type=Path, required=True)
    replacement = commands.add_parser(
        "check-replacement", help="compare pin numbers and names on two parts"
    )
    for side in ("original", "candidate"):
        replacement.add_argument(f"{side}_pdf", type=Path)
        replacement.add_argument(f"--{side}-manufacturer", required=True)
        replacement.add_argument(f"--{side}-mpn", required=True)
        replacement.add_argument(f"--{side}-package", required=True)
    replacement.add_argument("--out", type=Path, required=True)
    compile_cmd = commands.add_parser(
        "compile-symbol", help="compile a schematic SVG and JSON from a datasheet PDF"
    )
    compile_cmd.add_argument("pdf", type=Path)
    compile_cmd.add_argument("--manufacturer", default="")
    compile_cmd.add_argument("--mpn", default="")
    compile_cmd.add_argument("--package", default="")
    compile_cmd.add_argument("--source-url")
    compile_cmd.add_argument("--out", type=Path, required=True)
    platform_init = commands.add_parser(
        "platform-init", help="migrate the platform DB and issue a tenant API key"
    )
    platform_init.add_argument("--tenant", required=True)
    platform_init.add_argument("--label", default="initial")
    add_training_commands(commands)
    args = parser.parse_args()

    if args.command in {
        "cycle-v4-status",
        "cycle-v5-status",
        "corpus-audit",
        "training-bind",
        "ablation-gates",
    }:
        try:
            return run_training_command(args)
        except (
            CycleExecutionError,
            TrainingCorpusError,
            TrainingRunError,
            AblationGateError,
            OSError,
            json.JSONDecodeError,
        ) as exc:
            parser.error(str(exc))

    if args.command == "platform-init":
        token = asyncio.run(_platform_init(args.tenant, args.label))
        print(token)
        return 0

    if args.command == "check-pins":
        try:
            report = check_pins(
                _read_pdf(args.pdf),
                DatasheetIdentity(
                    args.manufacturer.strip(), args.mpn.strip(), args.package.strip()
                ),
                args.out,
            )
        except (OSError, RetrievalError) as exc:
            parser.error(str(exc))
        print(json.dumps({"verdict": report["verdict"], "report": str(args.out / "report.html")}))
        return 0

    if args.command == "diff-pins":
        try:
            report = diff_pins(
                _read_pdf(args.old_pdf),
                _read_pdf(args.new_pdf),
                DatasheetIdentity(
                    args.manufacturer.strip(), args.mpn.strip(), args.package.strip()
                ),
                args.out,
            )
        except (OSError, RetrievalError) as exc:
            parser.error(str(exc))
        print(json.dumps({"verdict": report["verdict"], "report": str(args.out / "report.html")}))
        return 0

    if args.command == "check-replacement":
        try:
            report = check_replacement(
                _read_pdf(args.original_pdf),
                _read_pdf(args.candidate_pdf),
                DatasheetIdentity(
                    args.original_manufacturer.strip(),
                    args.original_mpn.strip(),
                    args.original_package.strip(),
                ),
                DatasheetIdentity(
                    args.candidate_manufacturer.strip(),
                    args.candidate_mpn.strip(),
                    args.candidate_package.strip(),
                ),
                args.out,
            )
        except (OSError, RetrievalError) as exc:
            parser.error(str(exc))
        print(json.dumps({"verdict": report["verdict"], "report": str(args.out / "report.html")}))
        return 0

    if args.command == "compile-symbol":
        try:
            result = compile_symbol(
                _read_pdf(args.pdf),
                args.out,
                IdentityHint(args.manufacturer, args.mpn, args.package, args.source_url),
            )
        except IdentityAmbiguous as exc:
            print(
                json.dumps(
                    {"code": "ambiguous_identity", "candidates": public_candidates(exc)},
                    indent=2,
                )
            )
            return 2
        except (OSError, RetrievalError) as exc:
            parser.error(str(exc))
        write_symbol_bundle(result, args.out)
        print(
            json.dumps(
                {key: value for key, value in result.items() if key != "evidence"},
                indent=2,
            )
        )
        return 0

    try:
        bundle = retrieve_symbol_evidence(
            _read_pdf(args.pdf),
            DatasheetIdentity(args.manufacturer, args.mpn, args.package, args.source_url),
            args.out,
        )
    except (OSError, RetrievalError) as exc:
        parser.error(str(exc))
    print(json.dumps(bundle, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
