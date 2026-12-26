from __future__ import annotations

import json
import sys

import pytest

from dsvire.cli import main
from dsvire.contradiction import PinClaim, PinReading
from dsvire.pdf_fixtures import text_pdf
from dsvire.pin_diff import compare_revisions, diff_pins
from dsvire.pipeline import DatasheetIdentity, RetrievalError

PART = DatasheetIdentity("Acme", "AX104", "SOIC-4")
NAMES = ("VIN", "EN", "OUT", "GND")


def datasheet(table=NAMES, pinout=NAMES, prose="", part="AX104"):
    pages = [f"Acme {part} SOIC-4"]
    if table:
        rows = [f"{n} {name} text" for n, name in enumerate(table, 1)]
        pages.append("\n".join(["Pin Functions", "Pin Name Type Description", *rows]))
    if pinout:
        rows = [f"{n}: {name}" for n, name in enumerate(pinout, 1)]
        pages.append("\n".join(["Pin Configuration - top view", *rows]))
    if prose:
        pages.append(prose)
    return text_pdf(pages)


def read(source, names, complete=True):
    claims = tuple(PinClaim(str(n), name, 1) for n, name in enumerate(names, 1))
    return PinReading(source, claims, complete)


def test_swap_is_shown_once_per_pin_with_all_four_citations(tmp_path):
    swapped = ("VIN", "OUT", "EN", "GND")
    report = diff_pins(datasheet(), datasheet(swapped, swapped), PART, tmp_path)
    assert report["verdict"] == "changed"
    assert [(c["number"], c["old_name"], c["new_name"]) for c in report["changes"]] == [
        ("2", "EN", "OUT"),
        ("3", "OUT", "EN"),
    ]
    first = report["changes"][0]
    assert first["old_name_now_on"] == "3"
    assert first["sources"] == ["table", "pinout"]
    assert [(c["revision"], c["source"], c["page"]) for c in first["citations"]] == [
        ("old", "table", 2),
        ("new", "table", 2),
        ("old", "pinout", 3),
        ("new", "pinout", 3),
    ]
    html = (tmp_path / "report.html").read_text(encoding="utf-8")
    for citation in first["citations"]:
        assert report["crops_png_base64"][citation["revision"]][citation["crop"]] in html
    assert "EN is now pin 3" in html
    assert report["notes"] == []


def test_same_pins_are_unchanged(tmp_path):
    report = diff_pins(datasheet(), datasheet(prose="Updated text."), PART, tmp_path)
    assert (report["verdict"], report["changes"], report["notes"]) == ("unchanged", [], [])
    assert report["old_sha256"] != report["new_sha256"]


def test_half_updated_datasheet_is_called_out(tmp_path):
    new = datasheet(table=("VIN", "SYNC", "OUT", "GND"))
    report = diff_pins(datasheet(), new, PART, tmp_path)
    assert report["verdict"] == "changed"
    assert report["changes"][0]["sources"] == ["table"]
    assert "the pinout drawing does not show the same change" in report["notes"][0]
    assert "new revision disagrees with itself (pin 2)" in report["notes"][1]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (datasheet(pinout=()), datasheet()),
        (datasheet(), datasheet(table=())),
        (datasheet(table=(), pinout=()), datasheet(table=(), pinout=())),
        (datasheet(), datasheet(pinout=("VIN", "EN", "OUT"))),
        (datasheet(), datasheet(("VIN", "EN#", "OUT", "GND"), ("VIN", "EN#", "OUT", "GND"))),
    ],
)
def test_unread_or_unclear_sources_never_look_unchanged(tmp_path, old, new):
    assert diff_pins(old, new, PART, tmp_path)["verdict"] == "not_sure"


def test_one_source_is_enough_when_the_other_is_absent_in_both():
    report = compare_revisions([read("table", NAMES)], [read("table", NAMES)])
    assert (report["verdict"], report["compared_sources"]) == ("unchanged", ["table"])


def test_change_outranks_an_unread_source():
    old = [read("table", NAMES), read("pinout", NAMES)]
    new = [read("table", ("VIN", "SYNC", "OUT", "GND")), read("pinout", NAMES[:2], False)]
    report = compare_revisions(old, new)
    assert report["verdict"] == "changed"
    assert "pinout drawing could not be fully read in the new revision" in report["notes"][0]


def test_repeated_names_are_not_followed():
    old = [read("table", ("GND", "EN", "GND", "OUT"))]
    new = [read("table", ("EN", "GND", "GND", "OUT"))]
    changes = compare_revisions(old, new)["changes"]
    assert [c["old_name_now_on"] for c in changes] == [None, "1"]


def test_added_pin_and_thermal_pad():
    old = [read("table", NAMES)]
    assert compare_revisions(old, [read("table", (*NAMES, "SYNC"))])["verdict"] == "changed"
    assert compare_revisions(old, [read("table", (*NAMES, "EP"))])["verdict"] == "not_sure"


def test_each_pdf_must_name_the_part(tmp_path):
    with pytest.raises(RetrievalError, match=r"^new PDF: "):
        diff_pins(datasheet(), datasheet(part="AX105"), PART, tmp_path)
    with pytest.raises(RetrievalError, match=r"^old PDF: "):
        diff_pins(b"not a pdf at all", datasheet(), PART, tmp_path)
    assert not (tmp_path / "report.json").exists()


def test_command(tmp_path, monkeypatch, capsys):
    (tmp_path / "old.pdf").write_bytes(datasheet())
    new = ("VIN", "A&B", "OUT", "GND")
    (tmp_path / "new.pdf").write_bytes(datasheet(new, ()))
    argv = ["dsvire", "diff-pins", str(tmp_path / "old.pdf"), str(tmp_path / "new.pdf")]
    argv += ["--manufacturer", "Acme", "--mpn", "AX104", "--package", "SOIC-4"]
    monkeypatch.setattr(sys, "argv", [*argv, "--out", str(tmp_path / "out")])
    assert main() == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["verdict"] in {"changed", "not_sure"}
    assert (tmp_path / "out" / "report.html").is_file()
