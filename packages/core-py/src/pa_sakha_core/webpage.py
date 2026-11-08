"""The text of a web page as a visitor reads it (ADR 0025, #118).

A page is someone else's words and a common carrier of hidden instructions, so only what
shows is kept, and what is left out is counted. The page is parsed the way a browser parses
it (html5lib follows the HTML standard's tree construction, with scripting on) and each
element's style is worked out from the page's own `<style>` blocks and `style` attributes by
the cascade (tinycss2, cssselect2): what is `display: none`, invisible, transparent, too small
to read, clipped away, pushed off the screen or inside a closed `<details>` is not text a
visitor reads. An independent review found a hand-written parser disagreeing with Chromium in
a dozen ways, each one a way to plant text; `tests/test_webpage.py` keeps those cases.

What this still cannot see: stylesheets the page links to (they are not fetched; the class
names frameworks use for hiding stand in for them), anything a script would change, and text
made unreadable by its colour against the background. The page stays untrusted content
either way: it reaches chat only through the quarantined reader.

Reading a hostile page can cost minutes of CPU in any pure-Python parser (deep nesting is
quadratic), so `read_safely` does it in a child process with a CPU and memory limit, and a
page that costs too much is kept without text rather than read.
"""

# cssselect2 and tinycss2 ship no types: their calls are unknown to the checker in this one
# module.
# pyright: reportMissingTypeStubs=false, reportUnknownMemberType=false
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false

import json
import re
import subprocess
import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any
from xml.etree.ElementTree import Element

import cssselect2
import html5lib
import tinycss2
from html5lib.constants import namespaces
from html5lib.treebuilders import base

from pa_sakha_core.child_env import environment

XHTML = "{http://www.w3.org/1999/xhtml}"
SVG = "{http://www.w3.org/2000/svg}"
VIEW_WIDTH, VIEW_HEIGHT = 1280.0, 720.0  # the visitor's window, for media queries and units
ROOT_PIXELS = 16.0
MIN_PIXELS = 5.0  # text smaller than this cannot be read, as in a PDF (pdftext)
FAR = 999.0  # an offset this far, in pixels, is off the screen
FAINT = 0.01  # opacity at or below this shows nothing
READ_SECONDS = 10  # of CPU a page may cost; the wall clock gets a little more
READ_BYTES = 2 * 1024**3  # of address space
# Elements whose content never shows as text; what is inside the first group is not prose
# someone hid, so it is not counted.
CODE = frozenset("script style head title meta link base".split())
UNSEEN = CODE | frozenset(
    "noscript template iframe object embed canvas audio video select textarea datalist "
    "area param source track".split()
)
BLOCK = frozenset(
    "address article aside blockquote br dd details dialog div dl dt fieldset figcaption "
    "figure footer form h1 h2 h3 h4 h5 h6 header hr li main nav ol p pre section summary "
    "table tbody td tfoot th thead tr ul".split()
)
SVG_TEXT = frozenset({"svg", "g", "a", "text", "tspan", "textPath", "switch"})
# Class names that hide an element in the common frameworks (Tailwind, Bootstrap, WordPress),
# for pages whose stylesheet is a linked file; a class that shows it again on a wide screen
# ("md:block", "d-lg-flex") undoes them.
HIDING_CLASSES = frozenset(
    {"hidden", "invisible", "d-none", "sr-only", "visually-hidden", "screen-reader-text"}
)
_SHOWN_WIDE = re.compile(
    r"(sm|md|lg|xl|2xl):(block|flex|grid|inline|inline-block|inline-flex|table|contents|visible)"
    r"|d-(sm|md|lg|xl)-(block|flex|grid|inline|inline-block|inline-flex|table)"
)
WATCHED = frozenset(
    "display visibility opacity font-size color position left top right bottom text-indent "
    "margin-left margin-top clip clip-path overflow overflow-x overflow-y height max-height "
    "width max-width transform content-visibility".split()
)
GLOBAL = frozenset({"inherit", "initial", "unset", "revert", "revert-layer"})
DISPLAYS = GLOBAL | frozenset(
    "none block inline inline-block flex inline-flex grid inline-grid table inline-table "
    "table-row table-cell table-row-group table-header-group table-footer-group table-column "
    "table-column-group table-caption list-item contents flow-root flow run-in ruby ruby-text "
    "ruby-base math".split()
)
VISIBILITIES = GLOBAL | frozenset({"visible", "hidden", "collapse"})
_AMOUNT = re.compile(r"^\s*(-?\d*\.?\d+(?:e[-+]?\d+)?)\s*([a-z%]*)\s*$")
_VAR = re.compile(r"var\(\s*(--[\w-]+)\s*(?:,([^()]*))?\)")
_CLEAR = re.compile(
    r"transparent|rgba?\([^)]*[,/]\s*0(\.0+)?%?\s*\)|hsla?\([^)]*[,/]\s*0(\.0+)?%?\s*\)"
    r"|#[0-9a-f]{3}0|#[0-9a-f]{6}00"
)
_SCALED_AWAY = re.compile(r"scale(3d|x|y)?\(\s*0(\.0+)?\s*[,)]")
_FEATURE = re.compile(r"\(\s*(min-|max-)?(width|height)\s*:\s*([\d.]+)(px|em|rem)\s*\)")
_RANGE = re.compile(r"\(\s*(width|height)\s*(<=|>=|<|>|=)\s*([\d.]+)(px|em|rem)\s*\)")

