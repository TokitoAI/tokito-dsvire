"""Compare the pins of one part between two revisions of its datasheet.

The table is only compared with the table, and the drawing with the drawing. A
source that could be read in one revision only is reported, never skipped.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from html import escape
from pathlib import Path
from typing import Any

from .check_pins import crop_citations, read_document, require_pdf, write_report
from .contradiction import (
    ContradictionInputError,
    PinClaim,
    PinReading,
    Source,
    _cite,
    _is_exposed_pad,
    _same_name,
    compare_readings,
    normalise_number,
)
from .pdf_backend import PdfBackendError, PdfDocument
from .pin_report import render_page, render_part, render_side
from .pipeline import DatasheetIdentity, RetrievalError

REPORT_VERSION = "dsvire.pin-diff-report.v1"

_LABELS: dict[Source, str] = {"table": "Pin table", "pinout": "Pinout drawing"}
_TITLES = {
    "changed": "The pins changed",
    "unchanged": "The pins did not change",
    "not_sure": "Not sure if the pins changed",
}


def _pins(reading: PinReading) -> dict[str, PinClaim]:
    return {normalise_number(claim.number): claim for claim in reading.claims}


def _new_number(name: str, old: dict[str, PinClaim], new: dict[str, PinClaim]) -> str | None:
    """Follow a name to its new pin only when it is unique in both revisions."""
    before = [n for n, claim in old.items() if _same_name(claim.name, name) is not False]
    after = [n for n, claim in new.items() if _same_name(claim.name, name) is not False]
    if len(before) == len(after) == 1 and _same_name(new[after[0]].name, name) is True:
        return after[0]
    return None


def _changes(source: Source, old: PinReading, new: PinReading) -> list[dict[str, Any]]:
    before, after = _pins(old), _pins(new)
    found: list[dict[str, Any]] = []
    for number in sorted(before.keys() | after.keys(), key=lambda item: (len(item), item)):
        a, b = before.get(number), after.get(number)
        change: dict[str, Any] = {
            "number": number,
            "old_name": a and a.name,
            "new_name": b and b.name,
            "old_name_now_on": None,
            "sources": [source],
            "citations": [
                {"revision": revision, **_cite(source, claim)}
                for revision, claim in (("old", a), ("new", b))
                if claim is not None
            ],
        }
        if a is None or b is None:
            present = a or b
            assert present is not None
            change["kind"] = "pin_removed" if b is None else "pin_added"
            # One revision may list the thermal pad while the other only draws it.
            change["verdict"] = "not_sure" if _is_exposed_pad(present) else "changed"
        else:
            same = _same_name(a.name, b.name)
            if same is True:
                continue
            change["kind"] = "pin_renamed" if same is False else "label_changed"
            change["verdict"] = "changed" if same is False else "not_sure"
            moved = _new_number(a.name, before, after) if same is False else None
            change["old_name_now_on"] = moved if moved != number else None
        found.append(change)
    return found


def _merge(changes: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Show a change once when the table and the drawing both made it."""
    merged: list[dict[str, Any]] = []
    for change in changes:
        for known in merged:
            if all(known[k] == change[k] for k in ("number", "kind", "old_name", "new_name")):
                known["sources"] += change["sources"]
                known["citations"] += change["citations"]
                break
        else:
            merged.append(change)
    return sorted(merged, key=lambda item: (len(item["number"]), item["number"]))


def compare_revisions(old: Sequence[PinReading], new: Sequence[PinReading]) -> dict[str, Any]:
    """Return a JSON-ready diff. ``unchanged`` needs a full reading of both revisions."""
    before = {reading.source: reading for reading in old}
    after = {reading.source: reading for reading in new}
    compared: list[str] = []
    changes: list[dict[str, Any]] = []
    notes: list[str] = []
    for source, label in _LABELS.items():
        a, b = before.get(source), after.get(source)
        if a and b and a.complete and b.complete:
            compared.append(source)
            changes += _changes(source, a, b)
        elif (a and a.claims) or (b and b.claims):
            unread = [
                revision
                for revision, reading in (("old", a), ("new", b))
                if not (reading and reading.complete)
            ]
            notes.append(
                f"The {label.lower()} could not be fully read in the {' or the '.join(unread)} "
                "revision, so it was not compared."
            )
    changes = _merge(changes)
    if not compared and not notes:
        notes.append("No pin table or pinout drawing could be read in either revision.")
    unsure = bool(notes) or any(change["verdict"] == "not_sure" for change in changes)
    for change in changes:
        silent = [_LABELS[s].lower() for s in _LABELS if s in compared]
        silent = [s for s in silent if s not in [_LABELS[c].lower() for c in change["sources"]]]
        if silent and change["verdict"] == "changed":
            notes.append(f"Pin {change['number']}: the {silent[0]} does not show the same change.")
    # A revision that disagrees with itself cannot settle what the pin is.
    for revision, readings in (("old", old), ("new", new)):
        report = compare_readings(readings)
        pins = [
            finding["number"] or "count"
            for finding in report["findings"]
            if finding["verdict"] == "contradiction"
        ]
        if pins:
            notes.append(
                f"The {revision} revision disagrees with itself (pin {', '.join(dict.fromkeys(pins))}). "
                "Run check-pins on it."
            )
    changed = any(change["verdict"] == "changed" for change in changes)
    return {
        "schema_version": REPORT_VERSION,
        "verdict": "changed" if changed else "not_sure" if unsure else "unchanged",
        "compared_sources": compared,
        "changes": changes,
        "notes": notes,
    }


