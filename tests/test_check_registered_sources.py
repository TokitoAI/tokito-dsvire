from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from dsvire.eval_sources import check_registered_sources
from dsvire.visual_registry import REGISTRY_VERSION, load_visual_registry_data

ROOT = Path(__file__).resolve().parents[1]
FIRST = b"%PDF-1.7\nfirst"
SECOND = b"%PDF-1.7\nsecond"
HELD_OUT = b"%PDF-1.7\nheld out"


def _document(name: str, payload: bytes, split: str = "development") -> dict[str, object]:
    identity = {"manufacturer": "Acme", "mpn": name, "package": "SOIC-8"}
    return {
        "id": name,
        "document_group": name,
        "split": split,
        "category": "regulator",
        "source": {"url": "https://example.invalid/doc.pdf", "revision": "1"},
        "content_sha256": hashlib.sha256(payload).hexdigest(),
        "redistribution": "redistributable",
        "license_note": "Synthetic fixture",
        "identity": identity,
        "review": {
            "status": "reviewed",
            "reviewers": ["tester"],
            "reviewed_at": "2026-01-01T00:00:00Z",
            "annotation_revision": "1",
        },
        "cases": [
            {
                "id": f"{region}-{label}",
                "label": label,
                "region_type": region,
                "page": 1,
                "bbox_norm": [0, 0, 1, 1],
                "view": "not_applicable",
                "claimed_identity": identity,
                "rationale": "Synthetic case",
            }
            for region, label in (
                ("table", "positive"),
                ("package", "positive"),
                ("pinout", "positive"),
                ("table", "wrong_figure"),
            )
        ],
    }


@pytest.fixture
def registry(tmp_path: Path) -> Path:
    data = {
        "schema_version": REGISTRY_VERSION,
        "documents": [
            _document("zeta", FIRST),
            _document("held-out", HELD_OUT, "calibration"),
            _document("alpha", SECOND),
        ],
    }
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _run(registry: Path, *args: str | Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "scripts/check_registered_sources.py", "--registry", registry, *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def test_all_ok_and_each_pdf_hashed_once(tmp_path: Path, registry: Path) -> None:
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "a.pdf").write_bytes(FIRST)
    (nested / "b.pdf").write_bytes(SECOND)
    (tmp_path / "unrelated.pdf").write_bytes(b"other")
    parsed = load_visual_registry_data(json.loads(registry.read_text(encoding="utf-8")))
    with patch("hashlib.file_digest", wraps=hashlib.file_digest) as digest:
        results = check_registered_sources([tmp_path, nested], parsed, "development")
    assert digest.call_count == 3
    assert [doc["status"] for doc in results] == ["ok", "ok"]
    assert _run(registry, "--cache-root", tmp_path).returncode == 0


def test_missing_listed_together_in_registry_order(tmp_path: Path, registry: Path) -> None:
    output = tmp_path / "report.json"
    result = _run(registry, "--cache-root", tmp_path, "--json-out", output)
    assert result.returncode == 1
    assert result.stdout.splitlines() == [
        "zeta: missing",
        "alpha: missing",
        "2 documents: ok=0, missing=2, damaged=0",
    ]
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["ready"] is False
    assert report["split"] == "development"
    assert [doc["document_id"] for doc in report["documents"]] == ["zeta", "alpha"]


def test_misnamed_pdf_still_matches_its_actual_document(tmp_path: Path, registry: Path) -> None:
    name = f"{hashlib.sha256(FIRST).hexdigest()}.pdf"
    (tmp_path / name).write_bytes(SECOND)
    parsed = load_visual_registry_data(json.loads(registry.read_text(encoding="utf-8")))
    results = check_registered_sources([tmp_path, tmp_path], parsed, "development")
    assert [doc["status"] for doc in results] == ["damaged", "ok"]
    assert results[0]["damaged_paths"] == [f"root-1/{name}"]


@pytest.mark.parametrize("good_copy", [False, True])
def test_damaged_path_retained_even_with_good_copy(
    tmp_path: Path, registry: Path, good_copy: bool
) -> None:
    cache = tmp_path / "cache"
    other = tmp_path / "other"
    (cache / "nested").mkdir(parents=True)
    other.mkdir()
    digest = hashlib.sha256(HELD_OUT).hexdigest()
    damaged = cache / "nested" / f"{digest}.pdf"
    damaged.write_bytes(b"damaged")
    if good_copy:
        (other / "renamed.pdf").write_bytes(HELD_OUT)
    output = tmp_path / "report.json"
    result = _run(
        registry,
        "--cache-root",
        cache,
        "--cache-root",
        other,
        "--split",
        "calibration",
        "--json-out",
        output,
    )
    assert result.returncode == (0 if good_copy else 1)
    assert damaged.read_bytes() == b"damaged"
    assert f"root-1/nested/{digest}.pdf" in result.stdout
    parsed = load_visual_registry_data(json.loads(registry.read_text(encoding="utf-8")))
    assert json.loads(output.read_text(encoding="utf-8")) == {
        "schema_version": "dsvire.source-preflight.v1",
        "registry_sha256": parsed.content_sha256,
        "split": "calibration",
        "ready": good_copy,
        "counts": {"ok": int(good_copy), "missing": 0, "damaged": int(not good_copy)},
        "documents": [
            {
                "document_id": "held-out",
                "content_sha256": digest,
                "status": "ok" if good_copy else "damaged",
                "damaged_paths": [f"root-1/nested/{digest}.pdf"],
            }
        ],
    }


@pytest.mark.parametrize("problem", ["no-root", "missing-root", "empty-split", "invalid-registry"])
def test_bad_input_never_reports_ready(tmp_path: Path, registry: Path, problem: str) -> None:
    output = tmp_path / "report.json"
    args = ["--cache-root", str(tmp_path)]
    if problem == "no-root":
        args = []
    elif problem == "missing-root":
        args.extend(["--cache-root", str(tmp_path / "absent")])
    elif problem == "empty-split":
        args.extend(["--split", "evaluation"])
    else:
        registry.write_text("{}", encoding="utf-8")
    result = _run(registry, *args, "--json-out", output)
    assert result.returncode == 2
    assert "error:" in result.stderr
    assert not result.stdout
    assert not output.exists()


def test_report_cannot_overwrite_cache_pdf(tmp_path: Path, registry: Path) -> None:
    pdf = tmp_path / "cached.pdf"
    pdf.write_bytes(FIRST)
    result = _run(registry, "--cache-root", tmp_path, "--json-out", pdf)
    assert result.returncode == 2
    assert pdf.read_bytes() == FIRST
