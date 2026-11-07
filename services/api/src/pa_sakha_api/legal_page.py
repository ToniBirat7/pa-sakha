"""The beta's legal pages, served from docs/legal as plain HTML (ADR 0039, replan lane 2.2).

The apps link to them from the notice a person accepts, so what a tester reads is the text in
the repository, cut before its drafting notes. Markdown is rendered with raw HTML off; a link
to another served page is pointed at its route, any other relative link (a research report, an
ADR) keeps its words and loses its address, and outside links get no referrer. Nothing is
fetched from anywhere, and the policy lets the page run no script and sit in no frame.
"""

from functools import cache
from html import escape
from pathlib import Path

from markdown_it import MarkdownIt
from markdown_it.token import Token

DOCS = Path(__file__).parents[4] / "docs" / "legal"
PREFIX = "/v1/legal"
# route name: (file, title)
PAGES = {
    "privacy": ("privacy-policy.md", "Privacy policy"),
    "terms": ("terms-of-service.md", "Terms of use"),
    "ai": ("ai-disclosure.md", "Sakha is an AI"),
    "crisis": ("crisis-protocol.md", "When you are in danger"),
}
_ROUTES = {file: f"{PREFIX}/{name}" for name, (file, _) in PAGES.items()}

CSP = "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"

_STYLE = """
:root {
  --bg: #FBF8F4; --surface: #FFFFFF; --text: #1B1622; --muted: #5E5668; --border: #E7DFD6;
  --accent: #9A4A1F; --quote: #FFF4E0;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #110E1A; --surface: #1A1626; --text: #F1ECF6; --muted: #A9A1B8; --border: #332C45;
    --accent: #F6C06A; --quote: #2A2238;
  }
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--text);
  font: 17px/1.6 system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans", sans-serif;
  padding: max(24px, env(safe-area-inset-top)) max(16px, env(safe-area-inset-right))
    max(32px, env(safe-area-inset-bottom)) max(16px, env(safe-area-inset-left));
}
main { max-width: 68ch; margin: 0 auto; }
nav { display: flex; flex-wrap: wrap; gap: 8px 18px; margin-bottom: 28px; font-size: 15px; }
.mark { font-size: 15px; font-weight: 700; letter-spacing: 0.08em; color: var(--accent); }
h1 { font-size: 28px; line-height: 1.25; text-wrap: balance; margin: 0 0 16px; }
h2 { font-size: 21px; line-height: 1.3; text-wrap: balance; margin: 36px 0 10px; }
h3 { font-size: 18px; margin: 24px 0 8px; }
p, ul, ol { margin: 0 0 14px; }
ul, ol { padding-left: 22px; }
li { margin: 4px 0; }
a { color: var(--accent); text-underline-offset: 3px; }
a:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; border-radius: 4px; }
blockquote {
  margin: 0 0 20px; padding: 12px 16px; background: var(--quote); border-radius: 12px;
  color: var(--muted);
}
blockquote p { margin: 0; }
.beta {
  margin: 0 0 24px; padding: 12px 16px; background: var(--quote); border-radius: 12px;
  color: var(--muted); font-size: 15px;
}
.table {
  overflow-x: auto; margin: 0 0 18px; border: 1px solid var(--border); border-radius: 12px;
}
table { border-collapse: collapse; width: 100%; font-size: 15px; background: var(--surface); }
th, td {
  text-align: left; vertical-align: top; padding: 10px 12px; border-bottom: 1px solid var(--border);
}
tr:last-child td { border-bottom: 0; }
th { color: var(--muted); font-weight: 600; }
code { font: 0.92em ui-monospace, "JetBrains Mono", "Cascadia Mono", monospace; }
"""

BETA = (
    "This is the text for Sakha's closed beta. A lawyer has not reviewed it yet, and it will "
    "change before Sakha opens to everyone."
)

_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<meta name="referrer" content="no-referrer">
<title>{title} - Sakha</title>
<style>{style}</style>
</head>
<body>
<main>
<nav aria-label="Sakha's terms and policies"><span class="mark">SAKHA</span>{nav}</nav>
<p class="beta">{beta}</p>
{body}
</main>
</body>
</html>
"""


def rewrite_links(tokens: list[Token]) -> None:
    """Served pages by route, outside links without a referrer, any other address dropped."""
    for token in tokens:
        if not token.children:
            continue
        kept: list[Token] = []
        dropped: list[bool] = []
        for child in token.children:
            if child.type == "link_open":
                href = str(child.attrGet("href") or "")
                target = _ROUTES.get(href.split("#", 1)[0])
                if target is not None:
                    child.attrSet("href", target)
                elif href.startswith("https://"):
                    child.attrSet("rel", "noreferrer")
                else:
                    dropped.append(True)
                    continue
                dropped.append(False)
            elif child.type == "link_close" and dropped.pop():
                continue
            kept.append(child)
        token.children = kept


def _published(markdown: str) -> str:
    """The text for readers: no drafting notes at the end, and no note to reviewers before the
    first section (the page says what the text is in its own words, `BETA`)."""
    text = markdown.split("\n## Drafting notes", 1)[0]
    head, rule, rest = text.partition("\n## ")
    head = "\n".join(line for line in head.splitlines() if not line.startswith(">"))
    return head + rule + rest


@cache
def render(name: str) -> str | None:
    """The page for a route name, or None when there is no such page."""
    if name not in PAGES:
        return None
    file, title = PAGES[name]
    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    tokens = md.parse(_published((DOCS / file).read_text(encoding="utf-8")))
    rewrite_links(tokens)
    body = md.renderer.render(tokens, md.options, {})
    body = body.replace("<table>", '<div class="table"><table>').replace(
        "</table>", "</table></div>"
    )
    nav = "".join(
        f'<a href="{PREFIX}/{other}">{escape(label)}</a>'
        for other, (_, label) in PAGES.items()
        if other != name
    )
    return _PAGE.format(title=escape(title), style=_STYLE, nav=nav, beta=BETA, body=body)
