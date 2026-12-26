"""Compare a KiCad symbol's pins with the pins its datasheet states."""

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
    _cite,
    _is_exposed_pad,
    _same_name,
    normalise_number,
)
from .kicad_symbol import KicadError, KicadPin, KicadSymbol, read_symbol
from .pdf_backend import PdfBackendError, PdfDocument
from .pin_report import render_page, render_part, render_side
from .pipeline import DatasheetIdentity, RetrievalError

REPORT_VERSION = "dsvire.kicad-pin-report.v1"

_LABELS = {"table": "Pin table", "pinout": "Pinout drawing"}
_TITLES = {
    "agree": "The symbol matches the datasheet",
    "contradiction": "The symbol does not match the datasheet",
    "not_sure": "Not sure about this symbol",
}
_UNCONNECTED = {"NC", "N/C", "N.C.", "DNC", "NU"}


def _finding(
    kind: str, verdict: str, number: str, name: str | None, detail: str, cited: list[dict[str, Any]]
) -> dict[str, Any]:
    return {
        "kind": kind,
        "verdict": verdict,
        "number": number,
        "symbol_name": name,
        "detail": detail,
        "citations": cited,
    }


def _check_pin(
    number: str, pin: KicadPin, stated: list[tuple[str, PinClaim]]
) -> dict[str, Any] | None:
    cited = [_cite(source, claim) for source, claim in stated]
    names = " and ".join(dict.fromkeys(claim.name for _, claim in stated))
    if not pin.name:
        detail = f"pin {number}: the symbol gives no name, the datasheet says {names}"
        return _finding("name_missing", "not_sure", number, None, detail, cited)
    same = [_same_name(pin.name, claim.name) for _, claim in stated]
    if all(answer is True for answer in same):
        return None
    detail = f"pin {number}: the symbol says {pin.name}, the datasheet says {names}"
    if False in same and True in same:
        # The datasheet disagrees with itself, so it cannot prove the symbol wrong.
        return _finding("datasheet_disagrees", "not_sure", number, pin.name, detail, cited)
    if all(answer is False for answer in same):
        return _finding("name_mismatch", "contradiction", number, pin.name, detail, cited)
    return _finding("name_unclear", "not_sure", number, pin.name, detail, cited)


def compare_symbol(symbol: KicadSymbol, readings: Sequence[PinReading]) -> dict[str, Any]:
    """Only a complete table or drawing can prove a symbol right or wrong."""
    full = {r.source: r for r in readings if r.source in _LABELS and r.complete}
    stated: dict[str, list[tuple[str, PinClaim]]] = {}
    for source, reading in full.items():
        for claim in reading.claims:
            stated.setdefault(normalise_number(claim.number), []).append((source, claim))
    findings: list[dict[str, Any]] = []
    notes: list[str] = []
    pins: dict[str, KicadPin] = {}
    for pin in symbol.pins:
        try:
            number = normalise_number(pin.number)
        except ContradictionInputError:
            detail = f"pin {pin.number!r} ({pin.name}) has a number that cannot be compared"
            findings.append(
                _finding("number_unclear", "not_sure", pin.number, pin.name, detail, [])
            )
            continue
        if number in pins:
            raise KicadError(f"the symbol has pin {number} more than once")
        pins[number] = pin

    if not full:
        notes.append("No complete pin table or pinout drawing could be read in the datasheet.")
    else:
        # Libraries number the thermal pad after the last lead.
        pad = str(max((int(n) for n in stated if n.isdigit()), default=0) + 1)
        for number in sorted(pins.keys() | stated.keys(), key=lambda item: (len(item), item)):
            symbol_pin, claims = pins.get(number), stated.get(number, [])
            if symbol_pin is None:
                cited = [_cite(source, claim) for source, claim in claims]
                name = claims[0][1].name
                quiet = any(_is_exposed_pad(c) or c.name.upper() in _UNCONNECTED for _, c in claims)
                detail = f"pin {number} ({name}) is in the datasheet but not in the symbol"
                verdict = "not_sure" if quiet else "contradiction"
                findings.append(_finding("pin_missing", verdict, number, None, detail, cited))
            elif not claims:
                name = symbol_pin.name
                thermal = number == pad or _is_exposed_pad(PinClaim(number, name or "PAD", 1))
                detail = f"pin {number} ({name}) is in the symbol but not in the datasheet pins"
                if thermal:
                    detail += ". It may be the thermal pad"
                verdict = "not_sure" if thermal else "contradiction"
                findings.append(_finding("pin_extra", verdict, number, name, detail, []))
            elif (finding := _check_pin(number, symbol_pin, claims)) is not None:
                findings.append(finding)
    verdicts = {finding["verdict"] for finding in findings}
    verdict = (
        "contradiction"
        if "contradiction" in verdicts
        else "not_sure"
        if verdicts or not full
        else "agree"
    )
    return {
        "schema_version": REPORT_VERSION,
        "verdict": verdict,
        "symbol": {"name": symbol.name, "pins": len(symbol.pins)},
        "compared_sources": [source for source in _LABELS if source in full],
        "findings": findings,
        "notes": notes,
    }


