"""The text of a web page as a visitor reads it (ADR 0025, #118).

A page is someone else's words and a common carrier of hidden instructions, so only what
shows is kept: no scripts, styles, comments or head, and no element that is hidden by its
own attributes, by an inline style, by a rule of the page's own `<style>` blocks, or by one
of the class names frameworks use for it. What is left out is counted.

This reads the markup; it does not draw the page. Text hidden by an external stylesheet, by
a script, or by a rule with more than one selector part still comes through, and so does
text made unreadable by colour. The page stays untrusted content either way: it reaches
chat only through the quarantined reader.
"""

import re
from html.parser import HTMLParser

# Elements whose content never shows as text.
UNSEEN = frozenset(
    "script style noscript template head svg math iframe object embed canvas audio video "
    "select textarea datalist dialog".split()
)
VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
BLOCK = frozenset(
    "address article aside blockquote br dd details div dl dt fieldset figcaption figure "
    "footer form h1 h2 h3 h4 h5 h6 header hr li main nav ol p pre section summary table "
    "tbody td tfoot th thead tr ul".split()
)
# Class names that hide an element in the common frameworks (Tailwind, Bootstrap, WordPress).
HIDING_CLASSES = frozenset(
    {"hidden", "invisible", "d-none", "sr-only", "visually-hidden", "screen-reader-text"}
)
MIN_PIXELS = 5.0  # text smaller than this cannot be read, as in a PDF (pdftext)
_NUMBER = re.compile(r"(-?\d*\.?\d+)\s*([a-z%]*)")
_FAR = 999.0  # an offset this far off the screen, in pixels
_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
_SIMPLE = re.compile(r"([a-z][a-z0-9]*)?([.#][\w-]+)?", re.IGNORECASE)


def _amount(value: str) -> tuple[float, str] | None:
    match = _NUMBER.match(value)
    return (float(match.group(1)), match.group(2)) if match else None


def hides(style: str) -> bool:
    """Whether these declarations take an element's text off the screen."""
    declared: dict[str, str] = {}
    for declaration in style.lower().split(";"):
        name, _, value = declaration.partition(":")
        declared[name.strip()] = value.replace("!important", "").strip()
    if declared.get("display") == "none" or declared.get("color") == "transparent":
        return True
    if declared.get("visibility") in ("hidden", "collapse"):
        return True
    if (opacity := _amount(declared.get("opacity", ""))) and opacity[0] == 0:
        return True
    if size := _amount(declared.get("font-size", "")):
        if size[0] == 0 or (size[1] in ("px", "pt") and size[0] < MIN_PIXELS):
            return True
    for name in ("left", "top", "text-indent", "margin-left", "margin-top"):
        if (offset := _amount(declared.get(name, ""))) and offset[0] <= -_FAR:
            return True
    if declared.get("clip", "").replace(" ", "").startswith("rect(0"):
        return True
    if re.match(r"inset\(\s*(50|100)%", declared.get("clip-path", "")):
        return True
    if declared.get("overflow") == "hidden":  # a box of no size that cuts off what is in it
        for name in ("height", "max-height", "width", "max-width"):
            if (extent := _amount(declared.get(name, ""))) and extent[0] == 0:
                return True
    return False


def hidden_selectors(css: str) -> frozenset[str]:
    """The simple selectors (`tag`, `.class`, `#id`, `tag.class`) the page's own style rules
    hide. A selector with several parts is left alone: applied without its context it would
    hide text that shows."""
    found: set[str] = set()
    for selectors, declarations in _RULE.findall(re.sub(r"/\*.*?\*/", "", css, flags=re.S)):
        if not hides(declarations):
            continue
        for selector in selectors.split(","):
            selector = selector.strip().lower()
            if selector and _SIMPLE.fullmatch(selector):
                found.add(selector)
    return frozenset(found)


class _Reader(HTMLParser):
    def __init__(self, hidden: frozenset[str]) -> None:
        super().__init__(convert_charrefs=True)
        self._hidden_rules = hidden
        self._open: list[tuple[str, bool]] = []  # tag, and whether it or a parent is unseen
        self.parts: list[str] = []
        self.title: list[str] = []
        self.hidden = 0
        self._in_title = False

    def _unseen(self, tag: str, attrs: list[tuple[str, str | None]]) -> bool:
        given = {name: value or "" for name, value in attrs}
        if tag in UNSEEN or "hidden" in given or given.get("aria-hidden", "").lower() == "true":
            return True
        if hides(given.get("style", "")):
            return True
        classes = given.get("class", "").lower().split()
        if HIDING_CLASSES.intersection(classes):
            return True
        selectors = {tag, *(f".{c}" for c in classes), *(f"{tag}.{c}" for c in classes)}
        if identifier := given.get("id", "").lower():
            selectors |= {f"#{identifier}", f"{tag}#{identifier}"}
        return not self._hidden_rules.isdisjoint(selectors)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "title":
            self._in_title = True
        if tag in BLOCK:
            self.parts.append("\n")
        if tag in VOID:
            return
        inherited = bool(self._open) and self._open[-1][1]
        self._open.append((tag, inherited or self._unseen(tag, attrs)))

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        for depth in range(len(self._open) - 1, -1, -1):  # close what was left open inside it
            if self._open[depth][0] == tag:
                del self._open[depth:]
                break
        if tag in BLOCK:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title.append(data)
        elif self._open and self._open[-1][1]:
            # Scripts and styles are code, not text someone hid: only prose is counted.
            if not any(tag in ("script", "style", "head") for tag, _ in self._open):
                self.hidden += sum(not ch.isspace() for ch in data)
        else:
            self.parts.append(data)

    def handle_comment(self, data: str) -> None:
        self.hidden += sum(not ch.isspace() for ch in data)


def read(html: str) -> tuple[str, str, int]:
    """The page's title, the text a visitor reads, and how many characters were left out
    because they do not show."""
    styles = " ".join(re.findall(r"<style[^>]*>(.*?)</style>", html, flags=re.S | re.I))
    reader = _Reader(hidden_selectors(styles))
    reader.feed(html)
    reader.close()
    lines = (" ".join(line.split()) for line in "".join(reader.parts).splitlines())
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return " ".join("".join(reader.title).split()), text, reader.hidden
