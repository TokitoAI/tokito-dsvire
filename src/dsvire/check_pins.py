"""Local, text-layer-only pin check. Reading order never pairs a number with a name."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import re
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from PIL import Image

from .contradiction import (
    ContradictionInputError,
    PinClaim,
    PinReading,
    Source,
    compare_readings,
    normalise_number,
    read_pin_sentences,
)
from .pdf_backend import PdfBackendError, PdfDocument, PdfWord
from .pin_layout import PlacedPin, read_drawing, read_table
from .pin_report import render_report
from .pipeline import (
    MAX_PDF_BYTES,
    MAX_TEXT_CHARS_PER_PAGE,
    DatasheetIdentity,
    RetrievalError,
    _contains_exact_mpn,
    _identity_package_candidate,
)
from .symbol_extract import ExtractionError, parse_pin_table

_TABLE = re.compile(
    r"(?:table [\d.-]{1,16} )?(?:(?:pin|terminal) (?:functions?|descriptions?)|pin (?:no\.? )?name(?: .*)?)",
    re.I,
)
_PINOUT = re.compile(
    r"(?:pinout|pin configuration|terminal configuration)(?:[ (:-]+top view\)?)?", re.I
)
_PAIR = re.compile(r"([0-9]{1,4})\s*:\s*([!~/]?[A-Z][A-Z0-9_/#*+~\u2212-]{0,63})")
# Recognize conflicting labels even for families without a lead-count suffix.
_PACKAGE = re.compile(
    r"\b(?:T?SSOP|MSOP|SOIC|[TVW]?QFN|[LT]QFP|[VW]?SON|DFN|DIP|SO-POWERPAD|SOT|TO|BGA)-?([0-9]{1,4})\b",
    re.I,
)
_DRAWING = re.compile(
    r"package (?:drawing|outline)[: ]+(\S+) +([0-9]{1,4})[- ](?:pins?|leads?)", re.I
)
_FAMILY = (
    r"(?:[A-Z]{0,2}SSOP|MSOP|[A-Z]?SOIC|[A-Z]{0,2}QFN|[A-Z]{0,2}QFP|[A-Z]{0,2}SON|DFN|[A-Z]?DIP)"
)
# Case-sensitive on purpose: these forms sit in ordinary sentences.
_LEADS_FAMILY = re.compile(rf"\b([0-9]{{1,4}})[- ](?:[Pp]in|PIN|[Ll]ead|LEAD)s? ({_FAMILY})\b")
_FAMILY_LEADS = re.compile(
    rf"\b({_FAMILY})(?: ?\(([0-9]{{1,4}})\)| \([A-Z]{{1,4}}\) \| ([0-9]{{1,4}})\b)"
)
_TABLE_TITLE = re.compile(
    r"(?:table [\d.-]{1,16} )?(?:pin|terminal) (?:functions?|descriptions?)(?P<more> \(continued\))?",
    re.I,
)
_LAYOUT_TITLE = re.compile(
    r"(?:[\d.]{1,8} )?(?:pinout|(?:pin|terminal) (?:configurations?|assignments?))"
    r"(?: and functions?| diagrams?)?(?:[ (:-]+top view\)?)?",
    re.I,
)
_BULLET = re.compile(r"(?:\d?[\u2022\u25cf\u25aa]|[\u2013\u2014-] )")
_AMBIGUOUS = "Multiple part or package labels prevent a reliable comparison."
_MAX_ROWS = 1024


def _rows(
    lines: list[str], start: int, source: Source, page: int, expected: int | None
) -> PinReading:
    """Read only contiguous rows under a heading. A parsed prefix isn't a full reading."""
    index = start + 1
    if source == "table" and index < len(lines) and lines[index].lower().startswith("pin "):
        index += 1
    rows: list[str] = []
    while index < len(lines) and re.match(r"[0-9]", lines[index]):
        if len(rows) >= _MAX_ROWS or len(lines[index]) > 512:
            return PinReading(source, reason=f"The {source} exceeds the supported row limits.")
        rows.append(lines[index])
        index += 1

    claims: list[PinClaim] = []
    try:
        if source == "table":
            pins = parse_pin_table("\n".join(rows), for_comparison=True)
            if len(pins) != len(rows):
                raise ExtractionError("unreadable row")
            claims = [
                PinClaim(p["number"], p["name"], page, row)
                for p, row in zip(pins, rows, strict=True)
            ]
        else:
            for row in rows:
                pair = _PAIR.fullmatch(row)
                if not pair:
                    raise ExtractionError("ambiguous label")
                claims.append(PinClaim(pair[1], pair[2], page, row))
        numbers = {normalise_number(c.number) for c in claims}
        if not numbers or len(numbers) != len(claims):
            raise ExtractionError("missing or duplicate numbers")
    except (ExtractionError, ContradictionInputError):
        return PinReading(
            source, reason=f"The {source} on page {page} has no unambiguous set of numbered rows."
        )

    complete = (
        expected is not None
        and len(numbers) == expected
        and numbers == {str(n) for n in range(1, expected + 1)}
    )
    if index < len(lines) and re.match(
        r"(?:EP(?:AD)?|PAD|[A-Z]{1,2}\d+|continued)\b", lines[index], re.I
    ):
        complete = False
    return PinReading(
        source,
        tuple(claims),
        complete,
        page=page,
        quote="\n".join(rows) if sum(map(len, rows)) <= 400 else lines[start],
        reason="" if complete else f"Could not establish full {source} coverage on page {page}.",
    )


