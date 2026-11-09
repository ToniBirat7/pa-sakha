"""The text of a PDF that a reader can see (#118, ADR 0025, report 16 sections 4 to 6).

A PDF can carry text nobody sees: white on white, a point high, squashed to a hairline, off the
page, under a box, in a hidden layer, nearly transparent, or in the invisible render mode. A
person reads none of it; a model would read all of it. So each page is drawn twice with PDFium,
as it is and with its text switched off, and a character is kept only if it shows:

- it is big enough to read, not squashed (which is also what one glyph named as a whole
  sentence comes to) or piled on its neighbour, and lies on the page;
- drawing it changed the page by more than a shade (text under a box, in a hidden layer or
  almost transparent does not);
- its colour stands out from what is behind it; where the colour alone cannot say (white text
  lying over other text, a gradient fill), its text object is drawn alone to see whether it
  shows by itself;
- text in the invisible render mode is kept only over a picture, which is how a scan carries
  its recognised text.

PDFium also writes a space wherever letters stand apart. Where a letter is drawn but not
named in the file (Chromium names a Devanagari cluster on its first glyph only), that puts a
space inside a word; a space whose gap is filled with drawn text, or is too narrow to be a
word gap, is taken out again.

What stays possible, and why a document from someone else stays untrusted whatever this
returns (ADR 0010): a file may name its glyphs as other letters than they draw (its own
character map or replacement text), so that the page shows one sentence and gives another;
only reading the picture of the page would catch that. Invisible text laid over a picture
and text hidden under a box that other text is then written on also pass.

A hostile file must not cost more than a readable one: pages, characters per page, drawn
pixels and seconds per document are all capped. A page over a cap is left out, its characters
counted with the hidden ones, and the other pages are read: one dense or slow page used to
cost the whole document its text. Each page may take its share of the seconds still left, and
never less than `PAGE_FLOOR`, so a slow page early on does not leave the rest none.
"""
# pypdfium2 ships no types: its calls are unknown to the checker in this one module.
# pyright: reportMissingTypeStubs=false, reportUnknownMemberType=false
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false

import ctypes
import json
import subprocess
import sys
import threading
import time
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from math import hypot

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from pa_sakha_core.child_env import environment

MIN_POINTS = 5.0  # a character whose box is smaller than this both ways cannot be read
SQUASHED = 0.06  # a box this thin against its longer side is a hairline, not a letter
PILED = 0.6  # of a letter or digit lying on the few before it: drawn on one spot
TUCKED = 0.85  # the same for punctuation, which kerning moves under its neighbour
STEP = 0.3  # of a character's width: starting less than this from the last one is no step
CONTRAST = 32  # of 255: closer than this to what is behind it, text does not show
SCALE = 2.0  # drawn pixels per point
MAX_PIXELS = 4_000_000  # per drawn page; A4 at this scale is about 2,000,000
MAX_SIDE = 4096  # drawn pixels along one side, however long and thin the page
MAX_SAMPLE = 96  # pixels of one character's box that are looked at, each way
MAX_CHARS = 20_000  # characters on one page; a dense page has under 8,000
MAX_PER_GLYPH = 8  # characters one drawn glyph may stand for (a ligature or cluster has few)
MAX_ALONE = 24  # text objects drawn alone per page to settle a doubtful colour
MAX_SECONDS = 20.0  # for one document
PAGE_FLOOR = 2.0  # seconds one page may always take, while the document has any left
# What the child process that reads a PDF may cost (`read_safely`): PDFium decodes a file's
# own pictures natively, which a hostile file can make cost more than any check here sees.
READ_SECONDS = 30  # of CPU; the wall clock gets a little more
READ_BYTES = 2 * 1024**3  # of address space
TOO_LONG_EXIT = 3
WORD_GAP = 0.1  # of the line's height, and never under NARROW: less blank parts no words
NARROW = 1.5  # points
MAX_DEPTH = 15  # drawings nested in drawings
FAR = 1e6  # points from the origin: nothing this far is on a page (the largest is 14,400)
# Text that only clips what is drawn after it is judged like any other: drawn alone.
_UNSEEN = (raw.FPDF_TEXTRENDERMODE_INVISIBLE,)
_STROKED = (
    raw.FPDF_TEXTRENDERMODE_STROKE,
    raw.FPDF_TEXTRENDERMODE_FILL_STROKE,
    raw.FPDF_TEXTRENDERMODE_STROKE_CLIP,
    raw.FPDF_TEXTRENDERMODE_FILL_STROKE_CLIP,
)
_FILLED = (
    raw.FPDF_TEXTRENDERMODE_UNKNOWN,
    raw.FPDF_TEXTRENDERMODE_FILL,
    raw.FPDF_TEXTRENDERMODE_FILL_STROKE,
    raw.FPDF_TEXTRENDERMODE_FILL_CLIP,
    raw.FPDF_TEXTRENDERMODE_FILL_STROKE_CLIP,
)
_UNMAPPED = (chr(0xFFFE), chr(0xFFFF))
_ATTACHED = ("Mn", "Mc", "Me", "Sk")  # combining marks, and accents written as their own sign
_LOCK = threading.Lock()  # PDFium is not thread safe

