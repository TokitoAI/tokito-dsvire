"""Compare independent pin readings of one datasheet and stop when they disagree.

Readers must not see each other's answers. This module never picks a winner: it
reports agreement, a contradiction with both citations, or that it cannot tell.
Agreement is a consistency result. It is not calibrated evidence and grants no
publication authority.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Any, Literal

REPORT_VERSION = "dsvire.contradiction-report.v1"

Source = Literal["pinout", "table", "package", "text"]
Verdict = Literal["agree", "contradiction", "not_sure"]

_SOURCES = ("pinout", "table", "package", "text")
_FULL_SOURCES: tuple[Source, ...] = ("pinout", "table")
_NUMBER = re.compile(r"(?:[0-9]{1,4}[A-Z]?|[A-Z]{1,2}[0-9]{1,3}|EP|PAD|EPAD)")
_PAD_NUMBERS = {"EP", "PAD", "EPAD"}
_EXPOSED_PAD_NAMES = _PAD_NUMBERS | {"PWRPAD", "POWERPAD", "THERMALPAD", "EXPOSEDPAD"}
_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2212"), "-")


class ContradictionInputError(ValueError):
    """A reading is malformed and cannot be compared safely."""


@dataclass(frozen=True)
class PinClaim:
    """One reader's statement that a pin number carries a name."""

    number: str
    name: str
    page: int
    quote: str = ""
    box: tuple[float, float, float, float] | None = None


@dataclass(frozen=True)
class PinReading:
    """Everything one reader found. ``complete`` means it read every pin."""

    source: Source
    claims: tuple[PinClaim, ...] = ()
    complete: bool = False
    pin_count: int | None = None
    page: int | None = None
    quote: str = ""
    reason: str = ""


@dataclass(frozen=True)
class Finding:
    kind: str
    verdict: Verdict
    number: str | None
    detail: str
    citations: tuple[dict[str, Any], ...]


def normalise_number(value: str) -> str:
    number = unicodedata.normalize("NFKC", value).strip().upper()
    if _NUMBER.fullmatch(number) is None:
        raise ContradictionInputError(f"invalid pin number {value!r}")
    if number[0].isdigit():
        number = number.lstrip("0")
        if not number or not number[0].isdigit():
            raise ContradictionInputError(f"invalid pin number {value!r}")
    return number


def _clean(name: str) -> str:
    text = unicodedata.normalize("NFC", name).translate(_DASHES).upper()
    return " ".join(text.split())


def _aliases(name: str) -> frozenset[str]:
    """Only fold separators inside alphabetic words. Preserve indexes and polarity."""
    parts = _clean(name).removeprefix("/").split("/")
    return frozenset(
        re.sub(r"(?<!^N)(?<=[A-Z])_(?![NBL]$)(?=[A-Z])", "", part.strip())
        for part in parts
        if part.strip(" _")
    )


def _ambiguous(name: str) -> bool:
    parts = _clean(name).split("/")
    return len(set(parts)) != len(parts) or any(not part.strip(" _") for part in parts)


def _signal_bases(aliases: frozenset[str]) -> set[str]:
    bases: set[str] = set()
    for alias in aliases:
        stripped = re.sub(r"_[NBL]$|[#!~*\u0305\u033f]", "", alias)
        bases.update(
            (stripped, stripped.removeprefix("N"), alias.replace("_", "").replace(" ", ""))
        )
    return bases - {""}


def _pad_name(aliases: frozenset[str]) -> bool:
    return any(alias.replace(" ", "") in _EXPOSED_PAD_NAMES for alias in aliases)


def _same_name(left: str, right: str) -> bool | None:
    """True or False when clear; None when one side only lists more functions."""
    if _clean(left) == _clean(right) and not _ambiguous(_clean(left).removeprefix("/")):
        return True
    if {_clean(left), _clean(right)} in ({"I/O", "IO"}, {"N/C", "NC"}):
        return None
    a, b = _aliases(left), _aliases(right)
    if _pad_name(a | b) or any(_ambiguous(n) for n in (left, right)):
        return None
    if a == b:
        return True
    if a & b:
        return None
    if len(a) == len(b) == 1:
        x, y = next(iter(a)), next(iter(b))
        if re.search(r"\d_\d", x + " " + y) and x.replace("_", "") == y.replace("_", ""):
            return False
    if _signal_bases(a) & _signal_bases(b):
        return None
    return False


