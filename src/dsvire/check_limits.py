"""Compare recommended operating conditions with the absolute maximum ratings.

Only voltages of the same pin and the junction temperature are compared. A row
counts only when its label is plain: a condition, a footnote mark or a second
reference pin can change what a number means.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from html import escape
from pathlib import Path
from typing import Any

from .check_pins import crop_citations, require_pdf, write_report
from .pdf_backend import PdfBackendError, PdfDocument, PdfWord
from .pin_layout import _centre, _glyph, _union
from .pin_report import render_page, render_part, render_side
from .pipeline import (
    MAX_TEXT_CHARS_PER_PAGE,
    DatasheetIdentity,
    RetrievalError,
    _identity_package_candidate,
)

REPORT_VERSION = "dsvire.limit-report.v1"

_KINDS = {"absolute": "Absolute maximum", "recommended": "Recommended"}
_TITLE = re.compile(
    r"(?P<section>\d+(?:\.\d+)*\.? )?"
    r"(?:(?P<absolute>absolute maximum ratings)|(?P<recommended>recommended operating conditions))"
    r"(?: ?\(\d\))*(?: ?\(continued\))?",
    re.I,
)
_NUMBER = re.compile(r"[+\u2013\u2212-]?\d{1,4}(?:\.\d{1,4})?")
_NAME = re.compile(r"[A-Z][A-Z0-9_]*[A-Z0-9+\u2013\u2212-]")
_END = re.compile(r"\d+(?:\.\d+)+|\(\d\)|[A-Z]\d*\.")
_VOLTS = {"V": Decimal(1), "mV": Decimal("0.001")}
_CELSIUS = {"\u00b0C", "\u00baC", "\u2103"}
_COLUMNS = {"MIN": "min", "NOM": "nom", "TYP": "nom", "MAX": "max"}
# Words that do not change which voltage is meant. Anything else might.
_PLAIN = {
    "and",
    "at",
    "current",
    "high-level",
    "input",
    "level",
    "low-level",
    "on",
    "operating",
    "output",
    "pin",
    "pins",
    "positive",
    "pull-up",
    "range",
    "sink",
    "source",
    "supply",
    "terminal",
    "the",
    "used",
    "v",
    "voltage",
    "voltages",
}
# Capitals that are not pin names.
_NOT_NAMES = {"AC", "DC", "ESD", "IC", "TO"}
_JUNCTION = {"junction", "operating", "range", "temperature", "tj", "virtual"}


@dataclass(frozen=True)
class Limit:
    """One understood row. Values are in volts or degrees Celsius."""

    names: tuple[str, ...]
    unit: str
    values: dict[str, Decimal]
    page: int
    quote: str
    box: tuple[float, float, float, float]

    def text(self) -> str:
        low, high = self.values.get("min"), self.values.get("max")
        if low is not None and high is not None:
            return f"{low} to {high} {self.unit}"
        return ", ".join(f"{key} {value} {self.unit}" for key, value in self.values.items())


@dataclass(frozen=True)
class LimitTable:
    kind: str
    limits: tuple[Limit, ...] = ()
    skipped: tuple[str, ...] = ()
    other: int = 0
    reason: str = ""


@dataclass
class _Row:
    y: float
    cells: list[PdfWord]
    text: list[PdfWord]
    unit: str = ""


def _lines(words: Sequence[PdfWord], slack: float = 3.0) -> list[list[PdfWord]]:
    lines: list[list[PdfWord]] = []
    for word in sorted(words, key=lambda w: _centre(w)[1]):
        if lines and _centre(word)[1] - _centre(lines[-1][0])[1] <= slack:
            lines[-1].append(word)
        else:
            lines.append([word])
    return [sorted(line, key=lambda w: w.bbox[0]) for line in lines]


def _middle(words: Sequence[PdfWord]) -> float:
    return sum(_centre(w)[1] for w in words) / len(words)


def _chunks(line: Sequence[PdfWord]) -> list[list[PdfWord]]:
    """Split one line of text into table cells at wide gaps."""
    chunks: list[list[PdfWord]] = []
    for word in line:
        if chunks and word.bbox[0] - chunks[-1][-1].bbox[2] <= max(6.0, 0.9 * _glyph(word)):
            chunks[-1].append(word)
        else:
            chunks.append([word])
    return chunks


def _names(chunk: Sequence[PdfWord]) -> list[str] | None:
    """Pin names in a cell, or None when the cell says more than names and plain words."""
    names: list[str] = []
    for token in re.split(r"[\s,]+", " ".join(w.text for w in chunk)):
        if not token or token.lower() in _PLAIN:
            continue
        if not _NAME.fullmatch(token) or token in _NOT_NAMES:
            return None
        names.append(token)
    return names


def _header(words: Sequence[PdfWord], top: float) -> dict[str, PdfWord] | None:
    area = [w for w in words if top < w.bbox[1] <= top + 60]
    for line in _lines(area):
        found: dict[str, PdfWord] = {}
        for word in line:
            key = _COLUMNS.get(word.text.upper(), "unit" if word.text.upper() == "UNIT" else "")
            if key and key in found:
                return None
            if key:
                found[key] = word
        if {"min", "max", "unit"} <= found.keys():
            ordered = [found[k].bbox[0] for k in ("min", "nom", "max", "unit") if k in found]
            return found if ordered == sorted(ordered) else None
    return None


def _merged_units(rows: list[_Row], units: list[tuple[float, str]]) -> None:
    """Give a unit to its own row, or to the one group of rows it is centred on."""
    free = []
    for y, unit in units:
        own = [row for row in rows if abs(row.y - y) <= 3]
        if own:
            own[0].unit = unit
        else:
            free.append((y, unit))
    known = [(row.y, row.unit) for row in rows if row.unit] + free
    groups: dict[int, list[tuple[int, int, str]]] = {}
    for y, unit in known:
        for first in range(len(rows)):
            for last in range(first + 1, len(rows)):
                span = rows[first : last + 1]
                centred = abs((span[0].y + span[-1].y) / 2 - y) <= 3
                if centred and all(not r.unit or abs(r.y - y) <= 3 for r in span):
                    for index in range(first, last + 1):
                        groups.setdefault(index, []).append((first, last, unit))
    for index, row in enumerate(rows):
        if not row.unit and len({unit for _, _, unit in groups.get(index, [])}) == 1:
            row.unit = groups[index][0][2]


def _rows(words: Sequence[PdfWord], header: dict[str, PdfWord]) -> list[_Row] | None:
    bottom = max(w.bbox[3] for w in header.values())
    left = header["min"].bbox[0] - 14
    unit_left = header["unit"].bbox[0] - 8
    body: list[PdfWord] = []
    last = bottom
    ended = False
    for line in _lines([w for w in words if _centre(w)[1] > bottom]):
        if _END.fullmatch(line[0].text):
            break
        ended = ended or min(w.bbox[1] for w in line) > last + 20
        if ended:
            # Below a wide gap is the page footer, unless a unit shows more rows.
            if any(w.text in _VOLTS and w.bbox[0] >= unit_left for w in line):
                return None
            continue
        body += line
        last = max(w.bbox[3] for w in line)
    cells = [w for w in body if left <= w.bbox[0] < unit_left]
    text = [w for w in body if w.bbox[0] < left]
    if any(w.bbox[2] > left + 6 for w in text):
        return None
    groups: list[list[PdfWord]] = []
    for line in _lines(cells):
        words_only = not any(_NUMBER.fullmatch(w.text) for w in line)
        wrapped = groups and line[0].bbox[1] - groups[-1][-1].bbox[3] < 0.8 * _glyph(line[0])
        if wrapped and words_only and not any(_NUMBER.fullmatch(w.text) for w in groups[-1]):
            groups[-1] += line
        else:
            groups.append(line)
    rows = [_Row(_middle(group), group, []) for group in groups]
    if not rows:
        return None
    units = [w for w in body if w.bbox[0] >= unit_left]
    _merged_units(rows, [(_middle(u), " ".join(w.text for w in u)) for u in _lines(units)])
    for line in _lines(text):
        y = _middle(line)
        nearest = min(rows, key=lambda row: abs(row.y - y))
        nearest.text += line
    return rows


def _row_names(row: _Row) -> tuple[list[str] | None, bool]:
    """Return the pins of a row and whether the row has a label of its own."""
    cells = [chunk for line in _lines(row.text) for chunk in _chunks(line)]
    read = [(chunk, _names(chunk)) for chunk in cells]
    if any(names is None for _, names in read):
        return None, True
    named = [(chunk, names) for chunk, names in read if names]
    if not named:
        return [], bool(cells)
    column = max(chunk[0].bbox[0] for chunk, _ in named)
    pins = [(chunk, names) for chunk, names in named if chunk[0].bbox[0] >= column - 3]
    symbols = [names for chunk, names in named if chunk[0].bbox[0] < column - 3]
    # A single symbol such as VI may stand before the pin column. A list may not.
    if any(len(names) != 1 for names in symbols):
        return None, True
    # A cell is centred on its value. If not, the names may belong to another row.
    heights = [_middle(chunk) for chunk, _ in pins]
    if abs((min(heights) + max(heights)) / 2 - row.y) > 4:
        return None, True
    return [name for _, names in pins for name in names], len(cells) > len(pins)


def _values(row: _Row, header: dict[str, PdfWord]) -> dict[str, Decimal] | None:
    values: dict[str, Decimal] = {}
    for word in row.cells:
        x0, _, x1, _ = word.bbox
        columns = [
            key
            for key, title in header.items()
            if key != "unit" and x1 >= title.bbox[0] - 1 and x0 <= title.bbox[2] + 1
        ]
        if len(columns) != 1 or columns[0] in values or not _NUMBER.fullmatch(word.text):
            return None
        values[columns[0]] = Decimal(re.sub("[\u2013\u2212]", "-", word.text))
    ordered = [values[key] for key in ("min", "nom", "max") if key in values]
    return values if ordered == sorted(ordered) else None


def _read_table(
    kind: str, page: int, words: Sequence[PdfWord], header: dict[str, PdfWord]
) -> LimitTable:
    rows = _rows(words, header)
    if rows is None:
        return LimitTable(kind, reason=f"The table on page {page} has an unclear layout.")
    read = [_row_names(row) for row in rows]
    limits: list[Limit] = []
    skipped: list[str] = []
    other = 0
    for index, (row, (names, labelled)) in enumerate(zip(rows, read, strict=True)):
        every = [w for line in _lines(row.text) for w in line] + row.cells
        quote = " ".join([*(w.text for w in every), row.unit]).strip()[:300]
        tokens = {t.lower() for w in row.text for t in re.split(r"[\s,]+", w.text) if t}
        if row.unit in _CELSIUS:
            if "junction" not in tokens:
                other += 1
                continue
            names = ["TJ"] if tokens <= _JUNCTION else None
        elif row.unit not in _VOLTS and row.unit:
            other += 1
            continue
        elif names and not labelled:
            # A merged label belongs to several rows. Both neighbours must be plain.
            above = next((read[i][0] for i in range(index - 1, -1, -1) if read[i][1]), [])
            below = next((read[i][0] for i in range(index + 1, len(rows)) if read[i][1]), [])
            if above is None or below is None:
                names = None
        values = _values(row, header)
        if not names or not values or not row.unit:
            skipped.append(quote)
            continue
        box = _union([w.bbox for w in every], 2)
        scale = _VOLTS.get(row.unit, Decimal(1))
        limits.append(
            Limit(
                tuple(names),
                "V" if row.unit in _VOLTS else "\u00b0C",
                {key: value * scale for key, value in values.items()},
                page,
                quote,
                (*box[:2], max(box[2], header["unit"].bbox[2] + 2), box[3]),
            )
        )
    return LimitTable(kind, tuple(limits), tuple(skipped), other)


def read_limits(document: PdfDocument) -> dict[str, LimitTable]:
    """Find one table of each kind. Two tables could belong to different parts."""
    found: dict[str, list[LimitTable]] = {kind: [] for kind in _KINDS}
    total = 0
    for page in range(1, document.page_count + 1):
        with document.load_page(page - 1) as sheet:
            text = sheet.text()
            total += len(text)
            if len(text) > MAX_TEXT_CHARS_PER_PAGE or total > 8_000_000:
                raise RetrievalError("PDF text exceeds limit check safety limit")
            titles = [
                match
                for line in text.splitlines()
                if (match := _TITLE.fullmatch(" ".join(line.split())))
            ]
            words = sheet.words() if titles else []
        for title in titles:
            kind = "absolute" if title["absolute"] else "recommended"
            lines = [w for w in words if " ".join(w.line.split()) == title[0]]
            top = max((w.bbox[3] for w in lines), default=0.0)
            header = _header(words, top) if lines else None
            if header is None:
                if title["section"]:
                    reason = (
                        f"The table on page {page} has no single set of MIN, MAX and UNIT columns."
                    )
                    found[kind].append(LimitTable(kind, reason=reason))
                continue
            preamble = {
                w.text.strip("().,").upper()
                for w in words
                if top < w.bbox[1] and w.bbox[3] < header["min"].bbox[1]
            }
            if "RESPECT" in preamble and not preamble & {"GND", "GROUND"}:
                reason = f"The voltages on page {page} are not measured from ground."
                found[kind].append(LimitTable(kind, reason=reason))
                continue
            found[kind].append(_read_table(kind, page, words, header))
    tables: dict[str, LimitTable] = {}
    for kind, items in found.items():
        if len(items) == 1:
            tables[kind] = items[0]
        else:
            reason = "Several tables could belong to different parts." if items else "Not found."
            tables[kind] = LimitTable(kind, reason=reason)
    return tables


def _cite(kind: str, limit: Limit) -> dict[str, Any]:
    return {
        "source": kind,
        "values": {key: str(value) for key, value in limit.values.items()},
        "unit": limit.unit,
        "name": limit.text(),
        "page": limit.page,
        "quote": limit.quote,
        "bbox": list(limit.box),
    }


def _check(name: str, wanted: Limit, allowed: Sequence[Limit]) -> dict[str, Any]:
    check: dict[str, Any] = {
        "name": name,
        "verdict": "not_sure",
        "headroom": None,
        "detail": "",
        "citations": [_cite("recommended", wanted)],
    }
    if len(allowed) != 1:
        check["detail"] = (
            "The absolute maximum table has several limits for it."
            if allowed
            else "No clear absolute maximum was found for it."
        )
        return check
    limit = allowed[0]
    check["citations"].append(_cite("absolute", limit))
    low, high = limit.values.get("min"), limit.values.get("max")
    values = wanted.values.values()
    if high is not None and max(values) > high:
        check["verdict"] = "contradiction"
        check["detail"] = f"{max(values)} {limit.unit} is above the maximum of {high} {limit.unit}."
    elif low is not None and min(values) < low:
        check["verdict"] = "contradiction"
        check["detail"] = f"{min(values)} {limit.unit} is below the minimum of {low} {limit.unit}."
    elif high is None or low is None:
        side = "highest" if high is None else "lowest"
        check["detail"] = f"The absolute maximum table gives no {side} value for it."
    else:
        check["verdict"] = "agree"
    if high is not None and "max" in wanted.values:
        check["headroom"] = str(high - wanted.values["max"])
    return check


def compare_limits(tables: dict[str, LimitTable]) -> dict[str, Any]:
    """Return a JSON-ready report. ``agree`` needs every voltage row on both sides."""
    allowed: dict[tuple[str, str], list[Limit]] = {}
    for limit in tables["absolute"].limits:
        for name in limit.names:
            allowed.setdefault((name, limit.unit), []).append(limit)
    checks = [
        _check(name, wanted, allowed.get((name, wanted.unit), []))
        for wanted in tables["recommended"].limits
        for name in wanted.names
    ]
    notes: list[str] = []
    for kind, label in _KINDS.items():
        table = tables[kind]
        if table.reason:
            notes.append(f"{label} table: {table.reason}")
        notes += [f"{label} row not compared: {row}" for row in table.skipped]
    # An unread limit matters only for a pin that has a recommended value.
    wanted_names = {check["name"] for check in checks}
    unread = any(table.reason for table in tables.values())
    unread = unread or bool(tables["recommended"].skipped)
    unread = unread or any(
        wanted_names & set(re.split(r"[\s,()]+", row)) for row in tables["absolute"].skipped
    )
    verdicts = {check["verdict"] for check in checks}
    if "contradiction" in verdicts:
        verdict = "contradiction"
    elif unread or not checks or "not_sure" in verdicts:
        verdict = "not_sure"
    else:
        verdict = "agree"
    return {
        "schema_version": REPORT_VERSION,
        "verdict": verdict,
        "checks": checks,
        "notes": notes,
        "other_rows": {kind: tables[kind].other for kind in _KINDS},
    }


_TITLES = {
    "agree": "The recommended voltages stay within the limits",
    "contradiction": "A recommended value goes past its limit",
    "not_sure": "Not sure about these limits",
}


def render_limits(report: dict[str, Any]) -> str:
    crops = report["crops_png_base64"]
    body = ""
    for check in sorted(report["checks"], key=lambda c: c["verdict"] != "contradiction"):
        if check["verdict"] == "agree":
            continue
        conflict = check["verdict"] == "contradiction"
        sides = "".join(
            render_side(c, crops, label=_KINDS[c["source"]]) for c in check["citations"]
        )
        body += (
            f'<article class="{"conflict" if conflict else "uncertain"}"><h2>'
            f"{escape(check['name'])}: {escape(check['detail'])}"
            f'<span class="label">{"Conflict" if conflict else "Unclear"}</span></h2>'
            f'<div class="pair">{sides}</div></article>'
        )
    good = [check for check in report["checks"] if check["verdict"] == "agree"]
    if good:
        rows = ""
        for check in good:
            wanted, limit = check["citations"]
            room = check["headroom"]
            spare = f" · {room} {wanted['unit']} to spare" if room is not None else ""
            rows += (
                f"<dt>{escape(check['name'])}</dt><dd>{escape(wanted['name'])} · limit "
                f"{escape(limit['name'])}{escape(spare)}</dd>"
            )
        body += f"<details open><summary>Within limits</summary><dl>{rows}</dl></details>"
    notes = [
        *report["notes"],
        "Only voltages of the same pin and the junction temperature are compared. "
        "Currents, timing and other conditions are not.",
    ]
    body += "<aside>" + "".join(f"<p>{escape(note)}</p>" for note in notes) + "</aside>"
    return render_page(
        _TITLES[report["verdict"]],
        render_part(report["identity"]),
        "LIMIT CHECK",
        body,
        f"<footer><span>PDF · SHA-256</span><span>{escape(report['content_sha256'])}</span></footer>",
    )


def check_limits(payload: bytes, identity: DatasheetIdentity, out: Path) -> dict[str, Any]:
    identity.validate()
    require_pdf(payload)
    try:
        with PdfDocument(payload) as document:
            _identity_package_candidate(document, identity)
            report = compare_limits(read_limits(document))
            report["identity"] = {
                "manufacturer": identity.manufacturer,
                "mpn": identity.mpn,
                "package": identity.package,
            }
            report["content_sha256"] = hashlib.sha256(payload).hexdigest()
            report["crops_png_base64"] = crop_citations(
                document,
                [
                    citation
                    for check in report["checks"]
                    if check["verdict"] != "agree"
                    for citation in check["citations"]
                ],
            )
    except PdfBackendError as exc:
        raise RetrievalError(str(exc)) from exc
    write_report(out, report, render_limits(report))
    return report