type Colour = tuple[int, int, int, int]  # blue, green, red (the drawn order), alpha
type Box = tuple[int, int, int, int]  # left, top, right, bottom in drawn pixels
type Points = tuple[float, float, float, float]  # left, bottom, right, top in page points


class TooLong(ValueError):
    """The PDF has more pages than the caller takes."""


class Unreadable(ValueError):
    """The PDF could not be read: its reader failed or cost more than a document may."""


class _LeftOut(Exception):
    """One page costs more to read than a page may: too many characters or text objects, or
    too long in the reading. It is left out and the others are read."""

    def __init__(self, chars: int) -> None:
        super().__init__(chars)
        self.chars = chars


@dataclass(frozen=True)
class Drawn:
    """One drawing of a page: rows of pixels, `channels` bytes each."""

    pixels: bytes
    width: int
    height: int
    stride: int
    channels: int

    def rows(self, box: Box) -> Iterator[bytes]:
        left, top, right, bottom = box
        for y in range(top, bottom):
            start = y * self.stride
            yield self.pixels[start + left * self.channels : start + right * self.channels]

    def colour(self, box: Box) -> tuple[float, float, float]:
        """The average colour in the box, in drawn order."""
        left, top, right, bottom = box
        size = (right - left) * (bottom - top)
        totals = [0, 0, 0]
        for row in self.rows(box):
            for k in range(3):
                totals[k] += sum(row[k :: self.channels])
        return totals[0] / size, totals[1] / size, totals[2] / size

    def has_ink(self, box: Box) -> bool:
        """Something is drawn in the box: it is not one flat colour."""
        low, high = [255, 255, 255], [0, 0, 0]
        for row in self.rows(box):
            for k in range(3):
                channel = row[k :: self.channels]
                low[k], high[k] = min(low[k], min(channel)), max(high[k], max(channel))
        return any(h - lo > CONTRAST for lo, h in zip(low, high, strict=True))

    def differs(self, other: Drawn, box: Box) -> bool:
        """The two drawings differ inside the box by more than a shade somewhere."""
        for a, b in zip(self.rows(box), other.rows(box), strict=True):
            if a != b and max(abs(x - y) for x, y in zip(a, b, strict=True)) > CONTRAST:
                return True
        return False


@dataclass(frozen=True)
class _Char:
    text: str
    run: int  # the text object it belongs to
    obj: object  # that object's handle, to draw it alone
    mode: int  # its text render mode
    fill: Colour | None
    stroke: Colour | None
    box: Points
    upright: bool  # not rotated: only then do boxes say how far apart two letters stand


def _draw(page: pdfium.PdfPage, scale: float) -> Drawn:
    bitmap = page.render(scale=scale)  # pyright: ignore[reportArgumentType]
    try:
        return Drawn(
            bytes(bitmap.buffer), bitmap.width, bitmap.height, bitmap.stride, bitmap.n_channels
        )
    finally:
        bitmap.close()


def _colour(textpage: pdfium.PdfTextPage, index: int, *, stroke: bool) -> Colour | None:
    red, green, blue, alpha = (ctypes.c_uint() for _ in range(4))
    get = raw.FPDFText_GetStrokeColor if stroke else raw.FPDFText_GetFillColor
    if not get(textpage, index, red, green, blue, alpha):
        return None
    return blue.value, green.value, red.value, alpha.value


def _stands_out(colour: Colour | None, behind: tuple[float, float, float]) -> bool:
    if colour is None:
        return False
    *channels, alpha = colour
    return any(abs(c - b) * alpha / 255 > CONTRAST for c, b in zip(channels, behind, strict=True))