def _packages(line: str) -> set[str]:
    """Package labels with a lead count, written as one comparable key."""
    found = {p[0].upper().replace("-", "") for p in _PACKAGE.finditer(line)}
    found.update(p[2] + p[1] for p in _LEADS_FAMILY.finditer(line))
    found.update(p[1] + (p[2] or p[3]) for p in _FAMILY_LEADS.finditer(line))
    return found


def _other_part(line: str, identity: DatasheetIdentity) -> bool:
    prefix = identity.manufacturer.casefold() + " "
    if not line.casefold().startswith(prefix) or _contains_exact_mpn(line, identity.mpn):
        return False
    word = line[len(prefix) :].split(" ")[0]
    return bool(re.search(r"\d", word) and re.search(r"[A-Za-z]", word))


def _placed(
    source: Source, pins: list[tuple[int, PlacedPin]] | None, reason: str
) -> PinReading | None:
    if not pins:
        return PinReading(source, reason=reason)
    claims = tuple(PinClaim(str(p.number), p.name, page, p.quote, p.box) for page, p in pins)
    return PinReading(source, claims, complete=True, page=pins[0][0])


def _read_positions(
    source: Source,
    pages: list[tuple[int, list[PdfWord], float, bool]],
    expected: int,
) -> PinReading | None:
    """Use word positions. Several candidate sections are never merged or ranked."""
    if source == "pinout":
        drawings = [(page, read_drawing(words, expected)) for page, words, _, _ in pages]
        readable = [(page, pins) for page, pins in drawings if pins]
        if len(readable) != 1:
            return None
        page, pins = readable[0]
        return _placed(source, [(page, pin) for pin in pins], "")
    starts = [item for item in pages if not item[3]]
    if len(starts) != 1:
        return None
    rows = read_table([(page, words, bottom) for page, words, bottom, _ in pages], expected)
    return _placed(source, rows, "") if rows else None


