"""Compare pin numbers and names across two independently identified parts."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from html import escape
from pathlib import Path
from typing import Any

from .check_pins import crop_citations, read_document, require_pdf, write_report
from .contradiction import ContradictionInputError, PinReading, _cite, compare_readings
from .pdf_backend import PdfBackendError, PdfDocument
from .pin_diff import _LABELS, _changes, _merge, _new_number, _pins
from .pin_report import render_page, render_part, render_side
from .pipeline import DatasheetIdentity, RetrievalError

REPORT_VERSION = "dsvire.replacement-report.v1"
_TITLES = {
    "pins_match": "The pin numbers and names match",
    "pins_differ": "The pins differ",
    "not_sure": "Not sure whether the pins match",
}
_LIMITS = (
    "Voltage and current limits, pin functions, footprint dimensions and behaviour "
    "were not compared."
)


def _source_changes(a: PinReading, b: PinReading) -> list[dict[str, Any]]:
    changes = _changes(a.source, a, b)
    before, after = _pins(a), _pins(b)
    for change in changes:
        for citation in change["citations"]:
            citation["side"] = "original" if citation.pop("revision") == "old" else "candidate"
        if change["kind"] not in ("pin_added", "pin_removed"):
            continue
        # No row exists for the missing assignment. Cite the end of the
        # complete numbered list on that side as context only.
        added = change["kind"] == "pin_added"
        pins = before if added else after
        last = max(pins, key=lambda n: (len(n), n))
        context = _cite(a.source, pins[last])
        context.update(side="original" if added else "candidate", context=True)
        change["citations"].insert(0 if added else 1, context)
        if not added and change["verdict"] == "changed":
            change["old_name_now_on"] = _new_number(change["old_name"], before, after)
    return changes


def compare_parts(
    original: Sequence[PinReading],
    candidate: Sequence[PinReading],
    original_package: str,
    candidate_package: str,
) -> dict[str, Any]:
    """A complete pair can prove a difference. A match needs two consistent sheets."""
    notes: list[str] = []
    for side, readings in (("original", original), ("candidate", candidate)):
        check = compare_readings(readings)
        if check["verdict"] == "contradiction":
            notes.append(f"The {side} datasheet disagrees with itself. Run check-pins on it.")
        for finding in check["findings"]:
            notes.append(f"{side.capitalize()} · {finding['detail']}")
    if original_package != candidate_package:
        notes.append("The original and candidate package names differ.")

    left = {r.source: r for r in original}
    right = {r.source: r for r in candidate}
    compared: list[str] = []
    changes: list[dict[str, Any]] = []
    destinations: dict[str, set[str | None]] = {}
    for source in _LABELS:
        a, b = left.get(source), right.get(source)
        if not (a and b and a.complete and b.complete):
            continue
        compared.append(source)
        for change in _source_changes(a, b):
            destinations.setdefault(change["number"], set()).add(change.pop("old_name_now_on"))
            changes.append(change)

    differences = _merge(changes)
    for item in differences:
        # A second source can put the signal elsewhere or repeat the name.
        pins = destinations[item["number"]]
        unique = len(pins) == 1 and item["sources"] == compared
        item["original_name_now_on"] = next(iter(pins)) if unique else None
        item["original_name"] = item.pop("old_name")
        item["candidate_name"] = item.pop("new_name")
        item["verdict"] = "pins_differ" if item["verdict"] == "changed" else "not_sure"

    if any(item["verdict"] == "pins_differ" for item in differences):
        verdict = "pins_differ"
    elif notes or differences:
        verdict = "not_sure"
    else:
        verdict = "pins_match"
        notes.append("Both pin tables and both pinout drawings agree on every numbered pin.")
    if any(
        item["kind"] in ("pin_added", "pin_removed") and item["verdict"] == "not_sure"
        for item in differences
    ):
        notes.append("A thermal pad number appears on only one part. Check both package drawings.")
    if any(item["kind"] in ("pin_renamed", "label_changed") for item in differences):
        notes.append(
            "Different names can mean the same function. A person must check each name difference."
        )
    return {
        "schema_version": REPORT_VERSION,
        "verdict": verdict,
        "compared_sources": compared,
        "changes": differences,
        "notes": [*notes, _LIMITS],
    }


def _article(change: dict[str, Any], crops: dict[str, dict[str, str]]) -> str:
    original = change["original_name"] or "not listed"
    candidate = change["candidate_name"] or "not listed"
    heading = f"Pin {change['number']} · {original} → {candidate}"
    if moved := change["original_name_now_on"]:
        heading += f" ({original} is on candidate pin {moved})"
    rows = ""
    for source in change["sources"]:
        sides = ""
        for citation in change["citations"]:
            if citation["source"] != source:
                continue
            side = citation["side"]
            label = f"{side.capitalize()} {_LABELS[source].lower()}"
            if citation.get("context"):
                label += f" · context only, pin {citation['number']}"
                citation = {**citation, "name": f"Pin {change['number']} not listed"}
            sides += render_side(citation, crops[side], label=label)
        rows += f'<div class="pair">{sides}</div>'
    different = change["verdict"] == "pins_differ"
    return (
        f'<article class="{"conflict" if different else "uncertain"}"><h2>{escape(heading)}'
        f'<span class="label">{"Different" if different else "Unclear"}</span></h2>{rows}</article>'
    )


def render_replacement(report: dict[str, Any]) -> str:
    parts = " → ".join(
        f"{side.capitalize()} · {render_part(report[side])}" for side in ("original", "candidate")
    )
    notes = "".join(f"<p>{escape(note)}</p>" for note in report["notes"])
    body = "".join(_article(change, report["crops_png_base64"]) for change in report["changes"])
    hashes = "".join(
        f"<span>{side.capitalize()} PDF · SHA-256 {escape(report[f'{side}_sha256'])}</span>"
        for side in ("original", "candidate")
    )
    return render_page(
        _TITLES[report["verdict"]],
        parts,
        "REPLACEMENT CHECK",
        f"<aside>{notes}</aside>{body}",
        f"<footer>{hashes}</footer>",
    )


def check_replacement(
    original: bytes,
    candidate: bytes,
    original_identity: DatasheetIdentity,
    candidate_identity: DatasheetIdentity,
    out: Path,
) -> dict[str, Any]:
    parts = {
        "original": (original, original_identity),
        "candidate": (candidate, candidate_identity),
    }
    readings: dict[str, list[PinReading]] = {}
    for side, (payload, identity) in parts.items():
        try:
            identity.validate()
            require_pdf(payload)
            with PdfDocument(payload) as document:
                readings[side] = read_document(document, identity)
        except (PdfBackendError, ContradictionInputError, RetrievalError) as exc:
            raise RetrievalError(f"{side} PDF: {exc}") from exc
    try:
        report = compare_parts(
            readings["original"],
            readings["candidate"],
            original_identity.package,
            candidate_identity.package,
        )
        crops: dict[str, dict[str, str]] = {}
        for side, (payload, identity) in parts.items():
            report[side] = {
                "manufacturer": identity.manufacturer,
                "mpn": identity.mpn,
                "package": identity.package,
            }
            report[f"{side}_sha256"] = hashlib.sha256(payload).hexdigest()
            cited = [
                c for change in report["changes"] for c in change["citations"] if c["side"] == side
            ]
            with PdfDocument(payload) as document:
                crops[side] = crop_citations(document, cited)
        report["crops_png_base64"] = crops
    except (PdfBackendError, ContradictionInputError) as exc:
        raise RetrievalError(str(exc)) from exc
    write_report(out, report, render_replacement(report))
    return report
