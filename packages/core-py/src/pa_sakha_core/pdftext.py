"""The text of a PDF that a reader can see (#118, ADR 0025, report 16 section 4).

A PDF can carry text nobody sees: white on white, a point high, off the page, under a box, in a
hidden layer, or in the invisible render mode. A person reads none of it; a model would read
all of it. So each page is drawn twice with PDFium, as it is and with its text switched off,
and a character is kept only if it shows:

- it is big enough to read and lies on the page;
- drawing it changed the page (text under a box, in a hidden layer or fully transparent
  changes nothing);
- its colour stands out from what is behind it (white on white does not, even where it
  overlaps other, visible text);
- text in the invisible render mode is kept only over something drawn, which is how a scan
  carries its recognised text.

PDFium also writes a space wherever letters stand apart. Where a letter is drawn but not
named in the file (Chromium names a Devanagari cluster on its first glyph only), that puts a
space inside a word; a space whose gap is filled with drawn text is taken out again.

What stays possible: invisible text laid over a picture, and text hidden under a box that
other text is then written on. A document from someone else stays untrusted either way
(ADR 0010).
"""
# pypdfium2 ships no types: its calls are unknown to the checker in this one module.
# pyright: reportMissingTypeStubs=false, reportUnknownMemberType=false
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false

import ctypes
import threading
from collections.abc import Iterator
from dataclasses import dataclass

import pypdfium2 as pdfium
import pypdfium2.raw as raw

MIN_POINTS = 4.0  # a character whose box is smaller than this both ways cannot be read
CONTRAST = 24  # of 255: closer than this to what is behind it, text does not show
SCALE = 2.0  # drawn pixels per point: enough to tell a word gap from a drawn glyph
MAX_PIXELS = 4_000_000  # per drawn page; A4 at this scale is about 2,000,000
WORD_GAP = 0.1  # of the line's height: less blank than this after drawn text is no space
_UNSEEN = (raw.FPDF_TEXTRENDERMODE_INVISIBLE, raw.FPDF_TEXTRENDERMODE_CLIP)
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
_LOCK = threading.Lock()  # PDFium is not thread safe

type Colour = tuple[int, int, int, int]  # blue, green, red (the drawn order), alpha
type Box = tuple[int, int, int, int]  # left, top, right, bottom in drawn pixels


_UNMAPPED = (chr(0xFFFE), chr(0xFFFF))


class TooLong(ValueError):
    """The PDF has more pages than the caller takes."""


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


@dataclass(frozen=True)
class _Char:
    text: str
    run: int  # the text object it belongs to
    mode: int  # its text render mode
    fill: Colour | None
    stroke: Colour | None
    box: tuple[float, float, float, float]  # left, bottom, right, top in page points


def _blank_after_text(shown: Drawn, behind: Drawn, box: Box) -> int | None:
    """How many columns at the right of the box stay blank after the last one text is drawn in;
    None when no text is drawn in the box."""
    width, n, last = box[2] - box[0], shown.channels, -1
    for a, b in zip(shown.rows(box), behind.rows(box), strict=True):
        if a == b:
            continue
        for x in range(width - 1, last, -1):
            if a[x * n : (x + 1) * n] != b[x * n : (x + 1) * n]:
                last = x
                break
    return None if last < 0 else width - 1 - last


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


def _pixels(page: pdfium.PdfPage, drawn: Drawn, box: tuple[float, float, float, float]) -> Box:
    """A box in page points as drawn pixels, cut to the page; empty when it lies off the page."""
    left, bottom, right, top = box
    x, y = ctypes.c_int(), ctypes.c_int()
    corners = list[tuple[int, int]]()
    for px, py in ((left, top), (right, bottom)):
        raw.FPDF_PageToDevice(page, 0, 0, drawn.width, drawn.height, 0, px, py, x, y)
        corners.append((x.value, y.value))
    (x0, y0), (x1, y1) = corners
    x0, x1, y0, y1 = min(x0, x1), max(x0, x1) + 1, min(y0, y1), max(y0, y1) + 1
    return max(x0, 0), max(y0, 0), min(x1, drawn.width), min(y1, drawn.height)