def _article(finding: dict[str, Any], crops: dict[str, str]) -> str:
    wrong = finding["verdict"] == "contradiction"
    name = finding["symbol_name"] or ("No name" if finding["kind"] == "name_missing" else "")
    if finding["kind"] == "pin_missing":
        name = "Not in symbol"
    sides = render_side({"name": name or "No name"}, crops, "KiCad symbol", "Your design")
    sides += "".join(render_side(citation, crops) for citation in finding["citations"])
    label = "Mismatch" if wrong else "Unclear"
    return (
        f'<article class="{"conflict" if wrong else "uncertain"}">'
        f'<h2>Pin {escape(finding["number"])}<span class="label">{label}</span></h2>'
        f'<div class="pair">{sides}</div><p class="note">{escape(finding["detail"])}.</p></article>'
    )


def render_kicad(report: dict[str, Any]) -> str:
    findings = sorted(report["findings"], key=lambda f: f["verdict"] != "contradiction")
    body = "".join(_article(finding, report["crops_png_base64"]) for finding in findings)
    read = " and ".join(_LABELS[source].lower() for source in report["compared_sources"])
    notes = list(report["notes"])
    if read:
        notes.append(f"Compared with the datasheet's {read}.")
    notes.append(
        f"Symbol {report['symbol']['name']}, {report['symbol']['pins']} pins. "
        "Only pin numbers and names are checked. Wiring and electrical types are not."
    )
    body += "<aside>" + "".join(f"<p>{escape(note)}</p>" for note in notes) + "</aside>"
    return render_page(
        _TITLES[report["verdict"]],
        render_part(report["identity"]),
        "KICAD CHECK",
        body,
        f"<footer><span>PDF · SHA-256 {escape(report['content_sha256'])}</span>"
        f"<span>KiCad · SHA-256 {escape(report['kicad_sha256'])}</span></footer>",
    )


def check_kicad(
    kicad: bytes, choice: str, pdf: bytes, identity: DatasheetIdentity, out: Path
) -> dict[str, Any]:
    identity.validate()
    symbol = read_symbol(kicad, choice)
    require_pdf(pdf)
    try:
        with PdfDocument(pdf) as document:
            report = compare_symbol(symbol, read_document(document, identity))
            report["identity"] = {
                "manufacturer": identity.manufacturer,
                "mpn": identity.mpn,
                "package": identity.package,
            }
            report["content_sha256"] = hashlib.sha256(pdf).hexdigest()
            report["kicad_sha256"] = hashlib.sha256(kicad).hexdigest()
            report["crops_png_base64"] = crop_citations(
                document, [c for finding in report["findings"] for c in finding["citations"]]
            )
    except (PdfBackendError, ContradictionInputError) as exc:
        raise RetrievalError(str(exc)) from exc
    write_report(out, report, render_kicad(report))
    return report