Declared = dict[str, str]

# html5lib predates <template>. Without it as a scope boundary an end tag inside a template
# closes an element outside it, which no browser does: `<div hidden><template></div>
# </template>planted</div>` would put the planted text outside the hidden div.
_TEMPLATE = (namespaces["html"], "template")
for _variant, (_elements, _inverted) in list(base.listElementsMap.items()):
    if not _inverted:
        base.listElementsMap[_variant] = (frozenset(_elements | {_TEMPLATE}), _inverted)


class Unreadable(Exception):
    """The page cost too much to read, or the reader failed on it."""


def _applies(media: str) -> bool:
    """Whether a media query list holds for a visitor at a desktop window. A feature this
    does not know is taken to hold."""

    def one(query: str) -> bool:
        words = query.split()
        negated = bool(words) and words[0] == "not"
        holds = True
        for part in re.split(r"\band\b", " ".join(words[1:] if negated else words)):
            part = part.strip().removeprefix("only").strip()
            if not part:
                continue
            if not part.startswith("("):
                holds = holds and part in ("all", "screen")
                continue
            if found := _FEATURE.fullmatch(part):
                limit, axis, number, unit = found.groups()
                wanted = float(number) * (1.0 if unit == "px" else ROOT_PIXELS)
                have = VIEW_WIDTH if axis == "width" else VIEW_HEIGHT
                op = {"min-": ">=", "max-": "<=", None: "="}[limit]
            elif found := _RANGE.fullmatch(part):
                axis, op, number, unit = found.groups()
                wanted = float(number) * (1.0 if unit == "px" else ROOT_PIXELS)
                have = VIEW_WIDTH if axis == "width" else VIEW_HEIGHT
            else:
                continue
            holds = holds and {
                ">=": have >= wanted, "<=": have <= wanted, ">": have > wanted,
                "<": have < wanted, "=": have == wanted,
            }[op]  # fmt: skip
        return holds != negated

    queries = [q.strip() for q in media.lower().split(",")]
    return any(one(q) for q in queries) if any(queries) else True


def _valid(name: str, value: str) -> bool:
    """A browser drops a declaration it cannot parse, so a later invalid one overrides
    nothing. Only the properties whose keywords decide visibility are checked."""
    if "var(" in value:
        return True
    if name == "display":
        return all(word in DISPLAYS for word in value.split()) and bool(value)
    if name == "visibility":
        return value in VISIBILITIES
    if name == "opacity":
        return value in GLOBAL or _AMOUNT.match(value) is not None
    return bool(value)


def declarations(content: Any) -> list[tuple[str, str, bool]]:
    """The declarations of a rule body or a `style` attribute that bear on visibility, and
    every custom property: name, value, whether it is `!important`."""
    kept: list[tuple[str, str, bool]] = []
    for node in tinycss2.parse_blocks_contents(content, skip_comments=True, skip_whitespace=True):
        if node.type != "declaration":
            continue
        custom = node.name.startswith("--")
        if not custom and node.lower_name not in WATCHED:
            continue
        value = " ".join(tinycss2.serialize(node.value).split())
        value = value if custom else _plain(node.value, value)
        name = node.name if custom else node.lower_name
        if custom or _valid(name, value):
            kept.append((name, value, bool(node.important)))
    return kept


