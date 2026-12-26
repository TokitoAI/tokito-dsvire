from __future__ import annotations

import json
from itertools import combinations

import pytest

from dsvire.contradiction import (
    ContradictionInputError,
    PinClaim,
    PinReading,
    compare_readings,
    read_pin_sentences,
)

PINS = {"1": "VIN", "2": "EN", "3": "REF_RTN", "4": "REF", "5": "OUT", "6": "GND"}


def _reading(source, pins=None, *, complete=True, page=3, **extra):
    claims = tuple(PinClaim(n, name, page) for n, name in (pins or PINS).items())
    return PinReading(source, claims, complete=complete, page=page, **extra)


def _kinds(report):
    return [finding["kind"] for finding in report["findings"]]


def test_matching_readings_agree_and_report_is_json() -> None:
    report = compare_readings([_reading("pinout"), _reading("table")])
    assert report["verdict"] == "agree"
    assert report["findings"] == []
    assert json.loads(json.dumps(report)) == report


@pytest.mark.parametrize(("a", "b"), list(combinations(PINS, 2)))
def test_every_swapped_pair_is_caught(a: str, b: str) -> None:
    swapped = PINS | {a: PINS[b], b: PINS[a]}
    report = compare_readings([_reading("pinout", swapped), _reading("table")])
    assert report["verdict"] == "contradiction"
    assert {finding["number"] for finding in report["findings"]} == {a, b}
    assert all(len(finding["citations"]) == 2 for finding in report["findings"])


def test_sentence_can_contradict_a_matching_drawing_and_table() -> None:
    text = "Place the capacitor close to REF and REF_RTN (pin 3 and pin 4 respectively)."
    claims = read_pin_sentences(text, 28, PINS.values())
    assert [(claim.number, claim.name) for claim in claims] == [("3", "REF"), ("4", "REF_RTN")]
    report = compare_readings(
        [_reading("pinout"), _reading("table"), PinReading("text", claims, page=28)]
    )
    assert report["verdict"] == "contradiction"
    assert {item["page"] for finding in report["findings"] for item in finding["citations"]} == {
        3,
        28,
    }


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Drive EN (pin 2) high.", [("2", "EN")]),
        ("Tie pin 6 (GND) to the plane.", [("6", "GND")]),
        ("Pull pin 2 high to start.", []),
        ("OPEN (pin 2) is not a pin name here.", []),
        ("VIN, EN and REF use pins 1 and 2, respectively.", []),
        (
            "VIN, EN, and REF use pins 1, 2, and 4, respectively.",
            [("1", "VIN"), ("2", "EN"), ("4", "REF")],
        ),
    ],
)
def test_sentence_reader_skips_what_it_cannot_map(text, expected) -> None:
    claims = read_pin_sentences(text, 1, PINS.values())
    assert [(claim.number, claim.name) for claim in claims] == expected


@pytest.mark.parametrize(
    ("left", "right", "verdict"),
    [
        ("VIN", "V_IN", "agree"),
        ("V\u2212", "V-", "agree"),
        ("PA0/ADC1", "ADC1/PA0", "agree"),
        ("PA0/ADC1", "PA0", "not_sure"),
        ("/RESET", "RESET", "not_sure"),
        ("RESET#", "RESET", "not_sure"),
        ("V+", "V-", "contradiction"),
        ("REF", "REF_RTN", "contradiction"),
    ],
)
def test_name_comparison(left: str, right: str, verdict: str) -> None:
    report = compare_readings(
        [_reading("pinout", PINS | {"1": left}), _reading("table", PINS | {"1": right})]
    )
    assert report["verdict"] == verdict


def test_missing_pin_depends_on_reader_completeness() -> None:
    short = {number: name for number, name in PINS.items() if number != "6"}
    sure = compare_readings([_reading("pinout", short), _reading("table")])
    unsure = compare_readings([_reading("pinout", short, complete=False), _reading("table")])
    assert (sure["verdict"], _kinds(sure)) == ("contradiction", ["pin_missing"])
    assert unsure["verdict"] == "not_sure"


def test_unnumbered_exposed_pad_is_not_called_a_contradiction() -> None:
    report = compare_readings([_reading("pinout"), _reading("table", PINS | {"7": "PowerPAD"})])
    assert report["verdict"] == "not_sure"


@pytest.mark.parametrize(("count", "verdict"), [(6, "agree"), (7, "agree"), (8, "contradiction")])
def test_package_count_allows_only_the_exposed_pad(count: int, verdict: str) -> None:
    pins = PINS | {"7": "EP"}
    package = PinReading("package", pin_count=count, page=40)
    report = compare_readings([_reading("pinout", pins), _reading("table", pins), package])
    assert report["verdict"] == verdict


def test_one_reading_is_never_agreement() -> None:
    assert compare_readings([_reading("table")])["verdict"] == "not_sure"
    assert compare_readings([])["verdict"] == "not_sure"


@pytest.mark.parametrize(
    "reading",
    [
        PinReading("table", (PinClaim("1", "A", 1), PinClaim("01", "B", 1))),
        PinReading("table", (PinClaim("one", "A", 1),)),
        PinReading("table", (PinClaim("0", "A", 1),)),
        PinReading("table", (PinClaim("1", " ", 1),)),
        PinReading("table", (PinClaim("1", "A", 0),)),
        PinReading("table", complete=True),
        PinReading("package", pin_count=0),
    ],
)
def test_malformed_readings_are_rejected(reading: PinReading) -> None:
    with pytest.raises(ContradictionInputError):
        compare_readings([_reading("pinout"), reading])