def _pixels(page: pdfium.PdfPage, drawn: Drawn, box: Points, *, whole: bool = False) -> Box:
    """A box in page points as drawn pixels, cut to the page; empty when it lies off the page.
    Unless `whole`, only its middle is taken when it is large: a glyph as big as the page must
    not cost more to judge than a letter."""
    left, bottom, right, top = box
    if max(abs(edge) for edge in box) > FAR:
        return 0, 0, 0, 0
    x, y = ctypes.c_int(), ctypes.c_int()
    corners = list[tuple[int, int]]()
    for px, py in ((left, top), (right, bottom)):
        raw.FPDF_PageToDevice(page, 0, 0, drawn.width, drawn.height, 0, px, py, x, y)
        corners.append((x.value, y.value))
    (x0, y0), (x1, y1) = corners
    x0, x1, y0, y1 = min(x0, x1), max(x0, x1) + 1, min(y0, y1), max(y0, y1) + 1
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, drawn.width), min(y1, drawn.height)
    if not whole:
        if x1 - x0 > MAX_SAMPLE:
            x0 = (x0 + x1 - MAX_SAMPLE) // 2
            x1 = x0 + MAX_SAMPLE
        if y1 - y0 > MAX_SAMPLE:
            y0 = (y0 + y1 - MAX_SAMPLE) // 2
            y1 = y0 + MAX_SAMPLE
    return x0, y0, x1, y1


type Matrix = tuple[float, float, float, float, float, float]  # a b c d e f, as a PDF writes it


def _matrix(m: object) -> Matrix:
    return (m.a, m.b, m.c, m.d, m.e, m.f)  # pyright: ignore[reportAttributeAccessIssue]


def _off_baseline(x: float, y: float, m: Matrix) -> float:
    """How far a point lies from the line of text that starts at the matrix's origin."""
    a, b, _, _, e, f = m
    return abs((x - e) * b - (y - f) * a) / (hypot(a, b) or 1.0)


def _transform(own: Matrix, on_page: Matrix) -> Matrix | None:
    """The transform of a nested drawing onto the page, from one of its text objects: `own` is
    the object's matrix inside the drawing, `on_page` the same object's matrix on the page."""
    a, b, c, d, e, f = own
    det = a * d - b * c
    if det == 0:
        return None
    ia, ib, ic, id_ = d / det, -b / det, -c / det, a / det
    ie, if_ = (c * f - d * e) / det, (b * e - a * f) / det
    pa, pb, pc, pd, pe, pf = on_page
    # Undo the object's matrix inside the drawing, then apply the one it has on the page.
    return (
        ia * pa + ib * pc,
        ia * pb + ib * pd,
        ic * pa + id_ * pc,
        ic * pb + id_ * pd,
        ie * pa + if_ * pc + pe,
        ie * pb + if_ * pd + pf,
    )


def _moved(box: Points, by: Matrix) -> Points:
    a, b, c, d, e, f = by
    left, bottom, right, top = box
    xs = [x * a + y * c + e for x in (left, right) for y in (bottom, top)]
    ys = [x * b + y * d + f for x in (left, right) for y in (bottom, top)]
    return min(xs), min(ys), max(xs), max(ys)


def _text_objects(
    holder: object, form: int = 0, depth: int = 0
) -> Iterator[tuple[object, int, int]]:
    """Every text object of a page, with its address and that of the nested drawing it sits
    in (0: the page itself)."""
    nested = depth > 0
    count = (raw.FPDFFormObj_CountObjects if nested else raw.FPDFPage_CountObjects)(holder)
    for i in range(max(count, 0)):
        obj = (raw.FPDFFormObj_GetObject if nested else raw.FPDFPage_GetObject)(holder, i)
        if not obj:
            continue
        kind = raw.FPDFPageObj_GetType(obj)
        if kind == raw.FPDF_PAGEOBJ_TEXT:
            yield obj, ctypes.addressof(obj.contents), form
        elif kind == raw.FPDF_PAGEOBJ_FORM and depth < MAX_DEPTH:
            yield from _text_objects(obj, ctypes.addressof(obj.contents), depth + 1)


