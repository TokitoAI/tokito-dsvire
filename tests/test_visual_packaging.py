from __future__ import annotations

import json
import tomllib
from pathlib import Path

from dsvire.visual_adapters import (
    OPENCLIP_MODEL_BYTES,
    OPENCLIP_MODEL_REVISION,
    OPENCLIP_MODEL_SHA256,
    OPENCLIP_MODEL_URL,
)


def test_visual_runtime_is_optional_but_ci_and_release_verify_it() -> None:
    root = Path(__file__).parents[1]
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    visual = pyproject["project"]["optional-dependencies"]["visual"]

    assert visual == [
        "numpy>=2.0,<2.5",
        "onnxruntime>=1.27,<2",
        "psutil>=7.2.2,<8",
        "rapidocr>=3.9.2,<4",
    ]
    for step_name in ["ci.sh", "release-verify.sh"]:
        step = (root / ".buildkite/steps" / step_name).read_text(encoding="utf-8")
        assert "uv sync --locked --extra test --extra visual" in step
        assert "python scripts/verify_release.py" in step
        assert "uv run --frozen --no-sync" in step


def test_full_visual_benchmark_workflow_is_manual_pinned_and_evidence_only() -> None:
    # Visual benchmark moved off GitHub Actions to Buildkite. Buildkite has no
    # workflow_dispatch, so "manual" here means TASK=visual-benchmark plus
    # ADAPTER gates the single committed pipeline step; nothing runs on push.
    root = Path(__file__).parents[1]
    upload = (root / ".buildkite/upload.sh").read_text(encoding="utf-8")
    assert "visual-benchmark)" in upload
    assert "ADAPTER" in upload
    pipeline = (root / ".buildkite/benchmark-visual.yml").read_text(encoding="utf-8")
    assert "concurrency_group:" in pipeline
    assert "concurrency: 1" in pipeline
    assert "timeout_in_minutes: 20" in pipeline
    assert 'queue: "${TOKITO_CI_QUEUE:-linux}"' in pipeline
    assert "text-layout" in upload
    assert "rapidocr" in upload
    assert "openclip" in upload
    step = (root / ".buildkite/steps/visual-benchmark.sh").read_text(encoding="utf-8")
    assert 'if [ "$ADAPTER" = openclip ]' in step
    assert "uv sync --locked" in step
    assert "--extra openclip" in step
    assert "python scripts/check_dependency_lock.py" in step
    assert '"$CI_SCRATCH/dsvire-visual-sources"' in step
    assert "sha256sum" in step
    assert "ci-out" in step
    assert "upload_artifact" in step
    common = (root / ".buildkite/steps/ci-common.sh").read_text(encoding="utf-8")
    assert "buildkite-agent artifact upload" in common
    release = (root / ".buildkite/steps/release-verify.sh").read_text(encoding="utf-8")
    assert "upload_artifact" in release
    assert "upload_ci_out_evidence" in release
    publish = (root / ".buildkite/steps/release-publish.sh").read_text(encoding="utf-8")
    assert "docker manifest inspect" in publish
    assert "manifest unknown" in publish
    assert "name unknown" in publish
    assert "--provenance=true" in publish
    assert "--sbom=true" in publish
    assert "--driver docker-container" in publish
    assert "docker buildx create --name" in publish
    assert "--driver docker-container --use" not in publish
    assert "isDraft" in publish
    assert "already published" in publish
    assert "--draft" in publish
    assert "--clobber" in publish
    assert "--draft=false" in publish
    assert "mint_gh_token" in publish
    assert "missing release-verification.json" in publish
    assert "missing identity-eval.json" in publish
    assert 'artifact download "ci-out/release-verification.json" .' in publish
    assert 'artifact download "ci-out/identity-eval.json" .' in publish
    assert (
        'artifact download "ci-out/release-verification.json" . >/dev/null 2>&1 || true'
        not in publish
    )
    upload = (root / ".buildkite/upload.sh").read_text(encoding="utf-8")
    assert r"^v[0-9]+\.[0-9]+\.[0-9]+$" in upload
    tag_check = upload.index("refusing to upload any pipeline")
    first_upload = min(
        upload.index(line)
        for line in upload.splitlines()
        if line.lstrip().startswith("buildkite-agent pipeline upload")
    )
    assert tag_check < first_upload


