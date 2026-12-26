from __future__ import annotations

import json
import sys

import pytest

from dsvire.check_kicad import check_kicad
from dsvire.cli import main
from dsvire.kicad_symbol import KicadError, plain_name, read_symbol
from dsvire.pdf_fixtures import text_pdf
from dsvire.pipeline import DatasheetIdentity

PART = DatasheetIdentity("Acme", "AX104", "SOIC-4")
NAMES = ("VIN", "EN", "OUT", "GND")


def datasheet(table=NAMES, pinout=NAMES):
    rows = [f"{n} {name} text" for n, name in enumerate(table, 1)]
    drawn = [f"{n}: {name}" for n, name in enumerate(pinout, 1)]
    pages = ["Acme AX104 SOIC-4", "\n".join(["Pin Functions", "Pin Name Type Description", *rows])]
    if pinout:
        pages.append("\n".join(["Pin Configuration - top view", *drawn]))
    return text_pdf(pages)


def pin(number, name):
    return (
        f"(pin input line (at 0 0 0) (length 2.54) (name {json.dumps(name)} "
        f'(effects (font (size 1.27 1.27)))) (number "{number}" (effects)))'
    )


def symbol(name, names=NAMES, extra=""):
    unit = name.rpartition(":")[2]
    pins = " ".join(pin(n, text) for n, text in enumerate(names, 1))
    return (
        f'(symbol "{name}" (property "Value" "x (y) \\"z\\"") (symbol "{unit}_0_1" (rectangle)) '
        f'(symbol "{unit}_1_1" {pins} {extra}))'
    )


def library(*symbols):
    return f"(kicad_symbol_lib (version 20231120) {' '.join(symbols)})".encode()


def schematic(*placed, symbols=()):
    return f"(kicad_sch (lib_symbols {' '.join(symbols)}) {' '.join(placed)})".encode()


def check(tmp_path, names=NAMES, pdf=None, extra=""):
    lib = library(symbol("AX104", names, extra))
    return check_kicad(lib, "AX104", pdf or datasheet(), PART, tmp_path)


def test_matching_symbol(tmp_path):
    report = check(tmp_path)
    assert (report["verdict"], report["findings"]) == ("agree", [])
    assert report["compared_sources"] == ["table", "pinout"]


def test_swapped_pins_cite_the_table_and_the_drawing(tmp_path):
    report = check(tmp_path, ("VIN", "OUT", "EN", "GND"))
    assert report["verdict"] == "contradiction"
    assert [f["number"] for f in report["findings"]] == ["2", "3"]
    assert [(c["source"], c["page"], c["name"]) for c in report["findings"][0]["citations"]] == [
        ("table", 2, "EN"),
        ("pinout", 3, "EN"),
    ]
    html = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert "the symbol says OUT, the datasheet says EN" in html
    assert all(crop in html for crop in report["crops_png_base64"].values())


def test_datasheet_that_disagrees_with_itself_proves_nothing(tmp_path):
    report = check(tmp_path, pdf=datasheet(pinout=("VIN", "OUT", "EN", "GND")))
    assert report["verdict"] == "not_sure"
    assert {f["kind"] for f in report["findings"]} == {"datasheet_disagrees"}


@pytest.mark.parametrize(
    ("names", "extra", "kind", "verdict"),
    [
        (NAMES[:3], "", "pin_missing", "contradiction"),
        (NAMES, pin(9, "AUX"), "pin_extra", "contradiction"),
        (NAMES, pin(5, "GND"), "pin_extra", "not_sure"),
        (NAMES, pin("EP", "GND"), "pin_extra", "not_sure"),
        (NAMES, pin("SH-1", "GND"), "number_unclear", "not_sure"),
        (("VIN", "~{EN}", "OUT", "GND"), "", "name_unclear", "not_sure"),
        (("VIN", "~", "OUT", "GND"), "", "name_missing", "not_sure"),
    ],
)
def test_single_differences(tmp_path, names, extra, kind, verdict):
    report = check(tmp_path, names, extra=extra)
    assert [(f["kind"], f["verdict"]) for f in report["findings"]] == [(kind, verdict)]
    assert report["verdict"] == verdict