def _describe(change: dict[str, Any]) -> str:
    number = change["number"]
    if change["kind"] == "pin_added":
        return f"Pin {number} was added"
    if change["kind"] == "pin_removed":
        return f"Pin {number} was removed"
    text = f"Pin {number}: {change['old_name']} → {change['new_name']}"
    if change["old_name_now_on"]:
        text += f" ({change['old_name']} is now pin {change['old_name_now_on']})"
    return text


def _article(change: dict[str, Any], crops: dict[str, dict[str, str]]) -> str:
    changed = change["verdict"] == "changed"
    rows = ""
    for source in change["sources"]:
        sides = "".join(
            render_side(
                c,
                crops[c["revision"]],
                label=f"{c['revision'].capitalize()} {_LABELS[c['source']].lower()}",
            )
            for c in change["citations"]
            if c["source"] == source
        )
        rows += f'<div class="pair">{sides}</div>'
    return (
        f'<article class="{"conflict" if changed else "uncertain"}"><h2>{escape(_describe(change))}'
        f'<span class="label">{"Changed" if changed else "Unclear"}</span></h2>{rows}</article>'
    )


def render_diff(report: dict[str, Any]) -> str:
    changes = sorted(report["changes"], key=lambda c: c["verdict"] != "changed")
    body = "".join(_article(change, report["crops_png_base64"]) for change in changes)
    notes = list(report["notes"])
    if report["verdict"] == "unchanged":
        read = " and ".join(_LABELS[s].lower() for s in _LABELS if s in report["compared_sources"])
        notes.insert(0, f"Every pin has the same name in both revisions ({read}).")
    notes.append("Only pin numbers and names are compared. Limits and descriptions are not.")
    body += "<aside>" + "".join(f"<p>{escape(note)}</p>" for note in notes) + "</aside>"
    hashes = "".join(
        f"<span>{name} PDF · SHA-256 {escape(report[f'{name.lower()}_sha256'])}</span>"
        for name in ("Old", "New")
    )
    return render_page(
        _TITLES[report["verdict"]],
        render_part(report["identity"]),
        "PIN DIFF",
        body,
        f"<footer>{hashes}</footer>",
    )


def diff_pins(old: bytes, new: bytes, identity: DatasheetIdentity, out: Path) -> dict[str, Any]:
    """Compare two PDFs. Both must name the exact part and package."""
    identity.validate()
    readings: dict[str, list[PinReading]] = {}
    payloads = {"old": old, "new": new}
    for revision, payload in payloads.items():
        try:
            require_pdf(payload)
            with PdfDocument(payload) as document:
                readings[revision] = read_document(document, identity)
        except (PdfBackendError, ContradictionInputError, RetrievalError) as exc:
            raise RetrievalError(f"{revision} PDF: {exc}") from exc
    try:
        report = compare_revisions(readings["old"], readings["new"])
        report["identity"] = {
            "manufacturer": identity.manufacturer,
            "mpn": identity.mpn,
            "package": identity.package,
        }
        crops: dict[str, dict[str, str]] = {}
        for revision, payload in payloads.items():
            report[f"{revision}_sha256"] = hashlib.sha256(payload).hexdigest()
            cited = [
                citation
                for change in report["changes"]
                for citation in change["citations"]
                if citation["revision"] == revision
            ]
            with PdfDocument(payload) as document:
                crops[revision] = crop_citations(document, cited)
        report["crops_png_base64"] = crops
    except (PdfBackendError, ContradictionInputError) as exc:
        raise RetrievalError(str(exc)) from exc
    write_report(out, report, render_diff(report))
    return report