def read_document(document: PdfDocument, identity: DatasheetIdentity) -> list[PinReading]:
    """Check the exact part and package first, then read each source on its own."""
    _identity_package_candidate(document, identity)
    requested = _packages(identity.package) or {identity.package.upper().replace("-", "")}
    size = re.search(r"(\d{1,4})$", next(iter(requested)))
    expected = (
        int(size[1])
        if size
        and _packages(identity.package)
        and not identity.package.upper().startswith(("SOT", "TO", "BGA"))
        else None
    )
    labelled: dict[int, set[str]] = {}
    foreign: set[int] = set()
    tables: list[tuple[int, list[PdfWord], float, bool]] = []
    drawings: list[tuple[int, list[PdfWord], float, bool]] = []
    readings: dict[Source, PinReading] = {}
    prose: list[tuple[int, str]] = []
    total = 0
    for page in range(1, document.page_count + 1):
        with document.load_page(page - 1) as sheet:
            raw = sheet.text()
        total += len(raw)
        if len(raw) > MAX_TEXT_CHARS_PER_PAGE or total > 8_000_000:
            raise RetrievalError("PDF text exceeds pin check safety limit")
        lines = [" ".join(line.split()) for line in raw.splitlines() if line.strip()]
        # A page that names another variant cannot be assigned to this part.
        labelled[page] = set().union(*(_packages(line) for line in lines))
        if labelled[page] - requested or any(_other_part(line, identity) for line in lines):
            foreign.add(page)
            continue
        if expected is not None:
            _collect_layouts(document, page, lines, tables, drawings)
        paragraph: list[str] = []
        pair_count = sum(bool(_PAIR.fullmatch(line)) for line in lines)
        for index, line in enumerate(lines):
            source: Source
            # Keep wrapped qualifiers with their sentence. Stop at structured
            # rows so their descriptions do not become independent claims.
            if _BULLET.match(line) and paragraph:
                prose.append((page, " ".join(paragraph)))
                paragraph.clear()
            if not re.match(r"^(?:\d|EP\b|PAD\b)", line) and not (
                _TABLE.fullmatch(line)
                or _PINOUT.fullmatch(line)
                or _DRAWING.fullmatch(line)
                or _PACKAGE.search(line)
            ):
                paragraph.append(line)
            elif paragraph:
                prose.append((page, " ".join(paragraph)))
                paragraph.clear()
            if _TABLE.fullmatch(line):
                if index and _TABLE.fullmatch(lines[index - 1]):
                    continue
                source = "table"
                reading = _rows(lines, index, source, page, expected)
            elif _PINOUT.fullmatch(line):
                source = "pinout"
                reading = _rows(lines, index, source, page, expected)
                if reading.claims and pair_count != len(reading.claims):
                    reading = PinReading(
                        source,
                        reason=f"Separate groups of pinout labels on page {page} may refer to different packages.",
                    )
            elif (
                (drawing := _DRAWING.fullmatch(line))
                and drawing[1].upper() == identity.package.upper()
                and int(drawing[2])
            ):
                source = "package"
                reading = PinReading(source, pin_count=int(drawing[2]), page=page, quote=line)
            else:
                continue
            if source in readings:
                reading = PinReading(
                    source, reason=f"Multiple {source} sections could refer to different variants."
                )
            readings[source] = reading
        if paragraph:
            prose.append((page, " ".join(paragraph)))

    if foreign:
        # With several variants, a section must name the requested package, and a
        # sentence elsewhere has no variant that could be established.
        prose.clear()
        for source in list(readings):
            page_read = readings[source].page
            if page_read is None or not labelled[page_read] & requested:
                readings[source] = PinReading(source, reason=_AMBIGUOUS)
        tables = [t for t in tables if labelled[t[0]] & requested]
        drawings = [d for d in drawings if labelled[d[0]] & requested]
        readings.setdefault("pinout", PinReading("pinout", reason=_AMBIGUOUS))
    if expected is not None:
        layouts: tuple[tuple[Source, list[tuple[int, list[PdfWord], float, bool]]], ...] = (
            ("table", tables),
            ("pinout", drawings),
        )
        for source, pages in layouts:
            if source in readings and readings[source].claims:
                continue
            placed = _read_positions(source, pages, expected)
            if placed is not None:
                readings[source] = placed

    names = {claim.name for reading in readings.values() for claim in reading.claims}
    claims: list[PinClaim] = []
    for page, text in prose:
        if "pin" not in text.lower():
            continue
        claims.extend(read_pin_sentences(text, page, names))
        if len(claims) > _MAX_ROWS:
            raise RetrievalError("too many prose claims for a pin report")
    readings["text"] = PinReading("text", tuple(claims))
    sources: tuple[Source, ...] = ("table", "pinout", "package", "text")
    return [readings.get(s, PinReading(s)) for s in sources]


def _collect_layouts(
    document: PdfDocument,
    page: int,
    lines: list[str],
    tables: list[tuple[int, list[PdfWord], float, bool]],
    drawings: list[tuple[int, list[PdfWord], float, bool]],
) -> None:
    """Load positions only for pages whose own title announces a table or a drawing."""
    titles = [match for line in lines if (match := _TABLE_TITLE.fullmatch(line))]
    drawing = any(_LAYOUT_TITLE.fullmatch(line) for line in lines) and not any(
        "bottom view" in line.lower() for line in lines
    )
    if (not titles and not drawing) or len(tables) + len(drawings) >= 64:
        return
    with document.load_page(page - 1) as sheet:
        words = sheet.words()
    if drawing:
        drawings.append((page, words, 0.0, False))
    for title in titles:
        bottoms = {word.bbox[3] for word in words if word.line == title[0]}
        tables.append((page, words, max(bottoms, default=0.0), bool(title["more"])))


