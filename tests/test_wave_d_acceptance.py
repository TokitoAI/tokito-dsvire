from __future__ import annotations

import base64
import hashlib
import hmac
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import verify  # noqa: E402
import wave_d_acceptance as wave_d  # noqa: E402


def _decode(segment: str) -> dict[str, object]:
    padded = segment + "=" * (-len(segment) % 4)
    return json.loads(base64.urlsafe_b64decode(padded))


def test_acceptance_jwt_matches_tokito_api_hs256_contract() -> None:
    token = wave_d.issue_acceptance_jwt("fixture-secret", 1000)
    header, payload, signature = token.split(".")
    assert _decode(header) == {"alg": "HS256", "typ": "JWT"}
    assert _decode(payload) == {
        "sub": "wave-d-acceptance@tokito.dev",
        "plan": "internal",
        "iat": 1000,
        "exp": 1900,
    }
    expected = hmac.new(
        b"fixture-secret", f"{header}.{payload}".encode("ascii"), hashlib.sha256
    ).digest()
    padded = signature + "=" * (-len(signature) % 4)
    assert base64.urlsafe_b64decode(padded) == expected


def test_seeded_fixture_is_explicit_egvv_and_eight_pin() -> None:
    evidence = json.loads(
        (REPO_ROOT / "fixtures" / "acceptance" / "tps5430ddar.egvv.json").read_text()
    )
    spec = json.loads((REPO_ROOT / "fixtures" / "acceptance" / "tps5430ddar.spec.json").read_text())
    assert len(spec["pins"]) == 8
    assert {region["verification"]["method"] for region in evidence["regions"]} == {
        "evidence_gated_visual"
    }
    assert {region["verification"]["score_semantics"] for region in evidence["regions"]} == {
        "calibrated_probability"
    }


def _sample_provenance() -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    bundle = {
        "datasheet": {"content_sha256": "a" * 64},
        "regions": [{"region_id": "r_pinout_01"}, {"region_id": "r_pin_table_01"}],
    }
    spec = {"mpn": "TPS5430DDAR", "package": "SO-PowerPAD-8"}
    provenance = {
        "revision_id": f"gen_sha256_{'b' * 64}",
        "part_id": {
            "manufacturer_norm": "texas instruments",
            "mpn": "TPS5430DDAR",
            "package": "SO-PowerPAD-8",
        },
        "library_id": {"lib": "generated:texas-instruments", "name": "TPS5430DDAR"},
        "evidence": {
            "datasheet_id": "ti-slvs632l",
            "content_sha256": "a" * 64,
            "region_ids": ["r_pinout_01", "r_pin_table_01"],
        },
        "pipeline": {
            "extractor_version": "tokito-api.symbol-extractor@0.4.2",
            "compiler_version": "tokito-catalog.compiler@0.1.0",
            "layout_policy_version": "layout@0.1.1",
        },
        "status": "published",
        "published_at": "2026-12-07T05:00:00Z",
        "content_hash": f"sha256:{'b' * 64}",
        "withdrawn": None,
        "superseded_by": None,
    }
    return provenance, bundle, spec


def test_provenance_schema_accepts_mcp_v021_public_allowlist() -> None:
    provenance, bundle, spec = _sample_provenance()
    findings = verify.verify_provenance(provenance, bundle, spec)
    assert all(f.outcome is verify.Outcome.PASS for f in findings), findings

    provenance["withdrawn"] = {"at": "2026-12-08T10:00:00Z"}
    provenance["superseded_by"] = f"gen_sha256_{'c' * 64}"
    findings = verify.verify_provenance(provenance, bundle, spec)
    assert all(f.outcome is verify.Outcome.PASS for f in findings), findings


def test_provenance_schema_accepts_full_api_record_and_rejects_leaked_fields() -> None:
    provenance, bundle, spec = _sample_provenance()
    pipeline = dict(provenance["pipeline"])  # type: ignore[arg-type]
    pipeline.update(
        {
            "extractor_model": "claude-sonnet-5",
            "dsvire_index_version": "dsvire@0.6.3",
            "dsvire_model_ids": ["colqwen2-v1.0-hf"],
        }
    )
    provenance["pipeline"] = pipeline
    findings = verify.verify_provenance(provenance, bundle, spec)
    assert all(f.outcome is verify.Outcome.PASS for f in findings), findings

    leaked = dict(provenance)
    leaked["withdrawn"] = {"at": "2026-12-08T10:00:00Z", "actor": "admin-id", "reason": "bad"}
    findings = verify.verify_provenance(leaked, bundle, spec)
    assert findings[0].outcome is verify.Outcome.FAIL


def test_prepare_acceptance_source_manifest_creates_pinned_git_checkout(tmp_path: Path) -> None:
    fixture = REPO_ROOT / "fixtures" / "acceptance" / "catalog"
    manifest_path, checkouts_dir = wave_d.prepare_acceptance_source_manifest(fixture, tmp_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    source = manifest["sources"][0]
    assert len(source["commit"]) == 40
    assert (checkouts_dir / source["id"] / ".git").is_dir()
    assert source["license"].startswith("CC-BY-SA-4.0 WITH ")
    assert source["license_exception"]