def test_unconnected_pin_left_out_of_the_symbol(tmp_path):
    pdf = datasheet(("VIN", "EN", "OUT", "NC"), ())
    assert check(tmp_path, NAMES[:3], pdf)["verdict"] == "not_sure"


def test_unreadable_datasheet_never_agrees(tmp_path):
    report = check(tmp_path, pdf=text_pdf(["Acme AX104 SOIC-4"]))
    assert (report["verdict"], report["compared_sources"]) == ("not_sure", [])


@pytest.mark.parametrize(
    ("raw", "plain"),
    [
        ("~{RESET}", "RESET#"),
        ("~{CS}/PB0", "CS#/PB0"),
        ("V_{IN}", "VIN"),
        ("PA0{slash}TX", "PA0/TX"),
        ("~{WE_{A}}", "WEA#"),
        ("~", ""),
    ],
)
def test_kicad_markup(raw, plain):
    assert plain_name(raw) == plain


def test_derived_symbol_uses_its_parents_pins():
    lib = library(symbol("AX100"), '(symbol "AX104" (extends "AX100"))')
    assert [p.name for p in read_symbol(lib, "AX104").pins] == list(NAMES)
    loop = library('(symbol "A" (extends "B"))', '(symbol "B" (extends "A"))')
    with pytest.raises(KicadError, match="extends too many"):
        read_symbol(loop, "A")


def test_schematic_is_read_by_reference():
    symbols = (symbol("Acme:AX104"), symbol("AX104_1", NAMES[::-1]))
    first = '(symbol (lib_id "Acme:AX104") (property "Reference" "U1"))'
    edited = '(symbol (lib_name "AX104_1") (lib_id "Acme:AX104") (property "Reference" "U2"))'
    reused = (
        '(symbol (lib_id "Acme:AX104") (property "Reference" "U3") (instances '
        '(project "p" (path "/a" (reference "U3") (unit 1)) (path "/b" (reference "U7") (unit 1)))))'
    )
    sheet = schematic(first, edited, reused, symbols=symbols)
    assert read_symbol(sheet, "U1").pins[0].name == "VIN"
    assert read_symbol(sheet, "U2").pins[0].name == "GND"
    assert read_symbol(sheet, "U7").pins[0].name == "VIN"
    with pytest.raises(KicadError, match="not on this schematic"):
        read_symbol(sheet, "U9")
    clash = schematic(first, edited.replace("U2", "U1"), symbols=symbols)
    with pytest.raises(KicadError, match="more than one symbol"):
        read_symbol(clash, "U1")


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"(",
        b")",
        b"(kicad_pcb)",
        b"\xff\xfe",
        b'(kicad_symbol_lib (symbol "A)',
        b"(" * 100 + b")" * 100,
        library(symbol("A", ()), symbol("A", ())),
        library(symbol("A", ())),
        library(symbol("A", extra=pin(1, "OTHER"))),
    ],
)
def test_bad_kicad_files_are_refused(payload):
    with pytest.raises(KicadError):
        read_symbol(payload, "A")


def test_command(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.kicad_sym").write_bytes(library(symbol("AX104", ("<b>", *NAMES[1:]))))
    (tmp_path / "a.pdf").write_bytes(datasheet())
    argv = ["dsvire", "check-kicad", str(tmp_path / "a.kicad_sym"), str(tmp_path / "a.pdf")]
    argv += ["--manufacturer", "Acme", "--mpn", "AX104", "--package", "SOIC-4"]
    argv += ["--out", str(tmp_path / "out")]
    monkeypatch.setattr(sys, "argv", [*argv, "--symbol", "AX104"])
    assert main() == 0
    assert json.loads(capsys.readouterr().out)["verdict"] == "contradiction"
    html = (tmp_path / "out" / "report.html").read_text(encoding="utf-8")
    assert "<b>" not in html and "&lt;b&gt;" in html
    monkeypatch.setattr(sys, "argv", [*argv, "--symbol", "NOPE"])
    with pytest.raises(SystemExit):
        main()
