from __future__ import annotations

import base64
import io
import json
import sys

import pytest
from PIL import Image

from dsvire.check_pins import check_pins
from dsvire.cli import main
from dsvire.pdf_fixtures import text_pdf
from dsvire.pipeline import DatasheetIdentity, RetrievalError

PART = DatasheetIdentity("Acme", "AX104", "SOIC-4")
TABLE = (
    "Pin Functions\nPin Name Type Description\n1 VIN power\n2 EN input\n3 OUT output\n4 GND ground"
)
PINOUT = "Pin Configuration - top view\n1: VIN\n2: EN\n3: OUT\n4: GND"


def datasheet(table=TABLE, pinout=PINOUT, prose="", package=""):
    pages = ["Acme AX104 SOIC-4", table, pinout, prose, package]
    return text_pdf([page for page in pages if page])


def test_command_cites_both_sides_and_escapes_pdf(tmp_path, monkeypatch, capsys):
    pdf = tmp_path / "example.pdf"
    pdf.write_bytes(
        datasheet(
            table=TABLE.replace("EN input", 'EN input <script>alert("x")</script> &'),
            pinout=PINOUT.replace("2: EN", "2: VIN"),
        )
    )
    out = tmp_path / "out"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "dsvire",
            "check-pins",
            str(pdf),
            "--manufacturer",
            "Acme",
            "--mpn",
            "AX104",
            "--package",
            "SOIC-4",
            "--out",
            str(out),
        ],
    )
    assert main() == 0
    assert json.loads(capsys.readouterr().out)["verdict"] == "contradiction"
    report = json.loads((out / "report.json").read_text())
    html = (out / "report.html").read_text(encoding="utf-8")
    assert report["verdict"] == "contradiction"
    [finding] = report["findings"]
    a, b = finding["citations"]
    assert (a["source"], a["page"], a["quote"]) == ("pinout", 3, "2: VIN")
    assert (b["source"], b["page"], b["name"]) == ("table", 2, "EN")
    for side in (a, b):
        png = report["crops_png_base64"][side["crop"]]
        assert base64.b64decode(png).startswith(b"\x89PNG")
        with Image.open(io.BytesIO(base64.b64decode(png))) as image:
            assert image.convert("L").getextrema() == (0, 255)
        assert "data:image/png;base64," + png in html
        assert f"Page {side['page']}" in html
    assert "<script" not in html and "&lt;script&gt;" in html and "&amp;" in html
    assert "http:" not in html and "https:" not in html
    assert "default-src 'none'" in html
    assert "GND" not in html and "The pin readings disagree" in html


@pytest.mark.parametrize(
    ("table", "pinout"),
    [
        (TABLE, ""),
        (TABLE, "Pinout\nVIN 1 EN 2 OUT 3 GND 4"),
        (TABLE, "Pinout\nVIN 1 EN 2\nSOIC-8\nGND 4 OUT 3"),
        (TABLE, PINOUT + "\nPinout\n1: GND"),
        (TABLE, PINOUT + "\n01: EN"),
        (TABLE, PINOUT + "\n5 VIN"),
        (TABLE, PINOUT.replace("4: GND", "")),
        (TABLE + "\nEP GND ground", PINOUT),
        (TABLE + "\n5 ???", PINOUT),
        ("", PINOUT),
        (TABLE + "\nPin Functions\n1 EN input", PINOUT),
        (TABLE + "\nSOIC-8", PINOUT.replace("EN", "VIN")),
        (TABLE + "\nAcme AX105 SOIC-4", PINOUT.replace("EN", "VIN")),
    ],
)
def test_unavailable_or_ambiguous_sources_abstain(tmp_path, table, pinout):
    report = check_pins(datasheet(table, pinout), PART, tmp_path)
    assert report["verdict"] == "not_sure"
    assert "Not sure" in (tmp_path / "report.html").read_text(encoding="utf-8")


def test_agreement_requires_full_sources(tmp_path):
    report = check_pins(
        datasheet(prose="Do not use VIN (pin 2).\nFor U2, drive EN (pin 1)."), PART, tmp_path
    )
    assert report["verdict"] == "agree"
    assert report["findings"] == []
    assert report["compared_sources"] == ["table", "pinout"]


@pytest.mark.parametrize(
    "sentence", ["Drive EN (pin 1) high.", "VIN and EN use pins 2 and 1, respectively."]
)
def test_prose_conflict_even_without_pinout(tmp_path, sentence):
    report = check_pins(datasheet(pinout="", prose=sentence), PART, tmp_path)
    assert report["verdict"] == "contradiction"
    assert report["findings"][0]["citations"][1]["quote"] == sentence
    assert report["findings"][0]["citations"][1]["page"] == 3


def test_signed_supplies_do_not_disappear(tmp_path):
    pdf = datasheet(TABLE.replace("VIN", "V-"), PINOUT.replace("VIN", "V+"))
    report = check_pins(pdf, PART, tmp_path)
    assert report["verdict"] == "contradiction"
    assert report["findings"][0]["number"] == "1"


def test_pdfium_joined_hyphenated_rows_are_unavailable(tmp_path):
    # PDFium joins the first two labels into "1: V\x022: EN".
    pdf = datasheet(TABLE.replace("VIN", "V+"), PINOUT.replace("VIN", "V-"))
    assert check_pins(pdf, PART, tmp_path)["verdict"] == "not_sure"


def test_package_count_needs_explicit_drawing_evidence(tmp_path):
    report = check_pins(datasheet(package="Package drawing: SOIC-4 6 leads"), PART, tmp_path)
    assert report["verdict"] == "contradiction"
    assert report["findings"][0]["kind"] == "pin_count_mismatch"
    assert [c["pin_count"] for c in report["findings"][0]["citations"]] == [6, 4]


@pytest.mark.parametrize(
    "identity",
    [
        DatasheetIdentity("Acme", "AX10", "SOIC-4"),
        DatasheetIdentity("Other", "AX104", "SOIC-4"),
        DatasheetIdentity("Acme", "AX104", "SOIC-8"),
    ],
)
def test_wrong_identity_stops_before_writing(tmp_path, identity):
    with pytest.raises(RetrievalError):
        check_pins(datasheet(), identity, tmp_path)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("sentence", ["On U2,\ndrive EN (pin 1).", "Do not\ndrive EN (pin 1)."])
def test_wrapped_qualifier_cannot_reverse_the_meaning(tmp_path, sentence):
    assert check_pins(datasheet(prose=sentence), PART, tmp_path)["verdict"] == "agree"


def test_multiple_drawing_groups_do_not_supply_one_reading(tmp_path):
    pdf = datasheet(pinout=PINOUT + "\nBottom view\n1: GND\n2: VIN")
    assert check_pins(pdf, PART, tmp_path)["verdict"] == "not_sure"


def test_conflicting_package_captions_cannot_be_discarded_as_agreement(tmp_path):
    pdf = datasheet(package="Package drawing: SOIC-4 4 leads\nPackage drawing: SOIC-4 6 leads")
    assert check_pins(pdf, PART, tmp_path)["verdict"] == "not_sure"