def _is_exposed_pad(claim: PinClaim) -> bool:
    return normalise_number(claim.number) in _PAD_NUMBERS or _pad_name(_aliases(claim.name))


def _index(reading: PinReading) -> dict[str, PinClaim]:
    pins: dict[str, PinClaim] = {}
    for claim in reading.claims:
        number = normalise_number(claim.number)
        if number in pins:
            raise ContradictionInputError(f"{reading.source}: duplicate pin number {number}")
        pins[number] = claim
    return pins


def _validate(readings: Sequence[PinReading]) -> None:
    seen: set[str] = set()
    for reading in readings:
        if reading.source not in _SOURCES:
            raise ContradictionInputError(f"unknown source {reading.source!r}")
        if reading.source in seen:
            raise ContradictionInputError(f"more than one {reading.source} reading")
        seen.add(reading.source)
        if reading.page is not None and reading.page < 1:
            raise ContradictionInputError(f"{reading.source}: page numbers start at 1")
        if reading.pin_count is not None and reading.pin_count < 1:
            raise ContradictionInputError(f"{reading.source}: pin count must be positive")
        if reading.complete and not reading.claims:
            raise ContradictionInputError(f"{reading.source}: a complete reading needs pins")
        for claim in reading.claims:
            normalise_number(claim.number)
            if claim.page < 1:
                raise ContradictionInputError(f"{reading.source}: page numbers start at 1")
            if not _aliases(claim.name):
                raise ContradictionInputError(f"{reading.source}: pin name is empty")
        if reading.source != "text":
            _index(reading)


def _cite(source: str, claim: PinClaim) -> dict[str, Any]:
    citation: dict[str, Any] = {
        "source": source,
        "page": claim.page,
        "number": normalise_number(claim.number),
        "name": claim.name,
        "quote": claim.quote,
    }
    if claim.box is not None:
        citation["bbox"] = [round(value, 2) for value in claim.box]
    return citation


def _compare_name(
    left_source: str, left: PinClaim, right_source: str, right: PinClaim
) -> Finding | None:
    same = _same_name(left.name, right.name)
    if same is True:
        return None
    number = normalise_number(left.number)
    return Finding(
        kind="pin_name_mismatch" if same is False else "pin_name_unclear",
        verdict="contradiction" if same is False else "not_sure",
        number=number,
        detail=(f"pin {number}: {left_source} says {left.name}, {right_source} says {right.name}"),
        citations=(_cite(left_source, left), _cite(right_source, right)),
    )


def _merge(findings: Sequence[Finding]) -> list[Finding]:
    """Show one conflict once when the drawing and the table both cite against it."""
    if len(findings) != 2:
        return list(findings)
    a, b = findings
    if (a.kind, a.verdict) != (b.kind, b.verdict) or not a.kind.startswith("pin_name"):
        return list(findings)
    left, right, extra = a.citations[0], b.citations[0], a.citations[1]
    if _same_name(left["name"], right["name"]) is not True:
        return [a, b]
    detail = (
        f"pin {a.number}: {left['source']} and {right['source']} say {left['name']}, "
        f"{extra['source']} says {extra['name']}"
    )
    return [Finding(a.kind, a.verdict, a.number, detail, (left, right, extra))]


def _summary(reading: PinReading) -> dict[str, Any]:
    return {
        "source": reading.source,
        "page": reading.page or (reading.claims[0].page if reading.claims else None),
        "quote": reading.quote,
        "pin_count": reading.pin_count if reading.source == "package" else len(reading.claims),
    }


