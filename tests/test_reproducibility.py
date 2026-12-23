from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_universal_lock_covers_every_supported_environment() -> None:
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")

    assert 'requires-python = ">=3.11"' in lock
    for package in [
        "tokito-dsvire",
        "pypdf",
        "pytest",
        "hatchling",
        "rapidocr",
        "onnxruntime",
        "open-clip-torch",
        "torch",
        "torchvision",
    ]:
        assert f'name = "{package}"' in lock

    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'python_version = "3.11"' in pyproject
    assert '"numpy>=2.0,<2.5"' in pyproject


def test_container_runtime_export_is_exact_and_hash_pinned() -> None:
    runtime_lock = (ROOT / "requirements/runtime.lock").read_text(encoding="utf-8")
    requirements = [
        line for line in runtime_lock.splitlines() if line and not line.startswith((" ", "#"))
    ]

    assert requirements
    assert all("==" in requirement for requirement in requirements)
    assert runtime_lock.count("--hash=sha256:") >= len(requirements)
    assert not re.search(r"(?<![=])>=(?!=)", runtime_lock)


def test_container_never_resolves_dependencies_or_build_requirements() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")

    assert re.search(r"^FROM python:3\.12-slim-bookworm@sha256:[0-9a-f]{64}$", dockerfile, re.M)
    assert "--require-hashes -r requirements/runtime.lock" in dockerfile
    assert "PYTHONPATH=/app/src" in dockerfile
    assert "COPY fixtures/robustness ./fixtures/robustness" in dockerfile
    assert "COPY scripts/evaluate_robustness.py ./scripts/evaluate_robustness.py" in dockerfile
    assert "COPY THIRD_PARTY_NOTICES.md ./THIRD_PARTY_NOTICES.md" in dockerfile
    assert "COPY policy ./policy" in dockerfile
    assert "pip install --no-cache-dir --no-compile --require-hashes" in dockerfile
    assert "find /app -type d -name __pycache__" in dockerfile
    assert "find /app -type d -exec chmod 0755" in dockerfile
    assert "find /app -type f -exec chmod 0644" in dockerfile
    assert "pip install --no-cache-dir ." not in dockerfile
    assert "pip install --no-cache-dir --upgrade" not in dockerfile


def test_every_python_workflow_enforces_the_same_frozen_lock() -> None:
    # query-ranking-benchmark.yml and openclip-query-benchmark.yml used to be
    # checked in this loop. Both moved to Buildkite (.buildkite/steps/
    # query-ranking.sh and .buildkite/steps/openclip-query.sh) because the
    # self-hosted `tokito-vps` runner they required is decommissioned; the
    # equivalent frozen-lock assertions for them now live in
    # test_buildkite_benchmark_scripts_enforce_the_same_frozen_lock, below.
    # ci.yml, release.yml, and visual-benchmark.yml moved to Buildkite too.
    common = (ROOT / ".buildkite/steps/ci-common.sh").read_text(encoding="utf-8")
    assert 'want="0.12.3"' in common
    assert "require_uv_version() {" in common

    for name in ["ci.sh", "release-verify.sh", "visual-benchmark.sh"]:
        step = (ROOT / ".buildkite/steps" / name).read_text(encoding="utf-8")
        assert "require_uv_version" in step
        assert "uv sync --locked" in step
        assert "uv run --frozen --no-sync" in step
        assert "pip install -e" not in step
        if name == "visual-benchmark.sh":
            assert "python scripts/check_dependency_lock.py" in step
        else:
            assert "python scripts/verify_release.py" in step
            assert "scripts/evaluate_robustness.py" in step
            assert "scripts/audit_runtime_licenses.py" in step
    release = (ROOT / ".buildkite/steps/release-verify.sh").read_text(encoding="utf-8")
    assert release.count("--require-release-ready") == 2


def test_buildkite_benchmark_scripts_enforce_the_same_frozen_lock() -> None:
    # The Buildkite half of the property the loop above checks. query-ranking
    # and openclip-query run from .buildkite/steps/query-ranking.sh and
    # .buildkite/steps/openclip-query.sh, and they need to keep installing
    # from the same frozen lock.
    #
    # Buildkite has no setup-uv action to carry SETUP_UV's version pin, so the
    # pin lives in common.sh's require_uv_version instead. Assert it is
    # exactly 0.12.3 there, and that both step scripts actually call the
    # function — that call is what stops the pin from being quietly dropped
    # from a step without anyone noticing.
    common = (ROOT / ".buildkite/steps/common.sh").read_text(encoding="utf-8")
    assert 'want="0.12.3"' in common
    assert "require_uv_version() {" in common

    for name in ["openclip-query.sh", "query-ranking.sh"]:
        step = (ROOT / ".buildkite/steps" / name).read_text(encoding="utf-8")
        assert "require_uv_version" in step
        assert "uv sync --locked" in step
        assert "uv run --frozen --no-sync" in step
        assert "pip install -e" not in step
        assert "python scripts/check_dependency_lock.py" in step


def test_ci_proves_image_rootfs_reproducibility_and_publishes_evidence() -> None:
    step = (ROOT / ".buildkite/steps/ci.sh").read_text(encoding="utf-8")
    assert step.count("docker build --pull --no-cache") == 2
    assert step.count("docker export --output") == 2
    assert "scripts/compare_image_rootfs.py" in step
    assert "--inventory-out ci-out/image-rootfs-inventory.json" in step
    assert "ci-out/image-reproducibility.json" in step
    assert "upload_artifact ci-out/image-reproducibility.json" in step
    assert "upload_ci_out_evidence" in step
    pipeline = (ROOT / ".buildkite/pipeline.yml").read_text(encoding="utf-8")
    assert "artifact_paths:" in pipeline
    assert "ci-out/*.json" in pipeline


def test_docker_context_excludes_nested_bytecode() -> None:
    ignored = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert "**/__pycache__" in ignored
    assert "**/*.pyc" in ignored


def test_independent_builder_workflow_is_scheduled_attested_bounded_and_cleans_resources() -> None:
    # Independent image reproducibility moved off GitHub Actions to Buildkite.
    # The weekly cron is a Buildkite scheduled build with
    # TASK=image-reproducibility (`17 3 * * 1` UTC), not a workflow `on:`
    # block. GitHub's attest-build-provenance action has no equivalent on the
    # Linux agent; the JSON evidence is still produced and uploaded.
    upload = (ROOT / ".buildkite/upload.sh").read_text(encoding="utf-8")
    assert "image-reproducibility)" in upload
    pipeline = (ROOT / ".buildkite/image-reproducibility.yml").read_text(encoding="utf-8")
    assert "timeout_in_minutes: 20" in pipeline
    assert "concurrency: 1" in pipeline
    assert 'queue: "${TOKITO_CI_QUEUE:-linux}"' in pipeline
    assert "17 3 * * 1" in pipeline
    step = (ROOT / ".buildkite/steps/image-reproducibility.sh").read_text(encoding="utf-8")
    assert step.count("docker build --pull --no-cache") == 2
    assert "BUILDKITE_BUILD_ID" in step
    assert "docker image rm" in step
    assert "upload_artifact ci-out/image-reproducibility.json" in step
    assert "upload_artifact ci-out/image-rootfs-inventory.json" in step
    assert "--inventory-out ci-out/image-rootfs-inventory.json" in step
    assert "attest-build-provenance" in step