def _plain(tokens: Any, serialized: str) -> str:
    """A value as lower-case text; an identifier written with escapes ("n\\6fne") as the
    word it spells."""
    words = [t for t in tokens if t.type not in ("whitespace", "comment")]
    if words and all(t.type == "ident" for t in words):
        return " ".join(t.lower_value for t in words)
    return serialized.lower()


def _rules(nodes: Any, found: list[tuple[Any, list[tuple[str, str, bool]]]]) -> None:
    for node in nodes:
        if node.type == "qualified-rule":
            declared = declarations(node.content)
            if not declared:
                continue
            try:
                selectors = cssselect2.compile_selector_list(node.prelude)
            except cssselect2.SelectorError:
                continue
            found.append((selectors, declared))
        elif node.type == "at-rule" and node.content is not None:
            name = node.lower_at_keyword
            if name == "media" and not _applies(tinycss2.serialize(node.prelude)):
                continue
            if name in ("media", "supports", "layer"):
                inner = tinycss2.parse_rule_list(
                    node.content, skip_comments=True, skip_whitespace=True
                )
                _rules(inner, found)


def _matcher(root: Element) -> cssselect2.Matcher | None:
    """The page's own style rules, from every `<style>` a browser applies."""
    found: list[tuple[Any, list[tuple[str, str, bool]]]] = []
    inert = {
        child
        for tag in ("noscript", "template")
        for holder in root.iter(f"{XHTML}{tag}")
        for child in holder.iter()
    }
    for sheet in root.iter(f"{XHTML}style"):
        if sheet in inert or not _applies(sheet.get("media", "")):
            continue
        parsed = tinycss2.parse_stylesheet(
            sheet.text or "", skip_comments=True, skip_whitespace=True
        )
        _rules(parsed, found)
    if not found:
        return None
    matcher = cssselect2.Matcher()
    for selectors, declared in found:
        for selector in selectors:
            if selector.pseudo_element is None:
                matcher.add_selector(selector, declared)
    return matcher


@dataclass(frozen=True)
class _Style:
    """What an element passes down to what is inside it."""

    invisible: bool = False  # visibility
    size: float = ROOT_PIXELS  # of its text, in pixels
    clear: bool = False  # a transparent text colour
    custom: Mapping[str, str] = field(default_factory=dict[str, str])

    @property
    def shows(self) -> bool:
        return not self.invisible and not self.clear and self.size >= MIN_PIXELS


def _pixels(value: str, size: float) -> float | None:
    """A length in pixels at this font size; None when it is not a plain length."""
    found = _AMOUNT.match(value)
    if found is None:
        return None
    number, unit = float(found.group(1)), found.group(2)
    scale = {
        "": 1.0 if number == 0 else None, "px": 1.0, "pt": 4 / 3, "pc": 16.0, "in": 96.0,
        "cm": 96 / 2.54, "mm": 96 / 25.4, "em": size, "rem": ROOT_PIXELS, "ex": size / 2,
        "ch": size / 2, "vw": VIEW_WIDTH / 100, "vh": VIEW_HEIGHT / 100,
        "vmin": VIEW_HEIGHT / 100, "vmax": VIEW_WIDTH / 100, "%": VIEW_WIDTH / 100,
    }.get(unit)  # fmt: skip
    return None if scale is None else number * scale


def _resolved(value: str, custom: Mapping[str, str]) -> str | None:
    """The value with its var() references filled in; None when one has no value, which
    leaves the property as if it had not been set."""
    for _ in range(8):
        if "var(" not in value:
            return value.lower()
        missing = False

        def fill(match: re.Match[str]) -> str:
            nonlocal missing
            fallback: str | None = match.group(2)
            known = custom.get(match.group(1), fallback)
            if known is None:
                missing = True
                return ""
            return known

        value = _VAR.sub(fill, value)
        if missing:
            return None
    return None