def _read(
    textpage: pdfium.PdfTextPage, count: int
) -> tuple[list[_Char | str], set[int], dict[int, Matrix]]:
    """Everything PDFium can say about each character, which spaces it added itself, and for
    each text object inside a nested drawing that drawing's transform onto the page."""
    chars = list[_Char | str]()
    added = set[int]()
    onto_page = dict[int, Matrix]()
    on_page, own = raw.FS_MATRIX(), raw.FS_MATRIX()
    x, y = ctypes.c_double(), ctypes.c_double()
    for i in range(count):
        text = chr(raw.FPDFText_GetUnicode(textpage, i))
        if raw.FPDFText_IsGenerated(textpage, i) or text.isspace():
            if text == " " and raw.FPDFText_IsGenerated(textpage, i):
                added.add(len(chars))
            chars.append(text)  # spacing PDFium adds or the file carries: never hidden
            continue
        obj = raw.FPDFText_GetTextObject(textpage, i)
        mode = raw.FPDFTextObj_GetTextRenderMode(obj) if obj else -1
        run = ctypes.addressof(obj.contents) if obj else 0
        box: Points = textpage.get_charbox(i, loose=True)
        if (
            obj
            and raw.FPDFText_GetMatrix(textpage, i, on_page)
            and raw.FPDFPageObj_GetMatrix(obj, own)
            and _matrix(own) != _matrix(on_page)
        ):
            move = onto_page.get(run) or _transform(_matrix(own), _matrix(on_page))
            if move is not None:
                onto_page[run] = move
            # PDFium gives the characters of a ligature or cluster inside a transformed group
            # (a web page's opacity) in the group's own coordinates. Such a character starts
            # on the object's line of text as the group sees it, not as the page does.
            if (
                move is not None
                and raw.FPDFText_GetCharOrigin(textpage, i, x, y)
                and _off_baseline(x.value, y.value, _matrix(own))
                < _off_baseline(x.value, y.value, _matrix(on_page))
            ):
                box = _moved(box, move)
        chars.append(
            _Char(
                text,
                run,
                obj,
                mode,
                _colour(textpage, i, stroke=False) if mode in _FILLED else None,
                _colour(textpage, i, stroke=True) if mode in _STROKED else None,
                box,
                abs(raw.FPDFText_GetCharAngle(textpage, i)) < 0.01,
            )
        )
    return chars, added, onto_page


