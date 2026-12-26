"""Limit tables drawn the way real datasheets lay them out."""

from __future__ import annotations

import json
import sys
from decimal import Decimal

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject

from dsvire.check_limits import check_limits
from dsvire.cli import main
from dsvire.pdf_fixtures import add_text_page, write_pdf
from dsvire.pipeline import DatasheetIdentity, RetrievalError

PART = DatasheetIdentity("Acme", "AX108", "SOIC-8")
ABSOLUTE = [("Pin voltage", "VIN, EN", "-0.3", "", "7", "V"), ("", "OUT", "-0.3", "", "6", "V")]
RECOMMENDED = [
    ("Supply voltage", "VIN", "4.5", "5", "5.5", "V"),
    ("Input voltage", "EN", "0", "", "5.5", "V"),
]
X = (60, 200, 380, 420, 460, 510)


def pdf(*pages):
    """Each page is a list of (x, y from the top, text)."""
    writer = PdfWriter()
    for items in pages:
        add_text_page(writer, "")
        commands = ["BT", "/F1 8 Tf"]
        for x, y, text in items:
            text = text.replace("(", "\\(").replace(")", "\\)")
            commands.append(f"1 0 0 1 {x} {842 - y} Tm ({text}) Tj")
        stream = DecodedStreamObject()
        stream.set_data("\n".join([*commands, "ET"]).encode("latin-1"))
        writer.pages[-1][NameObject("/Contents")] = writer._add_object(stream)
    return write_pdf(writer)


def table(title, rows, y, note="over operating free-air temperature (unless otherwise noted)"):
    items = [(55, y, title), (55, y + 15, note)]
    items += [(X[i], y + 30, t) for i, t in ((2, "MIN"), (3, "NOM"), (4, "MAX"), (5, "UNIT"))]
    for index, row in enumerate(rows):
        items += [(x, y + 44 + 14 * index, text) for x, text in zip(X, row, strict=True) if text]
    return items


def absolute(rows=ABSOLUTE, title="6.1 Absolute Maximum Ratings", y=100, **kwargs):
    return table(title, rows, y, **kwargs)


def recommended(rows=RECOMMENDED, title="6.3 Recommended Operating Conditions", y=400, **kwargs):
    return table(title, rows, y, **kwargs)


def run(tmp_path, *pages):
    return check_limits(pdf([(60, 60, "Acme AX108 SOIC-8")], *pages), PART, tmp_path)


def test_values_within_limits_agree_and_show_the_room_left(tmp_path):
    report = run(tmp_path, absolute() + recommended())
    assert report["verdict"] == "agree", report["notes"]
    assert [(c["name"], c["headroom"]) for c in report["checks"]] == [("VIN", "1.5"), ("EN", "1.5")]
    wanted, limit = report["checks"][0]["citations"]
    assert wanted["values"] == {"min": "4.5", "nom": "5", "max": "5.5"}
    assert (limit["values"], limit["page"]) == ({"min": "-0.3", "max": "7"}, 2)
    assert limit["quote"] == "Pin voltage VIN, EN -0.3 7 V"
    assert limit["bbox"][2] > 510  # The crop includes the unit.
    html = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert "4.5 to 5.5 V · limit -0.3 to 7 V · 1.5 V to spare" in html
    assert "Currents, timing and other conditions are not." in html


@pytest.mark.parametrize(
    ("row", "detail"),
    [
        (("Supply voltage", "VIN", "4.5", "", "7.5", "V"), "7.5 V is above the maximum of 7 V."),
        (("Supply voltage", "VIN", "4.5", "8", "", "V"), "8 V is above the maximum of 7 V."),
        (("Supply voltage", "VIN", "-1", "", "5", "V"), "-1 V is below the minimum of -0.3 V."),
        (("Supply voltage", "VIN", "", "", "7100", "mV"), "7.100 V is above the maximum of 7 V."),
    ],
)
def test_value_past_its_limit_is_a_contradiction_with_both_crops(tmp_path, row, detail):
    report = run(tmp_path, absolute() + recommended([row, RECOMMENDED[1]]))
    assert report["verdict"] == "contradiction"
    bad = [c for c in report["checks"] if c["verdict"] == "contradiction"]
    assert [(c["name"], c["detail"]) for c in bad] == [("VIN", detail)]
    html = (tmp_path / "report.html").read_text(encoding="utf-8")
    for citation in bad[0]["citations"]:
        assert report["crops_png_base64"][citation["crop"]] in html


@pytest.mark.parametrize("tables", [("abs", "rec"), ("rec", "abs")])
def test_equal_value_is_allowed_and_tables_may_sit_on_any_page(tmp_path, tables):
    pages = {
        "abs": absolute(),
        "rec": recommended([("", "VIN", "0", "", "7", "V")]),
    }
    report = run(tmp_path, *(pages[name] for name in tables))
    assert (report["verdict"], report["checks"][0]["headroom"]) == ("agree", "0")


def test_every_planted_overshoot_is_caught(tmp_path):
    for tenths in range(1, 140):
        high = Decimal(tenths) / 10
        report = run(tmp_path, absolute() + recommended([("", "VIN", "0", "", str(high), "V")]))
        assert report["verdict"] == ("contradiction" if high > 7 else "agree"), high


