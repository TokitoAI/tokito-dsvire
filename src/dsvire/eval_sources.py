"""Exact-source resolution shared by source-free evaluation runners."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from pathlib import Path
from stat import S_ISREG
from typing import Any, Literal, TypedDict

from .eval_download import fetch_hash_pinned_file
from .pipeline import MAX_PDF_BYTES
from .visual_registry import VisualRegistry


class SourceCheck(TypedDict):
    document_id: str
    content_sha256: str
    status: Literal["ok", "damaged", "missing"]
    damaged_paths: list[str]


def check_registered_sources(
    cache_roots: Sequence[Path], registry: VisualRegistry, split: str
) -> list[SourceCheck]:
    """Check all selected documents offline, retaining warnings even for usable sources."""
    documents = [doc for doc in registry.documents if doc.split == split]
    if not documents:
        raise ValueError(f"no registered documents for split {split!r}")
    if not cache_roots:
        raise ValueError("at least one cache root is required")

    damaged: dict[str, dict[Path, str]] = {doc.content_sha256: {} for doc in documents}
    digests: dict[tuple[int, int] | Path, str] = {}
    for index, root in enumerate(cache_roots, start=1):
        if not root.is_dir():
            raise ValueError(f"cache root is not a directory: {root}")
        root = root.resolve()
        for path in root.rglob("*.pdf"):
            stat = path.stat()
            if not S_ISREG(stat.st_mode):
                continue
            # Overlapping roots and links can expose the same bytes under several names.
            key = (stat.st_dev, stat.st_ino) if stat.st_ino else path.resolve()
            if key not in digests:
                with path.open("rb") as source:
                    digests[key] = hashlib.file_digest(source, "sha256").hexdigest()
            if path.stem in damaged and digests[key] != path.stem:
                relative = path.relative_to(root).as_posix()
                damaged[path.stem].setdefault(path, f"root-{index}/{relative}")

    found = set(digests.values())
    results: list[SourceCheck] = []
    for doc in documents:
        digest = doc.content_sha256
        paths = sorted(damaged[digest].values())
        results.append(
            SourceCheck(
                document_id=doc.document_id,
                content_sha256=digest,
                status="ok" if digest in found else "damaged" if paths else "missing",
                damaged_paths=paths,
            )
        )
    return results


def resolve_registered_sources(
    cache_roots: Sequence[Path],
    documents: Sequence[Any],
    download_cache: Path | None,
    offline: bool,
) -> dict[str, Path]:
    """Resolve every document by content hash; URLs never override identity."""
    expected = {document.content_sha256: document.document_id for document in documents}
    found: dict[str, Path] = {}
    for root in cache_roots:
        if not root.is_dir():
            continue
        for path in root.rglob("*.pdf"):
            with path.open("rb") as source:
                digest = hashlib.file_digest(source, "sha256").hexdigest()
            if digest in expected:
                found.setdefault(digest, path)
    for document in documents:
        if document.content_sha256 in found:
            continue
        if download_cache is None:
            raise ValueError(
                f"missing exact registered source {document.document_id}; set --download-cache"
            )
        source_url = getattr(document.source, "url", None)
        if not isinstance(source_url, str) or not source_url:
            raise ValueError(f"{document.document_id}: source URL is invalid")
        found[document.content_sha256] = fetch_hash_pinned_file(
            artifact_id=document.document_id,
            source_url=source_url,
            content_sha256=document.content_sha256,
            expected_bytes=None,
            max_bytes=MAX_PDF_BYTES,
            cache_dir=download_cache,
            suffix=".pdf",
            offline=offline,
        )
    return found
