"""Read pin tables and top-view pinout drawings from word positions.

Reading order says nothing about which number belongs to which name. Positions
do, but only when the layout has one interpretation. Every function returns
``None`` instead of a best guess.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from .pdf_backend import PdfWord

Box = tuple[float, float, float, float]

_LABEL = re.compile(r"[!~/]?[A-Za-z][A-Za-z0-9_+#*/~\u2212-]{0,63}")
_NUMBERS = re.compile(r"\d{1,4}(?:[,\u2013-]\d{1,4})*,?")
_NAME_HEADERS = {"NAME", "SYMBOL"}
_NUMBER_HEADERS = {"NO", "NO.", "NUMBER"}
_EMPTY = {"-", "\u2013", "\u2014", "EP", "PAD", "EPAD"}
_MAX_PINS = 400
_MAX_REPEATS = 40


@dataclass(frozen=True)
class PlacedPin:
    number: int
    name: str
    quote: str
    box: Box


def _centre(word: PdfWord) -> tuple[float, float]:
    x0, y0, x1, y1 = word.bbox
    return (x0 + x1) / 2, (y0 + y1) / 2


def _glyph(word: PdfWord) -> float:
    """Text height, also for a label that is rotated by 90 degrees."""
    x0, y0, x1, y1 = word.bbox
    return min(x1 - x0, y1 - y0)


def _union(boxes: Sequence[Box], pad: float = 0.0) -> Box:
    return (
        min(b[0] for b in boxes) - pad,
        min(b[1] for b in boxes) - pad,
        max(b[2] for b in boxes) + pad,
        max(b[3] for b in boxes) + pad,
    )


# --- pinout drawing ---------------------------------------------------------


@dataclass(frozen=True)
class _Side:
    """Evenly spaced consecutive numbers. ``axis`` is 0 for a row, 1 for a column."""

    words: tuple[PdfWord, ...]
    axis: int
    step: float

    def along(self) -> list[float]:
        return [_centre(word)[self.axis] for word in self.words]

    def across(self) -> float:
        return sum(_centre(word)[1 - self.axis] for word in self.words) / len(self.words)


def _sides(
    numbers: dict[int, list[PdfWord]], first: int, last: int, axis: int, sign: int
) -> list[_Side]:
    found: list[_Side] = []
    for start in numbers[first]:
        for second in numbers[first + 1]:
            step = (_centre(second)[axis] - _centre(start)[axis]) * sign
            if step < 3:
                continue
            words = [start, second]
            for value in range(first + 2, last + 1):
                target = _centre(words[-1])[axis] + sign * step
                near = [w for w in numbers[value] if abs(_centre(w)[axis] - target) < 0.25 * step]
                near = [w for w in near if _aligned([start, w], axis)]
                if len(near) != 1:
                    break
                words.append(near[0])
            if len(words) == last - first + 1 and _aligned(words, axis):
                found.append(_Side(tuple(words), axis, step))
    return found


def _aligned(words: Sequence[PdfWord], axis: int, slack: float = 2.0) -> bool:
    """Labels share an edge or a centre line across the direction of the side."""
    low, high = (0, 2) if axis == 1 else (1, 3)
    edges = [(w.bbox[low], w.bbox[high], (w.bbox[low] + w.bbox[high]) / 2) for w in words]
    return any(max(e[k] for e in edges) - min(e[k] for e in edges) <= slack for k in range(3))


def _mirrored(left: _Side, right: _Side) -> bool:
    """Opposite sides of a package put their pins at the same heights."""
    pairs = zip(left.along(), reversed(right.along()), strict=True)
    return all(abs(a - b) < 0.3 * left.step for a, b in pairs)


def _outlines(numbers: dict[int, list[PdfWord]], count: int) -> list[tuple[_Side, ...]]:
    """Find every counter-clockwise dual or quad outline that starts at the top left."""
    half = count // 2
    found: list[tuple[_Side, ...]] = [
        (left, right)
        for left in _sides(numbers, 1, half, 1, 1)
        for right in _sides(numbers, half + 1, count, 1, -1)
        if right.across() > left.across() and _mirrored(left, right)
    ]
    for tall in range(2, half - 1):
        for left in _sides(numbers, 1, tall, 1, 1):
            for right in _sides(numbers, half + 1, half + tall, 1, -1):
                if right.across() <= left.across() or not _mirrored(left, right):
                    continue
                for bottom in _sides(numbers, tall + 1, half, 0, 1):
                    for top in _sides(numbers, half + tall + 1, count, 0, -1):
                        if (
                            _mirrored(bottom, top)
                            and top.across() < min(left.along())
                            and bottom.across() > max(left.along())
                            and left.across() < min(bottom.along())
                            and right.across() > max(bottom.along())
                        ):
                            found.append((left, bottom, right, top))
    return found


def _label(
    pin: PdfWord, side: _Side, direction: int, limit: float, words: Sequence[PdfWord]
) -> PdfWord | None:
    """The single label in this pin's lane. Two close words are not a single label."""
    axis = side.axis
    low, high = (0, 2) if axis == 1 else (1, 3)
    lane: list[tuple[float, float, PdfWord]] = []
    for word in words:
        if abs(_centre(word)[axis] - _centre(pin)[axis]) >= 0.5 * side.step:
            continue
        if direction > 0:
            near, far = word.bbox[low] - pin.bbox[high], word.bbox[high] - pin.bbox[high]
        else:
            near, far = pin.bbox[low] - word.bbox[high], pin.bbox[low] - word.bbox[low]
        if near >= -0.5 and near <= limit:
            lane.append((near, far, word))
    if not lane:
        return None
    lane.sort(key=lambda item: item[0])
    _, end, label = lane[0]
    if len(lane) > 1 and lane[1][0] < end + 0.8 * _glyph(label):
        return None
    return label if _LABEL.fullmatch(label.text) else None