def test_duplicate_source_is_rejected() -> None:
    with pytest.raises(ContradictionInputError, match="more than one table"):
        compare_readings([_reading("table"), _reading("table")])


@pytest.mark.parametrize(
    ("left", "right", "expected"),
    [
        ("IN1_2", "IN12", "contradiction"),
        ("CS_N", "CSN", "not_sure"),
        ("N_CS", "NCS", "not_sure"),
        ("I/O", "IO", "not_sure"),
        ("N/C", "NC", "not_sure"),
        ("nRESET", "RESET", "not_sure"),
        ("RESET_N", "RESET", "not_sure"),
        ("/RESET", "RESET#", "not_sure"),
        ("!RESET", "RESET#", "not_sure"),
        ("/CS/RD", "/RD/CS", "not_sure"),
        ("A//B", "A/B", "not_sure"),
        ("A/", "A", "not_sure"),
        ("D 10", "D1 0", "not_sure"),
        ("EP", "GND", "not_sure"),
        ("EP", "Exposed Pad", "not_sure"),
        ("V+", "V\u2212", "contradiction"),
        ("V+/IN", "V-/IN", "not_sure"),
    ],
)
def test_preserve_meaning(left, right, expected):
    assert (
        compare_readings([_reading("table", {"1": left}), _reading("pinout", {"1": right})])[
            "verdict"
        ]
        == expected
    )


@pytest.mark.parametrize(("source", "number"), [("text", "2"), ("package", "1"), ("package", "2")])
def test_do_not_ignore_extra_claims(source, number):
    report = compare_readings(
        [_reading(s, {"1": "VIN"}) for s in ("table", "pinout")]
        + [PinReading(source, (PinClaim(number, "GND", 4, "GND"),))]
    )
    assert report["verdict"] == "contradiction"
    assert all(len(item["citations"]) >= 2 for item in report["findings"])


def test_one_wrong_sentence_is_one_finding_with_three_citations():
    wrong = PinReading("text", (PinClaim("3", "REF", 28, "REF (pin 3)"),))
    [finding] = compare_readings([_reading("table"), _reading("pinout"), wrong])["findings"]
    assert [c["source"] for c in finding["citations"]] == ["pinout", "table", "text"]
    assert finding["detail"] == "pin 3: pinout and table say REF_RTN, text says REF"


def test_numbered_ground_may_be_unnumbered_thermal_contact():
    result = compare_readings(
        [_reading("table", PINS | {"7": "GND"}), _reading("pinout", PINS | {"EP": "GND"})]
    )
    assert result["verdict"] == "not_sure"


def test_package_count_does_not_excuse_multiple_pads():
    pins = PINS | {"7": "PAD", "8": "EP"}
    result = compare_readings(
        [
            _reading("table", pins),
            _reading("pinout", pins),
            PinReading("package", pin_count=6, page=2),
        ]
    )
    assert result["verdict"] == "not_sure"


def test_partial_readings_can_disagree_on_explicit_claims():
    result = compare_readings(
        [_reading("table", complete=False), _reading("pinout", {"1": "GND"}, complete=False)]
    )
    assert result["verdict"] == "contradiction"


@pytest.mark.parametrize(
    "sentence",
    [
        "Do not use VIN (pin 2).",
        "On U2 drive VIN (pin 2).",
        "VIN (pin 0).",
        "!VIN (pin 2).",
        "GND to VIN and TEST use pins 2 and 3 respectively.",
        "VIN and GND use pins 2 and 2 respectively.",
        "VIN (pin 2) on another device.",
        "VIN (pin 2) of the FPGA.",
        "Tie pin 2 (EN) on the ADC low.",
        "For ABC123 use pin 2 (VIN).",
        "VIN and GND do not use pins 2 and 3 respectively.",
        "VIN and UNKNOWN use pins 1 and 2, respectively.",
        "VIN and GND use pins 1 and 01, respectively.",
        "VIN and GND use pins 1 and 2 and 3, respectively.",
    ],
)
def test_uncertain_prose_is_skipped(sentence):
    assert not read_pin_sentences(sentence, 2, PINS.values())


def test_prose_can_name_an_alternate_function_but_not_strip_polarity():
    claims = read_pin_sentences("PA0 (pin 2). CS (pin 1).", 4, {"PA0/ADC1", "/CS"})
    assert claims == (PinClaim("2", "PA0", 4, "PA0 (pin 2)."),)
    pins = {"1": "PA0/ADC1", "2": "GND"}
    report = compare_readings(
        [_reading("table", pins), _reading("pinout", pins), PinReading("text", claims)]
    )
    assert report["verdict"] == "contradiction"


def test_bounded_sentence_scanning_and_unicode_minus():
    text = "VIN and GND use " + "pin 1 and " * 20000 + "pin 2 badly. Tie pin 2 (V\u2212) low."
    assert read_pin_sentences(text, 2, {"VIN", "GND", "V-"}) == (
        PinClaim("2", "V-", 2, "Tie pin 2 (V\u2212) low."),
    )
