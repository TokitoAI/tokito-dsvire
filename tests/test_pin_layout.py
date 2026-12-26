"""Pin tables and drawings that only word positions can resolve."""

from __future__ import annotations

from itertools import combinations

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject

from dsvire.check_pins import check_pins
from dsvire.pdf_backend import PdfDocument
from dsvire.pdf_fixtures import add_text_page, write_pdf
from dsvire.pin_layout import read_drawing
from dsvire.pipeline import DatasheetIdentity

SOIC = DatasheetIdentity("Acme", "AX108", "SOIC-8")
QFN = DatasheetIdentity("Acme", "AX112", "WQFN-12")
NAMES = ["FAULT", "IN1", "IN2", "GND", "REF_RTN", "REF", "EN", "OUT"]
QUAD = [*NAMES, "CC1", "CC2", "POL", "UFP"]
TITLE = (60, 60, "5 Pin Configuration and Functions")


def pdf(*pages):
    """Each page is a list of (x, y from the top, text[, rotated])."""
    writer = PdfWriter()
    for items in pages:
        add_text_page(writer, "")
        commands = ["BT", "/F1 8 Tf"]
        for x, y, text, *rotated in items:
            matrix = "0 1 -1 0" if rotated else "1 0 0 1"
            text = text.replace("(", "\\(").replace(")", "\\)")
            commands.append(f"{matrix} {x} {842 - y} Tm ({text}) Tj")
        stream = DecodedStreamObject()
        stream.set_data("\n".join([*commands, "ET"]).encode("latin-1"))
        writer.pages[-1][NameObject("/Contents")] = writer._add_object(stream)
    return write_pdf(writer)


def cover(part=SOIC):
    return [(60, 60, f"{part.manufacturer} {part.mpn} {part.package}")]


def dual(names=NAMES, *, inside=False, x=200, y=120, title=TITLE):
    half = len(names) // 2
    items = [title] if title else []
    for index, name in enumerate(names):
        left = index < half
        row = y + 18 * (index if left else len(names) - 1 - index)
        items.append((x if left else x + 100, row, str(index + 1)))
        if inside:
            items.append((x + 12 if left else x + 96 - 6 * len(name), row, name))
        else:
            items.append((x - 12 - 6 * len(name) if left else x + 115, row, name))
    return items


def quad(names=QUAD):
    items = [TITLE, (246, 146, "Thermal"), (250, 155, "Pad")]
    for index, name in enumerate(names):
        side, place = divmod(index, 3)
        number = str(index + 1)
        if side == 0:
            items += [(200, 130 + 18 * place, number), (150, 130 + 18 * place, name)]
        elif side == 1:
            items += [(230 + 18 * place, 200, number), (236 + 18 * place, 250, name, True)]
        elif side == 2:
            items += [(300, 166 - 18 * place, number), (320, 166 - 18 * place, name)]
        else:
            items += [(266 - 18 * place, 100, number), (272 - 18 * place, 90, name, True)]
    return items


def table(rows=None, header=((60, "NAME"), (120, "NO.")), y=100, title="Pin Functions"):
    rows = rows or [(name, str(n)) for n, name in enumerate(NAMES, 1)]
    items = [
        (200, y, title),
        (80, y + 12, "PIN"),
        (160, y + 18, "TYPE"),
        (200, y + 18, "DESCRIPTION"),
    ]
    items += [(x, y + 24, text) for x, text in header]
    for index, cells in enumerate(rows):
        top = y + 44 + 24 * index
        items += [(x, top, cell) for (x, _), cell in zip(header, cells, strict=False) if cell]
        items += [
            (162, top, "I"),
            (200, top - 4, "5 V tolerant input for the"),
            (200, top + 5, "2 A stage."),
        ]
    return items


def run(tmp_path, *pages, part=SOIC):
    return check_pins(pdf(cover(part), *pages), part, tmp_path)


@pytest.mark.parametrize("inside", [False, True])
def test_name_first_table_and_dual_drawing_agree(tmp_path, inside):
    report = run(tmp_path, dual(inside=inside), table())
    assert report["verdict"] == "agree", report["findings"]
    assert report["readings"]["table"]["claims"] == report["readings"]["pinout"]["claims"] == 8


def test_quad_drawing_with_rotated_names(tmp_path):
    rows = [(name, str(n)) for n, name in enumerate(QUAD, 1)]
    report = run(tmp_path, quad(), table(rows), part=QFN)
    assert report["verdict"] == "agree", report


@pytest.mark.parametrize(("a", "b"), list(combinations(range(8), 2)))
def test_every_swap_in_a_drawing_is_caught(tmp_path, a, b):
    names = list(NAMES)
    names[a], names[b] = names[b], names[a]
    report = run(tmp_path, dual(names), table())
    assert report["verdict"] == "contradiction"
    assert {f["number"] for f in report["findings"]} == {str(a + 1), str(b + 1)}
    assert all("crop" in c and "bbox" in c for f in report["findings"] for c in f["citations"])