def _cascade(
    element: Element, wrapper: Any, matcher: cssselect2.Matcher | None, parent: _Style
) -> tuple[Declared, Mapping[str, str]]:
    """The declared values that win for this element (author rules by specificity and order,
    then its `style` attribute, `!important` over both) and the custom properties it has."""
    layers: list[Declared] = [{}, {}, {}, {}]  # rules, inline, important rules, important inline
    # Matches come lowest specificity first, then in source order: the last one wins.
    for _, _, _, declared in matcher.match(wrapper) if matcher is not None else ():
        for name, value, important in declared:
            layers[2 if important else 0][name] = value
    for name, value, important in declarations(element.get("style", "")):
        layers[3 if important else 1][name] = value
    won: Declared = {}
    for layer in layers:
        won.update(layer)
    custom = dict(parent.custom)
    custom.update({name: value for name, value in won.items() if name.startswith("--")})
    final: Declared = {}
    for name, value in won.items():
        if name.startswith("--"):
            continue
        filled = _resolved(value, custom)
        if filled is not None and _valid(name, filled):
            final[name] = filled
    return final, custom


def _by_default(element: Element, local: str, parent: Element | None) -> bool:
    """Hidden by the browser's own stylesheet, unless the page sets `display` itself."""
    if local in UNSEEN or "hidden" in element.attrib:
        return True
    if local == "dialog" and "open" not in element.attrib:
        return True
    if local == "input":
        return True
    if parent is not None and parent.tag == f"{XHTML}details" and "open" not in parent.attrib:
        first = parent.find(f"{XHTML}summary")
        return element is not first
    classes = element.get("class", "").lower().split()
    if HIDING_CLASSES.intersection(classes):
        return not any(_SHOWN_WIDE.fullmatch(c) for c in classes)
    return False


def _gone(declared: Declared, by_default: bool, size: float) -> bool:
    """Whether the element and everything in it is off the page, whatever is inside says."""
    display = declared.get("display")
    if display == "none" or (by_default and (display is None or display.startswith("revert"))):
        return True
    if declared.get("content-visibility") == "hidden":
        return True
    opacity = _AMOUNT.match(declared.get("opacity", ""))
    if opacity is not None:
        shown = float(opacity.group(1)) / (100 if opacity.group(2) == "%" else 1)
        if shown <= FAINT:
            return True
    if _SCALED_AWAY.search(declared.get("transform", "")):
        return True
    placed = declared.get("position") in ("absolute", "fixed", "relative", "sticky")
    for name, sign in (("left", -1), ("top", -1), ("right", 1), ("bottom", 1)):
        offset = _pixels(declared.get(name, ""), size)
        if placed and offset is not None and offset * sign >= FAR:
            return True
    for name in ("text-indent", "margin-left", "margin-top"):
        offset = _pixels(declared.get(name, ""), size)
        if offset is not None and offset <= -FAR:
            return True
    clip = re.fullmatch(r"rect\(([^)]*)\)", declared.get("clip", ""))
    if clip is not None and declared.get("position") in ("absolute", "fixed"):
        edges = [_pixels(e, size) for e in re.split(r"[,\s]+", clip.group(1).strip())]
        if len(edges) == 4 and None not in edges:
            top, right, bottom, left = (e or 0.0 for e in edges)
            if right - left <= 1 or bottom - top <= 1:
                return True
    if re.match(r"inset\(\s*(50|100)%|circle\(\s*0", declared.get("clip-path", "")):
        return True
    cut = {declared.get(n) for n in ("overflow", "overflow-x", "overflow-y")} & {"hidden", "clip"}
    if cut:  # a box of no size that cuts off what is in it
        for name in ("height", "max-height", "width", "max-width"):
            extent = _pixels(declared.get(name, ""), size)
            if extent is not None and extent <= 1:
                return True
    return False


def _inherited(declared: Declared, parent: _Style, custom: Mapping[str, str]) -> _Style:
    invisible, size, clear = parent.invisible, parent.size, parent.clear
    match declared.get("visibility"):
        case "hidden" | "collapse":
            invisible = True
        case "visible" | "initial":
            invisible = False
        case _:
            pass
    written = declared.get("font-size")
    if written is not None and written not in GLOBAL:
        found = _AMOUNT.match(written)
        if found is not None and found.group(2) == "%":
            size = parent.size * float(found.group(1)) / 100
        elif (pixels := _pixels(written, parent.size)) is not None:
            size = pixels
    colour = declared.get("color")
    if colour is not None and colour not in ("inherit", "unset", "revert", "revert-layer"):
        clear = _CLEAR.fullmatch(colour) is not None
    return _Style(invisible, size, clear, custom)