def _missing(
    source: Source, present: PinClaim, other: PinReading, other_pins: dict[str, PinClaim]
) -> Finding:
    number = normalise_number(present.number)
    # A drawing can label a numbered thermal contact by its function instead.
    pad = _is_exposed_pad(present) or not _PAD_NUMBERS.isdisjoint(other_pins)
    return Finding(
        kind="pin_missing",
        verdict="contradiction" if other.complete and not pad else "not_sure",
        number=number,
        detail=f"pin {number} ({present.name}) is in {source} but not in {other.source}",
        citations=(_cite(source, present), _summary(other)),
    )


def _compare_full(pinout: PinReading, table: PinReading) -> list[Finding]:
    findings: list[Finding] = []
    left, right = _index(pinout), _index(table)
    for number in sorted(left.keys() | right.keys(), key=lambda item: (len(item), item)):
        a, b = left.get(number), right.get(number)
        if a is not None and b is not None:
            finding = _compare_name("pinout", a, "table", b)
            if finding is not None:
                findings.append(finding)
            continue
        present, source, other = (a, pinout, table) if a is not None else (b, table, pinout)
        assert present is not None
        if other.claims:
            findings.append(_missing(source.source, present, other, right if a else left))
    return findings


def _compare_count(package: PinReading, full: PinReading) -> Finding | None:
    if package.pin_count is None or not full.complete:
        return None
    pads = sum(_is_exposed_pad(claim) for claim in full.claims)
    total = len(full.claims)
    if package.pin_count in {total, total - min(1, pads)}:
        return None
    return Finding(
        kind="pin_count_mismatch",
        verdict="not_sure" if total - pads <= package.pin_count < total else "contradiction",
        number=None,
        detail=f"package shows {package.pin_count} pins, {full.source} lists {total}",
        citations=(_summary(package), _summary(full)),
    )


def compare_readings(readings: Sequence[PinReading]) -> dict[str, Any]:
    """Return a JSON-ready report. A contradiction always outranks agreement."""
    _validate(readings)
    by_source = {reading.source: reading for reading in readings}
    pinout, table = by_source.get("pinout"), by_source.get("table")
    findings: list[Finding] = []

    if pinout is not None and table is not None:
        findings.extend(_compare_full(pinout, table))
    full = [item for item in (pinout, table) if item is not None]
    package, text = by_source.get("package"), by_source.get("text")
    for reading in full:
        if package is not None:
            count = _compare_count(package, reading)
            if count is not None:
                findings.append(count)
    indexed = [(reading, _index(reading)) for reading in full]
    for extra in [item for item in (text, package) if item is not None]:
        for claim in extra.claims:
            against: list[Finding] = []
            for reading, pins in indexed:
                other = pins.get(normalise_number(claim.number))
                if other is not None:
                    finding = _compare_name(reading.source, other, extra.source, claim)
                    if finding is not None:
                        against.append(finding)
                elif reading.complete:
                    against.append(_missing(extra.source, claim, reading, pins))
            findings.extend(_merge(against))
    if package and package.reason:
        findings.append(Finding("reading_incomplete", "not_sure", None, package.reason, ()))
    for source in _FULL_SOURCES:
        reading_or_none = by_source.get(source)
        if reading_or_none is None or not reading_or_none.complete:
            findings.append(
                Finding(
                    kind="reading_incomplete",
                    verdict="not_sure",
                    number=None,
                    detail=(reading_or_none and reading_or_none.reason)
                    or (
                        "The pinout drawing could not be read."
                        if source == "pinout"
                        else "The pin table could not be read."
                    ),
                    citations=(),
                )
            )

    verdicts = {finding.verdict for finding in findings}
    verdict: Verdict = (
        "contradiction"
        if "contradiction" in verdicts
        else "not_sure"
        if "not_sure" in verdicts
        else "agree"
    )
    return {
        "schema_version": REPORT_VERSION,
        "verdict": verdict,
        "compared_sources": [
            reading.source for reading in readings if reading.claims or reading.pin_count
        ],
        "findings": [
            {
                "kind": finding.kind,
                "verdict": finding.verdict,
                "number": finding.number,
                "detail": finding.detail,
                "citations": list(finding.citations),
            }
            for finding in findings
        ],
    }