def read_drawing(words: Sequence[PdfWord], count: int) -> list[PlacedPin] | None:
    """Pair every number on one package outline with the label beside it."""
    if not 4 <= count <= _MAX_PINS or count % 2:
        return None
    numbers: dict[int, list[PdfWord]] = {value: [] for value in range(1, count + 1)}
    for word in words:
        if re.fullmatch(r"[1-9][0-9]{0,3}", word.text) and int(word.text) in numbers:
            numbers[int(word.text)].append(word)
    if any(not 1 <= len(found) <= _MAX_REPEATS for found in numbers.values()):
        return None
    outlines = _outlines(numbers, count)
    if len(outlines) != 1:
        return None
    sides = outlines[0]
    used = {id(word) for side in sides for word in side.words}
    others = [word for word in words if id(word) not in used]
    # Outward from the left column, bottom row, right column and top row.
    outward = (-1, 1) if len(sides) == 2 else (-1, 1, 1, -1)
    readings: list[list[PlacedPin]] = []
    for inside in (False, True):
        pins: list[PlacedPin] = []
        for index, side in enumerate(sides):
            opposite = sides[(index + len(sides) // 2) % len(sides)]
            gap = abs(opposite.across() - side.across())
            limit = 0.45 * gap if inside else 4 * side.step
            direction = -outward[index] if inside else outward[index]
            chosen: list[PdfWord] = []
            for pin in side.words:
                label = _label(pin, side, direction, limit, others)
                if label is None:
                    continue
                chosen.append(label)
                pins.append(
                    PlacedPin(
                        int(pin.text),
                        label.text,
                        f"{label.text} {pin.text}",
                        _union((pin.bbox, label.bbox), 1.2 * side.step),
                    )
                )
            # A caption behind a missing label does not line up with real labels.
            if chosen and not _aligned(chosen, side.axis, max(2.0, 0.5 * side.step)):
                pins.clear()
                break
        if len(pins) == count:
            readings.append(pins)
    # Labels on both sides of the numbers leave the choice open.
    return readings[0] if len(readings) == 1 else None


# --- pin table --------------------------------------------------------------


@dataclass(frozen=True)
class _Columns:
    name: PdfWord
    number: PdfWord
    bottom: float

    @property
    def name_first(self) -> bool:
        return self.name.bbox[0] < self.number.bbox[0]


def _same_line(a: PdfWord, b: PdfWord) -> bool:
    return abs(_centre(a)[1] - _centre(b)[1]) <= 0.6 * max(_glyph(a), _glyph(b))


def _overlaps(word: PdfWord, header: PdfWord, slack: float) -> bool:
    return word.bbox[2] >= header.bbox[0] - slack and word.bbox[0] <= header.bbox[2] + slack


def _columns(words: Sequence[PdfWord], heading_bottom: float) -> _Columns | None:
    """Accept one name column and one number column. More could be other packages."""
    area = [w for w in words if heading_bottom <= w.bbox[1] <= heading_bottom + 60]
    names = [w for w in area if w.text.upper() in _NAME_HEADERS]
    if not names:
        return None
    name = min(names, key=lambda w: w.bbox[1])
    line = [w for w in area if _same_line(w, name)]
    if sum(w.text.upper() in _NAME_HEADERS for w in line) != 1:
        return None
    numbers = [w for w in line if w.text.upper() in _NUMBER_HEADERS]
    if not numbers:
        numbers = [w for w in line if w.text.upper() == "PIN"]
        # "Pin Name" is one title, not a number column followed by a name column.
        if len(numbers) == 1 and 0 <= name.bbox[0] - numbers[0].bbox[2] < _glyph(name):
            return None
    if len(numbers) != 1:
        return None
    return _Columns(name, numbers[0], max(w.bbox[3] for w in line))


def _expand(tokens: Sequence[str]) -> list[int] | None:
    values: list[int] = []
    for part in "".join(tokens).split(","):
        ends = re.split(r"[\u2013-]", part)
        if len(ends) > 2 or not all(e.isdigit() for e in ends):
            return None
        first, last = int(ends[0]), int(ends[-1])
        if (
            first < 1
            or last < first
            or last - first > _MAX_PINS
            or (len(ends) == 2 and last == first)
        ):
            return None
        values.extend(range(first, last + 1))
    return values


def _table_rows(
    words: Sequence[PdfWord], columns: _Columns, count: int, seen: set[int]
) -> list[PlacedPin] | None:
    """Read rows until every pin is present. Any stray cell voids the reading."""
    body = sorted(
        (w for w in words if w.bbox[1] >= columns.bottom - 1), key=lambda w: _centre(w)[1]
    )
    anchors = [
        w
        for w in body
        if _overlaps(w, columns.number, 4)
        and (w.bbox[0] > columns.name.bbox[2] if columns.name_first else True)
    ]
    pins: list[PlacedPin] = []
    done: list[PdfWord] = []
    used: set[int] = set()
    for anchor in anchors:
        if id(anchor) in used:
            continue
        row = sorted((w for w in body if _same_line(w, anchor)), key=lambda w: w.bbox[0])
        full = len(seen) == count
        if full and done and anchor.bbox[1] > max(w.bbox[3] for w in done) + 60:
            break
        if not _NUMBERS.fullmatch(anchor.text):
            if full:
                break
            if anchor.text.upper() in _EMPTY:
                done.extend(row)
                continue
            return None
        position = next(i for i, w in enumerate(row) if w is anchor)
        while position and _NUMBERS.fullmatch(row[position - 1].text):
            position -= 1
        cells = [row[position]]
        for word in row[position + 1 :]:
            if not cells[-1].text.endswith(","):
                # A second bare number can belong to another package's column.
                if re.fullmatch(r"\d{1,4}", word.text):
                    return None
                break
            if not _NUMBERS.fullmatch(word.text):
                return None
            cells.append(word)
        after = row[position + len(cells) :]
        if columns.name_first:
            if position != 1:
                if full:
                    break
                return None
            name = row[0]
        else:
            if position or not after:
                if full:
                    break
                return None
            name = after[0]
            if len(after) > 1 and after[1].bbox[0] - name.bbox[2] < 0.6 * _glyph(name):
                return None
        if full:
            # Another numbered row means this table covers more than the package.
            pad = "PAD" in name.text.upper() or name.text.upper() in _EMPTY
            if pad:
                break
            return None
        if not _overlaps(name, columns.name, 30) or not _LABEL.fullmatch(name.text):
            return None
        values = _expand([cell.text for cell in cells])
        if not values or not seen.isdisjoint(values) or len(set(values)) != len(values):
            return None
        if max(values) > count:
            return None
        seen.update(values)
        quote = anchor.line if len(anchor.line) <= 400 else name.text
        box = _union([w.bbox for w in row], 2)
        pins.extend(PlacedPin(value, name.text, quote, box) for value in values)
        used.update(id(w) for w in cells)
        done.extend(row)
    if not pins:
        return None
    # A wrapped name or an unnumbered row above the last row was not understood.
    end = max(_centre(w)[1] for w in done)
    known = {id(w) for w in done}
    for word in body:
        in_name = (
            word.bbox[2] <= columns.number.bbox[0]
            if columns.name_first
            else _overlaps(word, columns.name, 0)
        )
        if in_name and _centre(word)[1] < end and id(word) not in known:
            return None
    return pins


def read_table(
    pages: Sequence[tuple[int, Sequence[PdfWord], float]], count: int
) -> list[tuple[int, PlacedPin]] | None:
    """Read one table. Later pages must repeat the heading and both column titles."""
    if not 1 <= count <= _MAX_PINS:
        return None
    seen: set[int] = set()
    rows: list[tuple[int, PlacedPin]] = []
    previous: int | None = None
    for page, words, heading_bottom in pages:
        if len(seen) == count or (previous is not None and page != previous + 1):
            return None
        columns = _columns(words, heading_bottom)
        if columns is None:
            return None
        found = _table_rows(words, columns, count, seen)
        if found is None:
            return None
        rows.extend((page, pin) for pin in found)
        previous = page
    return rows if len(seen) == count else None