def _letters(text: str | None) -> int:
    return sum(not ch.isspace() for ch in text or "")


@dataclass
class _Page:
    parts: list[str] = field(default_factory=list[str])
    hidden: int = 0

    def say(self, text: str | None, shows: bool, counted: bool = True) -> None:
        if not text:
            return
        if shows:
            self.parts.append(text)
        elif counted:
            self.hidden += _letters(text)


def _walk(root: Element, matcher: cssselect2.Matcher | None) -> _Page:
    """Every piece of text with the verdict of the element it sits in, in reading order,
    without recursion: a hostile page nests tens of thousands deep."""
    page = _Page()
    top = cssselect2.ElementWrapper.from_html_root(root)
    # Work to do, last in first out: an element to open, or text to say under a verdict.
    todo: list[tuple[Any, ...]] = [("open", root, top, None, _Style(), False, True)]
    while todo:
        step = todo.pop()
        if step[0] == "say":
            page.say(step[1], step[2], step[3])
            continue
        _, element, wrapper, parent, inherited, gone, counted = step
        namespace, _, local = str(element.tag).rpartition("}")
        html = namespace == XHTML[:-1]
        style, shows = inherited, False
        if not gone:
            if html:
                declared, custom = _cascade(element, wrapper, matcher, inherited)
                gone = _gone(declared, _by_default(element, local, parent), inherited.size)
                style = _inherited(declared, inherited, custom)
                counted = local not in CODE
            elif namespace == SVG[:-1] and local not in SVG_TEXT:
                gone, counted = True, False  # a title, a description, a definition: not prose
        shows = not gone and style.shows
        # Text that sits straight inside a closed <details> shows no more than its children.
        if html and local == "details" and "open" not in element.attrib:
            shows = False
        if html and local in BLOCK:
            page.say("\n", True)
        page.say(element.text, shows, counted)
        after: list[tuple[Any, ...]] = []
        children: Iterator[Any] = wrapper.iter_children()
        for child in element:
            if isinstance(child.tag, str):
                after.append(("open", child, next(children), element, style, gone, counted))
            else:  # a comment or a processing instruction: never shown
                after.append(("say", child.text, False, True))
            after.append(("say", child.tail, shows, counted))
        if html and local in BLOCK:
            after.append(("say", "\n", True, False))
        todo.extend(reversed(after))
    return page


def read(html: str) -> tuple[str, str, int]:
    """The page's title, the text a visitor reads, and how many characters were left out
    because they do not show. Unbounded in time on a hostile page: see `read_safely`."""
    root = html5lib.parse(html, treebuilder="etree", scripting=True)
    page = _walk(root, _matcher(root))
    lines = (" ".join(line.split()) for line in "".join(page.parts).splitlines())
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    title = root.find(f"{XHTML}head/{XHTML}title")
    named = " ".join((title.text or "").split()) if title is not None else ""
    return named, text, page.hidden


def read_safely(html: str, seconds: int = READ_SECONDS) -> tuple[str, str, int]:
    """`read` in a child process that may use `seconds` of CPU and `READ_BYTES` of memory.
    Raises Unreadable when the page costs more or the reader fails."""
    try:
        done = subprocess.run(
            [sys.executable, "-m", "pa_sakha_core.webpage", str(seconds)],
            input=html.encode("utf-8", errors="replace"),
            capture_output=True,
            timeout=seconds + 5,
            check=False,
            env=environment(),
        )
    except subprocess.TimeoutExpired:
        raise Unreadable("the page took too long to read") from None
    if done.returncode != 0:
        raise Unreadable("the page could not be read")
    title, text, hidden = json.loads(done.stdout)
    return str(title), str(text), int(hidden)


def _main() -> None:
    import resource

    seconds = int(sys.argv[1]) if len(sys.argv) > 1 else READ_SECONDS
    resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds))
    resource.setrlimit(resource.RLIMIT_AS, (READ_BYTES, READ_BYTES))
    sys.stdout.write(json.dumps(read(sys.stdin.buffer.read().decode("utf-8", errors="replace"))))


if __name__ == "__main__":
    _main()