def _page(page: pdfium.PdfPage, deadline: float) -> tuple[str, int]:
    count = 0

    def in_time() -> None:
        if time.monotonic() > deadline:
            raise _LeftOut(count)

    textpage = page.get_textpage()
    try:
        count = textpage.count_chars()
        if count == 0:
            return "", 0
        if count > MAX_CHARS:
            raise _LeftOut(count)
        width, height = page.get_size()
        if min(width, height) < MIN_POINTS:
            return "", count  # a page too small to show anything
        scale = min(
            SCALE,
            MAX_SIDE / width,
            MAX_SIDE / height,
            (MAX_PIXELS / (width * height)) ** 0.5,
        )
        chars, added, onto_page = _read(textpage, count)
    finally:
        textpage.close()
    in_time()
    shown = _draw(page, scale)  # as a reader sees it
    # Every text object, also in nested drawings and those whose glyphs the file never names.
    objects = list[tuple[object, int, int]]()
    for found in _text_objects(page):
        objects.append(found)
        if len(objects) > MAX_CHARS:
            raise _LeftOut(count)
        raw.FPDFTextObj_SetTextRenderMode(found[0], raw.FPDF_TEXTRENDERMODE_INVISIBLE)
    behind = _draw(page, scale)  # the same page without its text
    # Glyphs that are drawn but named by no character (Chromium names a cluster on its first
    # glyph only): where each lies on the page. A nested one is placed by the transform its
    # drawing's named text gave.
    named = {c.run for c in chars if isinstance(c, _Char)}
    of_form = {form: onto_page[at] for _, at, form in objects if form and at in onto_page}
    unnamed = list[Points]()
    edges = [ctypes.c_float() for _ in range(4)]
    for obj, at, form in objects:
        if at in named or (form and form not in of_form):
            continue
        if raw.FPDFPageObj_GetBounds(obj, *edges):
            left, bottom, right, top = (edge.value for edge in edges)
            bounds = (left, bottom, right, top)
            unnamed.append(_moved(bounds, of_form[form]) if form else bounds)
    pictures = [o.get_bounds() for o in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE])]
    in_time()

    def over_picture(char: _Char, box: Box) -> bool:
        x, y = (char.box[0] + char.box[2]) / 2, (char.box[1] + char.box[3]) / 2
        on_one = any(left <= x <= right and low <= y <= high for left, low, right, high in pictures)
        return on_one and behind.has_ink(box)

    # First what each character's own box and colour say: True, False, or None when only
    # drawing its text object alone can tell.
    boxes = dict[int, Box]()
    verdicts = dict[int, bool | None]()
    scanned = dict[int, list[bool]]()  # invisible-mode runs: which characters lie on a picture
    follows = dict[int, int]()  # a combining mark: the letter it sits on
    letters = list[tuple[int, _Char]]()  # in reading order, without marks
    members = dict[int, list[int]]()  # each text object's letters
    heaps = dict[int, int]()  # how many of them are piled on others
    glyph = list[int]()  # the characters PDFium gave one and the same box: one drawn glyph
    for n, char in enumerate(chars):
        if isinstance(char, str):
            continue
        if n % 2000 == 0:
            in_time()
        left, bottom, right, top = char.box
        wide, high = right - left, top - bottom
        boxes[n] = box = _pixels(page, shown, char.box)
        if unicodedata.category(char.text) in _ATTACHED and letters:
            follows[n] = letters[-1][0]  # an accent or vowel sign shows with its letter
            continue
        same_glyph = bool(letters) and (letters[-1][1].run, letters[-1][1].box) == (
            char.run,
            char.box,
        )
        glyph = [*glyph, n] if same_glyph else [n]
        # Letters follow one another; they are not written on one spot. Piled: this one starts
        # where the last one did, or lies almost wholly on the few before it.
        piled = False
        if letters and not same_glyph:
            # It starts where the last letter did, on the same line: written over it, whichever
            # text object each belongs to.
            last = letters[-1][1].box
            level = min(top, last[3]) - max(bottom, last[1]) > 0.5 * high
            started = level and abs(left - last[0]) < STEP * min(wide, last[2] - last[0])
            # Or it lies on the few before it in its own text object, on its line. (Across
            # text objects that proves nothing: a table or a formula puts them anywhere.)
            spot = [
                c.box
                for _, c in letters[-3:]
                if c.run == char.run and min(top, c.box[3]) - max(bottom, c.box[1]) > 0.5 * high
            ]
            across = (
                min(right, max(b[2] for b in spot)) - max(left, min(b[0] for b in spot))
                if spot
                else 0.0
            )
            # Kerning tucks a comma or full stop well under the letter before it; a letter
            # or digit never lies that far on its neighbours.
            most = PILED if unicodedata.category(char.text)[0] in "LN" else TUCKED
            piled = started or across > most * wide
        letters.append((n, char))
        members.setdefault(char.run, []).append(n)
        if max(wide, high) < MIN_POINTS or min(wide, high) < SQUASHED * max(wide, high):
            verdicts[n] = False  # too small or too thin to read
        elif box[0] >= box[2] or box[1] >= box[3]:
            verdicts[n] = False  # off the page
        elif piled:
            verdicts[n] = False
            heaps[char.run] = heaps.get(char.run, 0) + 1
        elif len(glyph) > MAX_PER_GLYPH:
            verdicts.update(dict.fromkeys(glyph, False))  # one glyph named as a sentence
        elif char.mode in _UNSEEN:
            scanned.setdefault(char.run, []).append(over_picture(char, box))
            verdicts[n] = None
        elif not shown.differs(behind, box):
            verdicts[n] = False  # drawing it changed nothing: covered, faint or a hidden layer
        else:
            colour = behind.colour(box)
            stands_out = _stands_out(char.fill, colour) or _stands_out(char.stroke, colour)
            verdicts[n] = True if stands_out else None
    # A text object with a fifth of its letters piled up is a smudge, not a line of text: what
    # is left of it would still spell most of a sentence to a model.
    for run, piled_up in heaps.items():
        if piled_up >= 3 and piled_up * 5 >= len(members[run]):
            verdicts.update(dict.fromkeys(members[run], False))
    # A scan carries its recognised text in the invisible mode, over the picture of the words.
    # Such a run is judged whole (a thin letter may sit on a gap): kept when at least half of
    # its characters lie on a picture with something drawn there.
    scans = {run for run, on in scanned.items() if sum(on) * 2 >= len(on)}
    doubtful = dict[int, list[int]]()
    for n, verdict in verdicts.items():
        char = chars[n]
        assert isinstance(char, _Char)
        if verdict is None and char.mode in _UNSEEN:
            verdicts[n] = char.run in scans
        elif verdict is None:
            doubtful.setdefault(char.run, []).append(n)
    # Then the doubtful ones: a colour that does not stand out, yet something changed in the
    # box. Its text object alone, drawn over the page without text, says whether that was this
    # text (a gradient fill, say) or other text it lies on (white over black letters).
    for members in list(doubtful.values())[:MAX_ALONE]:
        in_time()
        first = chars[members[0]]
        assert isinstance(first, _Char)
        raw.FPDFTextObj_SetTextRenderMode(first.obj, first.mode)
        alone = _draw(page, scale)
        raw.FPDFTextObj_SetTextRenderMode(first.obj, raw.FPDF_TEXTRENDERMODE_INVISIBLE)
        for n in members:
            verdicts[n] = alone.differs(behind, boxes[n])
    for mark, letter in follows.items():
        verdicts[mark] = verdicts[letter]

    def inside_a_word(n: int) -> bool:
        """The space PDFium added at `n` stands for a glyph the file draws but does not name,
        not for a gap between words: take the unnamed glyphs out of the gap and too little
        blank is left."""
        before, after = chars[n - 1] if n else "", chars[n + 1] if n + 1 < len(chars) else ""
        if isinstance(before, str) or isinstance(after, str):
            return False
        if not (before.upright and after.upright):
            return False
        low, high = max(before.box[1], after.box[1]), min(before.box[3], after.box[3])
        start, stop = before.box[2], after.box[0]
        if high <= low or stop <= start:
            return False  # not side by side on one line
        spans = sorted(
            (max(left, start), min(right, stop))
            for left, bottom, right, top in unnamed
            if left < stop and right > start and bottom < high and top > low
        )
        if not spans:
            return False
        covered, reached = 0.0, start
        for left, right in spans:
            covered += max(0.0, right - max(left, reached))
            reached = max(reached, right)
        return stop - start - covered < max(NARROW, WORD_GAP * (high - low))

    kept, hidden = list[str](), 0
    for n, char in enumerate(chars):
        if isinstance(char, str):
            if n not in added or not inside_a_word(n):
                kept.append(char)
        elif verdicts[n]:  # still None: more doubtful text objects than are drawn alone
            kept.append(char.text)
        else:
            hidden += 1
    # PDFium gives UTF-16 units and marks what it could not map; lines come with \r\n.
    joined = "".join(c for c in kept if (c >= " " or c in "\t\n\r") and c not in _UNMAPPED)
    joined = joined.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    lines = (" ".join(line.split()) for line in joined.splitlines())
    return "\n".join(line for line in lines if line), hidden


