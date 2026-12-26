from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import replace

import pytest

from dsvire.cli import main
from dsvire.pdf_fixtures import text_pdf
from dsvire.pipeline import DatasheetIdentity, RetrievalError
from dsvire.replacement import check_replacement

ORIGINAL = DatasheetIdentity("Acme", "AX104", "SOIC-4")
CANDIDATE = DatasheetIdentity("Bravo", "BX204", "SOIC-4")
NAMES = ("VIN", "EN", "OUT", "GND")
RENAMED = ("VCC", "EN", "OUT", "GND")
WARNING = (
    "Voltage and current limits, pin functions, footprint dimensions and behaviour "
    "were not compared."
)


def sheet(part, names=NAMES, *, drawing=None, description="text", prose=""):
    pages = [f"{part.manufacturer} {part.mpn} {part.package}"]
    rows = [f"{n} {name} {description}" for n, name in enumerate(names, 1)]
    pages.append("\n".join(["Pin Functions", "Pin Name Type Description", *rows]))
    if drawing is None:
        drawing = names
    if drawing:
        pins = [f"{n}: {name}" for n, name in enumerate(drawing, 1)]
        pages.append("\n".join(["Pin Configuration - top view", *pins]))
    if prose:
        pages.append(prose)
    return text_pdf(pages)


def test_match_has_two_identities_and_hashes(tmp_path):
    a, b = sheet(ORIGINAL), sheet(CANDIDATE)
    report = check_replacement(a, b, ORIGINAL, CANDIDATE, tmp_path)
    assert report == json.loads((tmp_path / "report.json").read_text())
    assert report["schema_version"] == "dsvire.replacement-report.v1"
    assert report["verdict"] == "pins_match"
    assert report["compared_sources"] == ["table", "pinout"]
    assert report["changes"] == []
    html = (tmp_path / "report.html").read_text(encoding="utf-8")
    for side, part, payload in (("original", ORIGINAL, a), ("candidate", CANDIDATE, b)):
        assert report[side] == {
            "manufacturer": part.manufacturer,
            "mpn": part.mpn,
            "package": part.package,
        }
        digest = hashlib.sha256(payload).hexdigest()
        assert report[f"{side}_sha256"] == digest
        assert digest in html and part.mpn in html and side.capitalize() in html


def test_rename_needs_human_review_and_escapes_evidence(tmp_path):
    candidate = sheet(CANDIDATE, RENAMED, description='power <script>alert("x")</script> &')
    report = check_replacement(sheet(ORIGINAL), candidate, ORIGINAL, CANDIDATE, tmp_path)
    assert report["verdict"] == "pins_differ"
    [change] = report["changes"]
    assert (change["number"], change["original_name"], change["candidate_name"]) == (
        "1",
        "VIN",
        "VCC",
    )
    assert change["original_name_now_on"] is None
    html = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert "A person must check" in html and "VIN → VCC" in html
    assert "<script" not in html and "&lt;script&gt;" in html and "&amp;" in html
    assert "default-src 'none'" in html


def test_swap_merges_sources_and_cites_both_parts(tmp_path):
    swapped = ("VIN", "OUT", "EN", "GND")
    report = check_replacement(
        sheet(ORIGINAL), sheet(CANDIDATE, swapped), ORIGINAL, CANDIDATE, tmp_path
    )
    assert report["verdict"] == "pins_differ"
    assert [(c["number"], c["original_name_now_on"]) for c in report["changes"]] == [
        ("2", "3"),
        ("3", "2"),
    ]
    html = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert "EN is on candidate pin 3" in html
    for change in report["changes"]:
        assert [(c["side"], c["source"], c["page"]) for c in change["citations"]] == [
            ("original", "table", 2),
            ("candidate", "table", 2),
            ("original", "pinout", 3),
            ("candidate", "pinout", 3),
        ]
        for citation in change["citations"]:
            crop = report["crops_png_base64"][citation["side"]][citation["crop"]]
            assert "data:image/png;base64," + crop in html


@pytest.mark.parametrize("drawing", [("VIN", "OUT", "EN", "EN"), ("VIN", "OUT", "GND", "EN")])
def test_repeated_or_disputed_destination_is_not_reported(tmp_path, drawing):
    candidate = sheet(CANDIDATE, ("VIN", "OUT", "EN", "GND"), drawing=drawing)
    report = check_replacement(sheet(ORIGINAL), candidate, ORIGINAL, CANDIDATE, tmp_path)
    assert report["changes"][0]["original_name_now_on"] is None


@pytest.mark.parametrize(("extra", "verdict"), [("SYNC", "pins_differ"), ("EP", "not_sure")])
def test_extra_pin_and_thermal_pad(tmp_path, extra, verdict):
    part = replace(CANDIDATE, package="SOIC-5")
    report = check_replacement(
        sheet(ORIGINAL), sheet(part, (*NAMES, extra)), ORIGINAL, part, tmp_path
    )
    assert report["verdict"] == verdict
    [change] = report["changes"]
    assert change["verdict"] == verdict
    assert change["number"] == "5"
    assert change["original_name"] is None
    assert change["candidate_name"] == extra
    html = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert "Pin 5 not listed" in html and "context only, pin 4" in html
    assert ("thermal pad" in html) == (extra == "EP")
    for citation in change["citations"]:
        assert citation["crop"] in report["crops_png_base64"][citation["side"]]
        if citation["side"] == "original":
            assert citation["context"] and citation["number"] == "4"


