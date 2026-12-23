"""One fail-closed, reviewable release verification pipeline."""

from __future__ import annotations

import dataclasses
import json
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
EXPECTED_UV_VERSION = "0.12.3"


class ReleaseVerificationError(RuntimeError):
    """A required release gate failed."""


@dataclasses.dataclass(frozen=True)
class Stage:
    name: str
    command: tuple[str, ...]


@dataclasses.dataclass(frozen=True)
class StageResult:
    name: str
    elapsed_seconds: float


Runner = Callable[..., subprocess.CompletedProcess[str]]


def _stages(
    build_out: Path, robustness_out: Path, hostile_out: Path, license_out: Path
) -> tuple[Stage, ...]:
    python = sys.executable
    return (
        Stage("dependency-lock", (python, "scripts/check_dependency_lock.py")),
        Stage("static-types", ("mypy", "src/dsvire", "scripts")),
        Stage("lint", ("ruff", "check", ".")),
        Stage("format", ("ruff", "format", "--check", ".")),
        Stage("compile", (python, "-m", "compileall", "-q", "src", "scripts")),
        Stage("tests-and-artifacts", ("pytest", "-q")),
        Stage(
            "generated-robustness-corpus",
            (
                python,
                "scripts/evaluate_robustness.py",
                "--json-out",
                str(robustness_out),
            ),
        ),
        Stage(
            "runtime-license-policy",
            (
                python,
                "scripts/audit_runtime_licenses.py",
                "--json-out",
                str(license_out),
            ),
        ),
        Stage(
            "hostile-pdf-resource-gate",
            (
                python,
                "scripts/evaluate_hostile_pdfs.py",
                "--json-out",
                str(hostile_out),
            ),
        ),
        Stage(
            "package-build",
            (python, "-m", "build", "--no-isolation", "--outdir", str(build_out)),
        ),
        Stage(
            "runtime-vulnerability-audit",
            (
                "pip-audit",
                "--requirement",
                "requirements/runtime.lock",
                "--strict",
                "--require-hashes",
                # CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9: Pillow ImageMath
                # INT32_MIN / -1. No fixed PyPI release yet (13.1.0 is
                # scheduled 2027-01-02). DS-ViRe never imports ImageMath.
                # Recheck after 2027-01-03.
                "--ignore-vuln",
                "CVE-2026-137940",
            ),
        ),
    )


def verify_release(*, runner: Runner = subprocess.run) -> dict[str, Any]:
    """Run every offline-safe release gate in order and return bounded evidence."""
    version = runner(
        ("uv", "--version"),
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    expected = f"uv {EXPECTED_UV_VERSION}"
    actual_version = version.stdout.strip()
    if (
        version.returncode != 0
        or re.match(rf"^{re.escape(expected)}(?:\s|$)", actual_version) is None
    ):
        raise ReleaseVerificationError(
            f"uv version gate failed: expected {expected!r}, got {actual_version!r}"
        )

    results: list[StageResult] = []
    with tempfile.TemporaryDirectory(prefix="dsvire-release-") as directory:
        build_out = Path(directory) / "dist"
        robustness_out = Path(directory) / "robustness.json"
        hostile_out = Path(directory) / "hostile-pdf.json"
        license_out = Path(directory) / "runtime-licenses.json"
        for stage in _stages(build_out, robustness_out, hostile_out, license_out):
            started = time.perf_counter()
            completed = runner(
                stage.command,
                cwd=ROOT,
                check=False,
                text=True,
            )
            elapsed = time.perf_counter() - started
            if completed.returncode != 0:
                raise ReleaseVerificationError(
                    f"release stage {stage.name!r} failed with exit code {completed.returncode}"
                )
            results.append(StageResult(stage.name, elapsed))
        try:
            robustness = json.loads(robustness_out.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ReleaseVerificationError(
                "generated robustness corpus did not emit valid evidence"
            ) from exc
        if (
            robustness.get("schema_version") != "dsvire.robustness-result.v1"
            or robustness.get("ok") is not True
            or not isinstance(robustness.get("case_count"), int)
            or robustness["case_count"] < 1
            or not re.fullmatch(r"[0-9a-f]{64}", str(robustness.get("manifest_sha256", "")))
        ):
            raise ReleaseVerificationError("generated robustness evidence failed validation")
        try:
            hostile = json.loads(hostile_out.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ReleaseVerificationError("hostile PDF gate did not emit valid evidence") from exc
        if (
            hostile.get("schema_version") != "dsvire.hostile-pdf-evidence.v1"
            or hostile.get("ok") is not True
            or hostile.get("case_count") != 48
            or not re.fullmatch(r"[0-9a-f]{64}", str(hostile.get("campaign_sha256", "")))
            or not isinstance(hostile.get("peak_rss_bytes"), int)
        ):
            raise ReleaseVerificationError("hostile PDF evidence failed validation")
        try:
            license_audit = json.loads(license_out.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ReleaseVerificationError(
                "runtime license policy did not emit valid evidence"
            ) from exc
        decisions = license_audit.get("legal_decisions")
        if (
            license_audit.get("schema_version") != "dsvire.runtime-license-audit.v1"
            or license_audit.get("ok") is not True
            or not isinstance(license_audit.get("release_ready"), bool)
            or not isinstance(license_audit.get("runtime_package_count"), int)
            or license_audit["runtime_package_count"] < 1
            or not isinstance(decisions, list)
            or any(
                not isinstance(item, dict)
                or not isinstance(item.get("name"), str)
                or not isinstance(item.get("version"), str)
                for item in decisions
            )
        ):
            raise ReleaseVerificationError("runtime license evidence failed validation")
    return {
        "schema_version": "dsvire.release-verification.v1",
        "ok": True,
        "uv_version": EXPECTED_UV_VERSION,
        "stages": [dataclasses.asdict(result) for result in results],
        "artifacts": {
            "robustness": {
                "schema_version": robustness["schema_version"],
                "manifest_sha256": robustness["manifest_sha256"],
                "case_count": robustness["case_count"],
            },
            "hostile_pdf": {
                "schema_version": hostile["schema_version"],
                "campaign_sha256": hostile["campaign_sha256"],
                "case_count": hostile["case_count"],
                "outcomes": hostile["outcomes"],
                "elapsed_ms": hostile["elapsed_ms"],
                "peak_rss_bytes": hostile["peak_rss_bytes"],
            },
            "runtime_licenses": {
                "schema_version": license_audit["schema_version"],
                "release_ready": license_audit["release_ready"],
                "runtime_package_count": license_audit["runtime_package_count"],
                "legal_decisions": [
                    {"name": item["name"], "version": item["version"]} for item in decisions
                ],
            },
        },
    }


def write_report(report: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)