def read(data: bytes, max_pages: int) -> list[tuple[str, int]]:
    """Each page's visible text, and how many characters were left out of it: hidden, or the
    whole page's when it costs more than a page may. Pages left when the document's seconds
    are spent come back empty."""
    with _LOCK:
        deadline = time.monotonic() + MAX_SECONDS
        document = pdfium.PdfDocument(data)
        try:
            total = len(document)
            if total > max_pages:
                raise TooLong
            pages = list[tuple[str, int]]()
            for index in range(total):
                now = time.monotonic()
                if now >= deadline:
                    pages.append(("", 0))
                    continue
                share = max(PAGE_FLOOR, (deadline - now) / (total - index))
                page = document[index]
                try:
                    pages.append(_page(page, min(deadline, now + share)))
                except _LeftOut as left_out:
                    pages.append(("", left_out.chars))
                finally:
                    page.close()
            return pages
        finally:
            document.close()


def read_safely(data: bytes, max_pages: int, seconds: int = READ_SECONDS) -> list[tuple[str, int]]:
    """`read` in a child process that may use `seconds` of CPU and `READ_BYTES` of memory, so
    a file that costs too much ends that process and not the API's. Raises TooLong as `read`
    does, and Unreadable when the file costs more or the reader fails."""
    try:
        done = subprocess.run(
            [sys.executable, "-m", "pa_sakha_core.pdftext", str(max_pages), str(seconds)],
            input=data,
            capture_output=True,
            timeout=seconds + 5,
            check=False,
            env=environment(),
        )
    except subprocess.TimeoutExpired:
        raise Unreadable("the file took too long to read") from None
    if done.returncode == TOO_LONG_EXIT:
        raise TooLong
    if done.returncode != 0:
        raise Unreadable("the file could not be read")
    return [(str(text), int(hidden)) for text, hidden in json.loads(done.stdout)]


def _main() -> None:
    import resource

    max_pages, seconds = int(sys.argv[1]), int(sys.argv[2])
    resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds))
    resource.setrlimit(resource.RLIMIT_AS, (READ_BYTES, READ_BYTES))
    try:
        pages = read(sys.stdin.buffer.read(), max_pages)
    except TooLong:
        sys.exit(TOO_LONG_EXIT)
    sys.stdout.write(json.dumps(pages))


if __name__ == "__main__":
    _main()