def test_removed_number_can_still_have_a_unique_destination(tmp_path):
    part = replace(ORIGINAL, package="SOIC-5")
    report = check_replacement(
        sheet(part, (*RENAMED, "VIN")), sheet(CANDIDATE), part, CANDIDATE, tmp_path
    )
    assert report["verdict"] == "pins_differ"
    removed = report["changes"][-1]
    assert removed["candidate_name"] is None and removed["original_name_now_on"] == "1"


def test_different_packages_alone_cannot_settle_the_result(tmp_path):
    part = replace(CANDIDATE, package="QFN-4")
    report = check_replacement(sheet(ORIGINAL), sheet(part), ORIGINAL, part, tmp_path)
    assert report["verdict"] == "not_sure" and report["changes"] == []
    assert "package names differ" in report["notes"][0]


@pytest.mark.parametrize(
    ("candidate", "verdict"),
    [
        (sheet(CANDIDATE, drawing=()), "not_sure"),
        (sheet(CANDIDATE, drawing=RENAMED[:3]), "not_sure"),
        (sheet(CANDIDATE, ("VIN", "EN#", "OUT", "GND")), "not_sure"),
        (sheet(CANDIDATE, RENAMED, drawing=()), "pins_differ"),
        (sheet(CANDIDATE, drawing=RENAMED), "pins_differ"),
    ],
)
def test_only_a_complete_pair_proves_a_difference(tmp_path, candidate, verdict):
    report = check_replacement(sheet(ORIGINAL), candidate, ORIGINAL, CANDIDATE, tmp_path)
    assert report["verdict"] == verdict


def test_same_internal_conflict_in_both_sheets_prevents_match(tmp_path):
    report = check_replacement(
        sheet(ORIGINAL, drawing=RENAMED),
        sheet(CANDIDATE, drawing=RENAMED),
        ORIGINAL,
        CANDIDATE,
        tmp_path,
    )
    assert report["verdict"] == "not_sure" and report["changes"] == []
    assert any("original datasheet disagrees" in note for note in report["notes"])
    assert any("candidate datasheet disagrees" in note for note in report["notes"])


def test_conflicting_prose_prevents_match(tmp_path):
    candidate = sheet(CANDIDATE, prose="Drive EN (pin 1) high.")
    report = check_replacement(sheet(ORIGINAL), candidate, ORIGINAL, CANDIDATE, tmp_path)
    assert report["verdict"] == "not_sure"


def test_bad_pdf_and_wrong_identity_stop_before_writing(tmp_path):
    with pytest.raises(RetrievalError, match=r"^original PDF"):
        check_replacement(b"not a PDF", sheet(CANDIDATE), ORIGINAL, CANDIDATE, tmp_path)
    with pytest.raises(RetrievalError, match=r"^candidate PDF"):
        check_replacement(sheet(ORIGINAL), sheet(ORIGINAL), ORIGINAL, CANDIDATE, tmp_path)
    assert not list(tmp_path.iterdir())


def command(folder):
    args = ["dsvire", "check-replacement", str(folder / "a.pdf"), str(folder / "b.pdf")]
    for side, part in (("original", ORIGINAL), ("candidate", CANDIDATE)):
        for field in ("manufacturer", "mpn", "package"):
            args += [f"--{side}-{field}", getattr(part, field)]
    return [*args, "--out", str(folder / "result")]


@pytest.mark.parametrize(
    ("candidate", "verdict"),
    [
        (sheet(CANDIDATE), "pins_match"),
        (sheet(CANDIDATE, RENAMED), "pins_differ"),
        (sheet(CANDIDATE, drawing=()), "not_sure"),
    ],
)
def test_command_reports_and_limits(tmp_path, monkeypatch, capsys, candidate, verdict):
    (tmp_path / "a.pdf").write_bytes(sheet(ORIGINAL))
    (tmp_path / "b.pdf").write_bytes(candidate)
    monkeypatch.setattr(sys, "argv", command(tmp_path))
    assert main() == 0
    out = tmp_path / "result"
    assert json.loads(capsys.readouterr().out) == {
        "verdict": verdict,
        "report": str(out / "report.html"),
    }
    for filename in ("report.json", "report.html"):
        content = (out / filename).read_text(encoding="utf-8")
        assert WARNING in content
        assert tmp_path.name not in content
        for word in ("drop-in", "safe replacement", "revision", "old_name", "new_name"):
            assert word not in content.lower()


def test_command_requires_all_identity_options_and_rejects_bad_pdf(tmp_path, monkeypatch, capsys):
    args = command(tmp_path)
    (tmp_path / "a.pdf").write_bytes(sheet(ORIGINAL))
    (tmp_path / "b.pdf").write_bytes(b"not a pdf")
    for i in range(4, 16, 2):
        monkeypatch.setattr(sys, "argv", args[:i] + args[i + 2 :])
        with pytest.raises(SystemExit, match=r"^2$"):
            main()
        assert args[i] in capsys.readouterr().err
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(SystemExit, match=r"^2$"):
        main()
    assert "candidate PDF" in capsys.readouterr().err
    assert not (tmp_path / "result").exists()