def crop_citations(document: PdfDocument, cited: Iterable[dict[str, Any]]) -> dict[str, str]:
    """Render exact, unique lines only. Keep arbitrary PDF bytes out of markup."""
    wanted: dict[int, dict[tuple[str, tuple[float, ...]], list[dict[str, Any]]]] = {}
    for citation in cited:
        if citation["page"] and citation["quote"]:
            key = (citation["quote"], tuple(citation.get("bbox", ())))
            wanted.setdefault(citation["page"], {}).setdefault(key, []).append(citation)
    crops: dict[str, str] = {}
    budget = 8_000_000
    for number, quotes in list(wanted.items())[:32]:
        with document.load_page(number - 1) as page:
            width, height = page.rect.width, page.rect.height
            if not (0 < width <= 2000 and 0 < height <= 2000 and width * height <= 2_000_000):
                continue
            blocks: dict[str, list[tuple[float, float, float, float]]] = defaultdict(list)
            for block in page.blocks():
                blocks[" ".join(block.text.split())].append(block.bbox)
            # Block coordinates are top-left display points. Rasterize once at
            # two pixels per point, then crop in the same coordinate system.
            raster = page.render_png((0, 0, width, height), dpi=144)
        with Image.open(io.BytesIO(raster)) as image:
            for (quote, placed), citations in quotes.items():
                if placed:
                    x, y, right, bottom = placed
                    x, y, right, bottom = (
                        max(0, x),
                        max(0, y),
                        min(width, right),
                        min(height, bottom),
                    )
                elif len(blocks[quote]) == 1:
                    x, y, right, bottom = blocks[quote][0]
                else:
                    continue
                tallest = 220 if placed else 70
                if not (
                    0 <= x < right <= width and 0 <= y < bottom <= height and bottom - y <= tallest
                ):
                    continue
                box = (
                    max(0, 2 * x - 8),
                    max(0, 2 * y - 5),
                    min(image.width, 2 * right + 8),
                    min(image.height, 2 * bottom + 5),
                )
                output = io.BytesIO()
                with image.crop(box) as crop:
                    if crop.getcolors(maxcolors=1):
                        continue
                    crop.save(output, format="PNG")
                encoded = base64.b64encode(output.getvalue()).decode("ascii")
                budget -= len(encoded) * len(citations)
                if budget < 0:
                    return crops
                name = f"crop-{len(crops)}"
                crops[name] = encoded
                for citation in citations:
                    citation["crop"] = name
    return crops


def require_pdf(payload: bytes) -> None:
    if not 8 <= len(payload) <= MAX_PDF_BYTES or not payload.startswith(b"%PDF-"):
        raise RetrievalError("invalid PDF header or size")


def write_report(out: Path, report: dict[str, Any], html: str) -> None:
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (out / "report.html").write_text(html, encoding="utf-8")


def check_pins(payload: bytes, identity: DatasheetIdentity, out: Path) -> dict[str, Any]:
    identity.validate()
    require_pdf(payload)
    try:
        with PdfDocument(payload) as document:
            readings = read_document(document, identity)
            report = compare_readings(readings)
            report["identity"] = {
                "manufacturer": identity.manufacturer,
                "mpn": identity.mpn,
                "package": identity.package,
            }
            report["content_sha256"] = hashlib.sha256(payload).hexdigest()
            report["readings"] = {
                r.source: {
                    "claims": len(r.claims),
                    "complete": r.complete,
                    "pin_count": r.pin_count,
                    "reason": r.reason,
                }
                for r in readings
            }
            report["crops_png_base64"] = crop_citations(
                document, [c for finding in report["findings"] for c in finding["citations"]]
            )
    except (PdfBackendError, ContradictionInputError) as exc:
        raise RetrievalError(str(exc)) from exc
    write_report(out, report, render_report(report))
    return report