_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_UNSAFE = re.compile(
    r"\b(?:no|not|never|neither|nor|except|instead|unlike|without|wrong|incorrect\w*|"
    r"other|another|external|different|second|previous|companion|controller|regulator|"
    r"microcontroller|mcu|connector|device|chip|variant|package|example|if|unless|or|"
    r"rather|mistakenly|erroneously|avoid|excluding|cannot)\b"
    r"|\b(?:on|of|for)\s+(?:the\s+)?(?:fpga|adc|dac|cpu|sensor|processor|driver)\b"
    r"|n['\u2019]t\b|\?",
    re.I,
)
_LABEL = r"[!~/]?[A-Za-z][A-Za-z0-9_+#*/~-]{0,63}"
_DIRECT = re.compile(
    rf"(?<![^\s(,;:])({_LABEL})\s*\(\s*pin\s+([0-9]{{1,4}})\s*\)"
    rf"|\bpin\s+([0-9]{{1,4}})\s*\(\s*({_LABEL})\s*\)",
    re.I | re.ASCII,
)
_LIST_SEPARATOR = re.compile(r"\s*,\s*(?:and\s+)?|\s+and\s+", re.I)
_LINK = re.compile(r"\s*(?:\(|\b(?:use|are|on|to|at|correspond to|connect to))?\s*$", re.I)
_DEVICE_ID = re.compile(r"\b[A-Za-z][A-Za-z_-]*[0-9][\w-]*\b")


def _read_list(sentence: str, known: set[str], page: int) -> list[PinClaim]:
    """Require two adjacent, equally long lists. Never collect names across clauses."""
    split = re.split(r"\bpins?\s+(?=\d)", sentence, maxsplit=1, flags=re.I)
    if len(split) != 2:
        return []
    before, after = split
    head = _LINK.sub("", before)
    names = _LIST_SEPARATOR.split(head)
    # Allow introductory prose before the first name only.
    first = names[0].split()
    if not first or any(word.upper() in known for word in first[:-1]):
        return []
    names[0] = first[-1]
    body = re.split(r"\brespectively\b", after, flags=re.I)
    if len(body) != 2:
        return []
    numbers = [
        re.sub(r"^pins?\s+", "", item, flags=re.I)
        for item in _LIST_SEPARATOR.split(body[0].strip().removesuffix(","))
    ]
    if not 2 <= len(names) == len(numbers) <= 64 or not set(names) <= known:
        return []
    if any(not re.fullmatch("[0-9]{1,4}", n) or not int(n) for n in numbers):
        return []
    if len(set(names)) != len(names) or len(set(map(int, numbers))) != len(numbers):
        return []
    return [PinClaim(n, name, page, sentence) for n, name in zip(numbers, names, strict=True)]


def read_pin_sentences(text: str, page: int, names: Collection[str]) -> tuple[PinClaim, ...]:
    """Read explicit assignments with a name vocabulary, never another reader's numbers."""
    known = {name.strip().translate(_DASHES).upper() for name in names if name.strip()}
    for label in tuple(known):
        # Only split unequivocal alternate functions, never a polarity slash.
        if "/" in label and not _ambiguous(label) and label not in {"I/O", "N/C"}:
            known.update(label.split("/"))
    if not known:
        return ()
    claims: list[PinClaim] = []
    for quote in _SENTENCE.split(" ".join(text.split())):
        if len(quote) > 1024 or "pin" not in quote.lower() or _UNSAFE.search(quote):
            continue
        sentence = quote.translate(_DASHES)
        if any(token.upper() not in known for token in _DEVICE_ID.findall(sentence)):
            continue
        if "respectively" in sentence.lower():
            claims.extend(_read_list(quote, known, page))
            continue
        for match in _DIRECT.finditer(sentence):
            name = (match[1] or match[4]).upper()
            number = match[2] or match[3]
            if name in known and int(number):
                claims.append(PinClaim(number, name, page, quote))
    return tuple(claims)