def test_merged_unit_and_wrapped_pin_list_belong_to_their_rows(tmp_path):
    limits = [
        (60, 153, "Pin voltage, V"),
        (200, 144, "VIN, EN,"),
        (200, 153, "OUT"),
        (380, 148.5, "-0.3"),
        (460, 148.5, "7"),
        (510, 148.5, "V"),
        (200, 184, "RTN"),
        (445, 175, "Internally"),
        (445, 184, "connected"),
        (445, 193, "to GND"),
        (510, 184, "V"),
    ]
    rows = [
        ("", "VIN", "4.5", "", "6.5", ""),
        ("Supply voltage", "EN", "4.5", "", "5.5", "V"),
        ("", "OUT", "2.9", "", "5.5", ""),
    ]
    report = run(tmp_path, absolute([]) + limits + recommended(rows))
    assert report["verdict"] == "agree", report["notes"]
    assert [(c["name"], c["headroom"]) for c in report["checks"]] == [
        ("VIN", "0.5"),
        ("EN", "1.5"),
        ("OUT", "1.5"),
    ]
    assert "RTN" in report["notes"][0]


@pytest.mark.parametrize(
    "row",
    [
        ("Supply voltage", "VIN to OUT", "-0.3", "", "5", "V"),
        ("Supply voltage", "VIN (10 ns)", "-0.3", "", "5", "V"),
        ("Supply voltage", "VIN(2)", "-0.3", "", "5", "V"),
        ("Differential voltage", "VIN", "-0.3", "", "5", "V"),
        ("Supply voltage", "VIN", "-0.3", "", "OUT + 0.3", "V"),
        ("Supply voltage", "VIN", "9", "", "5", "V"),
        ("Supply voltage", "VIN", "-0.3", "", "5", ""),
        ("Supply voltage", "VIN", "", "", "7", "V"),
        ("Supply current", "VIN", "0", "", "5", "A"),
    ],
)
def test_unclear_limit_never_accuses_or_clears_the_pin(tmp_path, row):
    # 5.5 V is past the 5 in most rows, but none of them is a plain VIN voltage limit.
    report = run(tmp_path, absolute([row, ABSOLUTE[1]]) + recommended(RECOMMENDED[:1]))
    assert report["verdict"] == "not_sure"
    assert all(check["verdict"] != "contradiction" for check in report["checks"])


def test_merged_label_with_a_condition_covers_its_neighbours(tmp_path):
    rows = [
        ("", "VIN", "-0.3", "", "5", "V"),
        ("Transient voltage", "EN", "-0.3", "", "5", "V"),
        ("", "OUT", "-0.3", "", "5", "V"),
    ]
    report = run(tmp_path, absolute(rows) + recommended())
    assert report["verdict"] == "not_sure"
    assert {check["verdict"] for check in report["checks"]} == {"not_sure"}


@pytest.mark.parametrize(
    "pages",
    [
        [absolute()],
        [recommended()],
        [absolute(), absolute(), recommended()],
        [absolute(note="voltages are with respect to VOUT") + recommended()],
        [absolute([*ABSOLUTE, ("", "VIN", "-0.3", "", "4", "V")]) + recommended()],
        [absolute(title="Absolute Maximum Ratings - AX109") + recommended()],
        [absolute() + recommended([*RECOMMENDED, ("Voltage", "BOOT to OUT", "0", "", "5", "V")])],
    ],
)
def test_missing_or_competing_tables_are_not_sure(tmp_path, pages):
    report = run(tmp_path, *pages)
    assert report["verdict"] == "not_sure"
    assert all(check["verdict"] != "contradiction" for check in report["checks"])


def test_rows_below_a_wide_gap_are_never_dropped_in_silence(tmp_path):
    late = [(200, 560, "OUT"), (380, 560, "0"), (460, 560, "9"), (510, 560, "V")]
    assert run(tmp_path, absolute() + recommended() + late)["verdict"] == "not_sure"
    footer = [(60, 780, "4"), (200, 780, "Submit Documentation Feedback"), (380, 780, "Copyright")]
    assert run(tmp_path, absolute() + recommended() + footer)["verdict"] == "agree"


def test_junction_temperature_is_compared_but_storage_is_not(tmp_path):
    limits = [
        *ABSOLUTE,
        ("Operating junction temperature, TJ", "", "-40", "", "150", "\xb0C"),
        ("Storage temperature", "", "-65", "", "100", "\xb0C"),
    ]
    wanted = [*RECOMMENDED, ("Operating junction temperature", "", "-40", "", "125", "\xb0C")]
    report = run(tmp_path, absolute(limits) + recommended(wanted))
    assert report["verdict"] == "agree", report["notes"]
    assert (report["checks"][-1]["name"], report["checks"][-1]["headroom"]) == ("TJ", "25")


def test_wrong_part_and_bad_pdf_are_refused(tmp_path):
    with pytest.raises(RetrievalError):
        check_limits(pdf([(60, 60, "Acme AX999 SOIC-8")]), PART, tmp_path)
    with pytest.raises(RetrievalError, match="invalid PDF"):
        check_limits(b"not a pdf at all", PART, tmp_path)


def test_command_writes_the_report(tmp_path, monkeypatch, capsys):
    source = tmp_path / "part.pdf"
    source.write_bytes(pdf([(60, 60, "Acme AX108 SOIC-8")], absolute() + recommended()))
    options = ["--manufacturer", "Acme", "--mpn", "AX108", "--package", "SOIC-8"]
    monkeypatch.setattr(
        sys,
        "argv",
        ["dsvire", "check-limits", str(source), *options, "--out", str(tmp_path / "out")],
    )
    assert main() == 0
    assert json.loads(capsys.readouterr().out)["verdict"] == "agree"
    saved = json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))
    assert saved["schema_version"] == "dsvire.limit-report.v1"
    assert str(tmp_path) not in json.dumps(saved)