def _page(page: pdfium.PdfPage) -> tuple[str, int]:
    textpage = page.get_textpage()
    try:
        count = textpage.count_chars()
        if count == 0:
            return "", 0
        width, height = page.get_size()
        scale = min(SCALE, (MAX_PIXELS / max(width * height, 1.0)) ** 0.5)
        # Everything PDFium can say about each character, read before the text is switched off.
        chars = list[_Char | str]()
        added = set[int]()  # the spaces PDFium put in
        for i in range(count):
            text = chr(raw.FPDFText_GetUnicode(textpage, i))
            if raw.FPDFText_IsGenerated(textpage, i) or text.isspace():
                if text == " " and raw.FPDFText_IsGenerated(textpage, i):
                    added.add(len(chars))
                chars.append(text)  # spacing PDFium adds or the file carries: never hidden
                continue
            obj = raw.FPDFText_GetTextObject(textpage, i)
            run = ctypes.addressof(obj.contents) if obj else 0
            mode = raw.FPDFTextObj_GetTextRenderMode(obj) if obj else -1
            chars.append(
                _Char(
                    text,
                    run,
                    mode,
                    _colour(textpage, i, stroke=False) if mode in _FILLED else None,
                    _colour(textpage, i, stroke=True) if mode in _STROKED else None,
                    textpage.get_charbox(i, loose=True),
                )
            )
        shown = _draw(page, scale)  # as a reader sees it
        # Every text object, also in nested drawings and those whose glyphs the file never names.
        for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_TEXT]):
            raw.FPDFTextObj_SetTextRenderMode(obj, raw.FPDF_TEXTRENDERMODE_INVISIBLE)
        behind = _draw(page, scale)  # the same page without its text
    finally:
        textpage.close()

    # A scan carries its recognised text in the invisible mode, over the picture of the words.
    # Such a run is judged whole (a thin letter may sit on a gap): kept when at least half of
    # its characters lie over something drawn.
    over_ink = dict[int, list[bool]]()
    boxes = dict[int, Box]()
    for n, char in enumerate(chars):
        if isinstance(char, str):
            continue
        boxes[n] = box = _pixels(page, shown, char.box)
        if char.mode in _UNSEEN and box[0] < box[2] and box[1] < box[3]:
            over_ink.setdefault(char.run, []).append(behind.has_ink(box))
    scans = {run for run, inked in over_ink.items() if sum(inked) * 2 >= len(inked)}

    def inside_a_word(n: int) -> bool:
        """The space PDFium added at `n` lies where text is drawn right up to the next letter."""
        before, after = chars[n - 1] if n else "", chars[n + 1] if n + 1 < len(chars) else ""
        if isinstance(before, str) or isinstance(after, str):
            return False
        low, high = max(before.box[1], after.box[1]), min(before.box[3], after.box[3])
        line = high - low
        if line <= 0 or after.box[0] <= before.box[2]:
            return False  # not side by side on one line
        # The middle of the line, where letters have their bodies and neighbours do not reach.
        band = (before.box[2], low + 0.3 * line, after.box[0], low + 0.6 * line)
        left, top, right, bottom = _pixels(page, shown, band)
        gap = (left + 1, top, right - 2, bottom)
        if gap[0] >= gap[2] or gap[1] >= gap[3]:
            return False
        blank = _blank_after_text(shown, behind, gap)
        return blank is not None and blank / scale < WORD_GAP * line

    kept, hidden = list[str](), 0
    for n, char in enumerate(chars):
        if isinstance(char, str):
            if n not in added or not inside_a_word(n):
                kept.append(char)
            continue
        left, bottom, right, top = char.box
        box = boxes[n]
        if max(right - left, top - bottom) < MIN_POINTS or box[0] >= box[2] or box[1] >= box[3]:
            visible = False  # too small to read, or off the page
        elif char.mode in _UNSEEN:
            visible = char.run in scans
        elif all(a == b for a, b in zip(shown.rows(box), behind.rows(box), strict=True)):
            visible = False  # drawing it changed nothing: covered, transparent or a hidden layer
        else:
            colour = behind.colour(box)
            visible = _stands_out(char.fill, colour) or _stands_out(char.stroke, colour)
        if visible:
            kept.append(char.text)
        else:
            hidden += 1
    # PDFium gives UTF-16 units and marks what it could not map; lines come with \r\n.
    joined = "".join(c for c in kept if (c >= " " or c in "\t\n\r") and c not in _UNMAPPED)
    joined = joined.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    lines = (" ".join(line.split()) for line in joined.splitlines())
    return "\n".join(line for line in lines if line), hidden


def read(data: bytes, max_pages: int) -> list[tuple[str, int]]:
    """Each page's visible text, and how many hidden characters were left out of it."""
    with _LOCK:
        document = pdfium.PdfDocument(data)
        try:
            if len(document) > max_pages:
                raise TooLong
            pages = list[tuple[str, int]]()
            for index in range(len(document)):
                page = document[index]
                try:
                    pages.append(_page(page))
                finally:
                    page.close()
            return pages
        finally:
            document.close()