def test_swapped_sentence_is_cited_against_drawing_and_table(tmp_path):
    sentence = "- It should be connected to pins REF and REF_RTN (pin 5 and pin 6 respectively)."
    report = run(
        tmp_path,
        dual(),
        table(),
        [(60, 60, "- Keep the resistor near the device"), (60, 75, sentence)],
    )
    assert report["verdict"] == "contradiction"
    assert [f["number"] for f in report["findings"]] == ["5", "6"]
    for finding in report["findings"]:
        assert [c["page"] for c in finding["citations"]] == [2, 3, 4]


def test_number_first_and_shared_and_ranged_rows(tmp_path):
    header = ((60, "NO."), (100, "NAME"))
    rows = [("1, 2", "IN1"), ("3-4", "GND"), ("5", "REF"), ("6", "EN"), ("7,8", "OUT")]
    names = ["IN1", "IN1", "GND", "GND", "REF", "EN", "OUT", "OUT"]
    report = run(tmp_path, dual(names), table(rows, header))
    assert report["verdict"] == "agree", report


def test_continued_table(tmp_path):
    rows = [(name, str(n)) for n, name in enumerate(NAMES, 1)]
    pages = [table(rows[:5]), table(rows[5:], title="Pin Functions (continued)")]
    assert run(tmp_path, dual(), *pages)["verdict"] == "agree"
    assert run(tmp_path, dual(), pages[0], [(60, 60, "Notes")], pages[1])["verdict"] == "not_sure"


ROWS = [(name, str(n)) for n, name in enumerate(NAMES, 1)]


@pytest.mark.parametrize(
    "bad",
    [
        table(ROWS[:-1]),
        table([*ROWS, ("VDD", "9")]),
        table([*ROWS[:-1], ("OUT", "7")]),
        table([(a, b, "4") for a, b in ROWS], ((60, "NAME"), (120, "NO."), (140, "NO."))),
        table([(a, b, "4") for a, b in ROWS], ((60, "NAME"), (120, "NO."), (140, "D"))),
        [*table(), (60, 153, "WRAPPED")],
        table([("IN A", "1"), *ROWS[1:]]),
        table([("IN1", "A1"), *ROWS[1:]]),
        [*table(), *table(y=450)],
    ],
    ids=["short", "extra", "repeat", "two-no", "two-packages", "wrap", "words", "ball", "two"],
)
def test_unclear_tables_are_not_read(tmp_path, bad):
    names = ["GND", *NAMES[1:3], "FAULT", *NAMES[4:]]
    report = run(tmp_path, dual(names), bad)
    assert report["verdict"] == "not_sure"
    assert report["readings"]["table"]["claims"] == 0


def mirrored():
    return [(500 - item[0], *item[1:]) if index else item for index, item in enumerate(dual())]


@pytest.mark.parametrize(
    "bad",
    [
        mirrored(),
        [*dual(), (60, 80, "Bottom View")],
        [*dual(), *dual(x=420, title=None)],
        [item for item in dual() if item[2] != "EN"],
        [item for item in dual() if item[2] != "7"],
        [*dual(), (188 - 6 * 5 - 12, 120, "NEW")],
        [*[i for i in dual() if i[2] != "IN1"], (130, 138, "View")],
        [*dual(), *dual(inside=True, title=None)],
        [*dual(), (60, 80, "14-Pin SOIC")],
    ],
    ids=[
        "mirror",
        "bottom",
        "two",
        "no-name",
        "no-number",
        "two-words",
        "caption",
        "both-sides",
        "package",
    ],
)
def test_unclear_drawings_are_not_read(tmp_path, bad):
    rows = [("GND", "1"), *ROWS[1:3], ("FAULT", "4"), *ROWS[4:]]
    report = run(tmp_path, bad, table(rows))
    assert report["verdict"] == "not_sure"
    assert report["readings"]["pinout"]["claims"] == 0


def test_second_package_elsewhere(tmp_path):
    other = [(60, 60, "AX108 is also sold in a 10-Pin VSSOP."), (60, 80, "Drive REF (pin 2) low.")]
    named = [*dual(), (60, 80, "8-Pin SOIC")]
    rows = [*table(), (60, 60, "8-Pin SOIC")]
    assert run(tmp_path, named, rows, other)["verdict"] == "agree"
    # Without a package label, neither section can be tied to this part.
    report = run(tmp_path, dual(), table(), other)
    assert report["verdict"] == "not_sure"
    assert report["compared_sources"] == []


def test_words_keep_positions_and_repeated_numbers_stay_bounded():
    with PdfDocument(pdf([(60, 60, "REF 10"), (60, 80, "EN")])) as doc, doc.load_page(0) as page:
        words = page.words()
    assert [(w.text, w.line) for w in words] == [("REF", "REF 10"), ("10", "REF 10"), ("EN", "EN")]
    assert words[0].bbox[2] < words[1].bbox[0] and words[0].bbox[3] < words[2].bbox[1]
    crowd = pdf([(20 + 11 * (i % 50), 40 + 9 * (i // 50), str(i % 8 + 1)) for i in range(4000)])
    with PdfDocument(crowd) as doc, doc.load_page(0) as page:
        assert read_drawing(page.words(), 8) is None