def test_full_corpus_query_workflow_is_manual_pinned_and_source_free() -> None:
    # This benchmark moved off GitHub Actions to Buildkite: the self-hosted
    # `tokito-vps` runner it required (for the warm corpus cache) is
    # decommissioned. Buildkite has no workflow_dispatch, so "manual" here
    # means TASK=query-ranking gates the single committed pipeline step
    # rather than an `on:` trigger; nothing runs on push.
    root = Path(__file__).parents[1]
    upload = (root / ".buildkite/upload.sh").read_text(encoding="utf-8")
    assert "query-ranking)" in upload
    pipeline = (root / ".buildkite/benchmark-query-ranking.yml").read_text(encoding="utf-8")
    assert "concurrency_group:" in pipeline
    assert "concurrency: 1" in pipeline
    assert "timeout_in_minutes: 20" in pipeline
    assert "queue: linux" in pipeline
    step = (root / ".buildkite/steps/query-ranking.sh").read_text(encoding="utf-8")
    assert "require_benchmark_corpus" in step
    assert '--cache-root "$BENCHMARK_CORPUS"' in step
    assert '--download-cache "$BENCHMARK_SCRATCH/dsvire-query-sources"' in step
    assert "--ranking-out" not in step
    assert "ci-out" in step
    assert "sha256sum" in step
    assert "buildkite-agent artifact upload" in step
    assert "artifacts/*.pdf" not in step
    common = (root / ".buildkite/steps/common.sh").read_text(encoding="utf-8")
    assert "/opt/tokito-benchmark-assets" in common
    assert ".dsvire-benchmark-sources" in common


def test_openclip_query_workflow_is_private_pinned_and_source_free() -> None:
    # Same move as query-ranking, above: off the decommissioned self-hosted
    # `tokito-vps` runner and onto Buildkite, gated by TASK=openclip-query
    # instead of workflow_dispatch.
    root = Path(__file__).parents[1]
    upload = (root / ".buildkite/upload.sh").read_text(encoding="utf-8")
    assert "openclip-query)" in upload
    pipeline = (root / ".buildkite/benchmark-openclip-query.yml").read_text(encoding="utf-8")
    assert "concurrency_group:" in pipeline
    assert "concurrency: 1" in pipeline
    assert "timeout_in_minutes: 20" in pipeline
    assert "queue: linux" in pipeline
    step = (root / ".buildkite/steps/openclip-query.sh").read_text(encoding="utf-8")
    assert "--extra openclip" in step
    assert "ac4f8c4b88af6d963118cbf40ad93176d092abbedfcb752601ae1866352656e6" in step
    # The missing-weights guard matters more than the corpus guard here:
    # --model is required with no fallback, unlike --cache-root.
    assert "require_benchmark_model" in step
    assert ".dsvire-benchmark-models" in step
    assert "--ranking-out" not in step
    assert "ci-out" in step
    assert "sha256sum" in step
    assert "buildkite-agent artifact upload" in step
    assert "artifacts/*.pdf" not in step
    assert "artifacts/*.safetensors" not in step
    common = (root / ".buildkite/steps/common.sh").read_text(encoding="utf-8")
    assert "/opt/tokito-benchmark-assets" in common
    assert "require_benchmark_model() {" in common


def test_openclip_model_registry_matches_the_fail_closed_runtime_contract() -> None:
    root = Path(__file__).parents[1]
    registry = json.loads((root / "evaluation/visual_models.v1.json").read_text(encoding="utf-8"))

    assert registry["schema_version"] == "dsvire.visual-model-registry.v1"
    assert len(registry["models"]) == 1
    model = registry["models"][0]
    assert set(model) == {
        "id",
        "architecture",
        "implementation",
        "source_url",
        "source_revision",
        "content_sha256",
        "content_bytes",
        "license",
        "redistribution",
        "terms_note",
    }
    assert model["source_url"] == OPENCLIP_MODEL_URL
    assert model["source_revision"] == OPENCLIP_MODEL_REVISION
    assert model["content_sha256"] == OPENCLIP_MODEL_SHA256
    assert model["content_bytes"] == OPENCLIP_MODEL_BYTES
    assert model["redistribution"] == "download_only"
