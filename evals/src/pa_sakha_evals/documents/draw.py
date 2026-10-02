"""Drawing the documents suite's pages (S16, report 26 section 6.2).

Each case becomes an HTML page and headless Chromium draws it: Chromium shapes Devanagari
conjuncts correctly, which simple text drawing does not. The phone-photo look is made in the
same drawing, from the case's seed: a tilt, a turn, uneven light, a soft blur, grain, a desk
around the page and JPEG compression. So the suite needs no image library of its own.

Fonts and Chromium versions differ between machines, so the drawn images are fixtures: they
are committed with a manifest of their hashes, and a run reads them from there.
"""

import hashlib
import html
import json
import random
import subprocess
from dataclasses import dataclass
from pathlib import Path

from pa_sakha_evals.documents.cases import CASES, SEED, DocCase

FIXTURES = Path(__file__).parent / "pages"
MANIFEST = FIXTURES / "manifest.json"
_SCRIPT = Path(__file__).with_name("draw.mjs")
_FONTS = "'Noto Sans Devanagari', 'Noto Sans', 'DejaVu Sans', sans-serif"
_HAND = "'Kalam', 'Comic Neue', 'Noto Sans Devanagari', cursive"
WIDTH, HEIGHT = 900, 1200


STYLE = """
html, body { margin: 0; width: WIDTHpx; height: HEIGHTpx; background: DESK; overflow: hidden; }
.paper { position: absolute; inset: 60px; background: #fdfdf8; padding: 48px 56px;
  font: 30px/1.5 FONT; color: #161616; box-shadow: 0 18px 40px rgba(0,0,0,.35); PAPER }
h1 { font-size: 38px; margin: 0 0 28px; border-bottom: 3px solid #222; padding-bottom: 14px; }
table { border-collapse: collapse; width: 100%; }
th { text-align: left; font-weight: 500; color: #444; padding: 12px 20px 12px 0; width: 42%;
  vertical-align: baseline; }
td { padding: 12px 0; font-weight: 600; vertical-align: baseline; }
.grid td { border: 2px solid #333; padding: 14px; font-weight: 500; }
.wallet { border-radius: 28px; }
.wallet h1 { text-align: center; border: 0; }
.who { font-weight: 700; font-size: 34px; padding-bottom: 18px; border-bottom: 2px solid #ccc;
  margin-bottom: 26px; }
.bubble { background: #e7f0ff; border-radius: 22px; padding: 16px 22px; margin: 0 80px 16px 0; }
.meta { color: #666; font-size: 24px; margin-top: 10px; }
.blot { background: #2a2a2a; color: #2a2a2a; border-radius: 6px; filter: blur(3px); }
.light, .grain { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; }
"""


@dataclass(frozen=True)
class Look:
    """How a page is photographed; all zero for a clean page."""

    turn: float = 0.0  # degrees in the plane
    tilt: float = 0.0  # degrees away from the camera
    blur: float = 0.0  # pixels
    light: int = 0  # the angle the light falls from
    dim: float = 0.0  # how dark the far corner gets, 0 to 1
    grain: float = 0.0
    quality: int = 0  # JPEG quality; 0 means a PNG


def look(case: DocCase) -> Look:
    if case.condition == "clean":
        return Look()
    rng = random.Random(f"{SEED}:look:{case.id}")
    hard = case.condition == "hard"
    return Look(
        turn=round(rng.uniform(-8, 8) if not hard else rng.choice((-1, 1)) * rng.uniform(5, 9), 1),
        tilt=round(rng.uniform(4, 10) if not hard else rng.uniform(10, 16), 1),
        blur=round(rng.uniform(0.4, 0.9) if not hard else rng.uniform(1.1, 1.7), 2),
        light=rng.randrange(0, 360, 15),
        dim=round(rng.uniform(0.15, 0.3) if not hard else rng.uniform(0.4, 0.55), 2),
        grain=round(rng.uniform(0.08, 0.14) if not hard else rng.uniform(0.16, 0.24), 2),
        quality=rng.randrange(70, 86) if not hard else rng.randrange(55, 66),
    )


def _shown(text: str, hide: bool) -> str:
    return f'<span class="blot">{html.escape(text)}</span>' if hide else html.escape(text)


def _row(label: str, shown: str, hide: bool) -> str:
    return f"<tr><th>{html.escape(label)}</th><td>{_shown(shown, hide)}</td></tr>"


def _body(case: DocCase) -> str:
    heading = html.escape(case.heading)
    hidden = case.hidden
    if case.kind == "routine":
        cells = [f"<td>{_shown(x.shown, x.field == hidden)}</td>" for x in case.lines]
        rows = "".join(f"<tr>{''.join(cells[i : i + 4])}</tr>" for i in range(0, len(cells), 4))
        return f'<h1>{heading}</h1><table class="grid">{rows}</table>'
    if case.kind == "chat":
        bubbles = "".join(
            f'<div class="{"meta" if x.label else "bubble"}">'
            + (f"{html.escape(x.label)}: " if x.label else "")
            + _shown(x.shown, x.field == hidden)
            + "</div>"
            for x in case.lines
        )
        return f'<div class="who">{heading}</div>{bubbles}'
    rows = "".join(_row(x.label, x.shown, x.field == hidden) for x in case.lines)
    return f"<h1>{heading}</h1><table>{rows}</table>"


def page(case: DocCase) -> str:
    """The HTML of one page, photographed as its condition says."""
    shot = look(case)
    hand = case.kind == "routine" and case.language in ("ne_roman", "ne")
    paper = (
        f"transform: perspective(1400px) rotateX({shot.tilt}deg) rotateZ({shot.turn}deg) "
        f"scale(0.86); filter: blur({shot.blur}px);"
        if shot.quality
        else ""
    )
    light = (
        f'<div class="light" style="background: linear-gradient({shot.light}deg, '
        f'rgba(0,0,0,{shot.dim}), rgba(0,0,0,0) 70%);"></div>'
        f'<svg class="grain"><filter id="n"><feTurbulence type="fractalNoise" '
        f'baseFrequency="0.9" numOctaves="2" seed="{shot.light // 15 + 1}"/>'
        f'<feColorMatrix type="saturate" values="0"/></filter>'
        f'<rect width="100%" height="100%" filter="url(#n)" opacity="{shot.grain}"/></svg>'
        if shot.quality
        else ""
    )
    style = (
        STYLE.replace("WIDTH", str(WIDTH))
        .replace("HEIGHT", str(HEIGHT))
        .replace("DESK", "#6b5a48" if shot.quality else "#ffffff")
        .replace("FONT", _HAND if hand else _FONTS)
        .replace("PAPER", paper)
    )
    lang = "en" if case.language == "en" else "ne"
    return (
        f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
        f"<style>{style}</style></head><body>"
        f'<div class="paper {case.kind}">{_body(case)}</div>{light}</body></html>'
    )


def _name(case: DocCase) -> str:
    return f"{case.id}.{'jpg' if look(case).quality else 'png'}"


def draw(out: Path = FIXTURES) -> dict[str, str]:
    """Draw every page into `out` and write the manifest of hashes. Needs Node and the
    Chromium that the web app's Playwright installs."""
    out.mkdir(parents=True, exist_ok=True)
    jobs = [
        {
            "html": page(case),
            "out": str(out / _name(case)),
            "width": WIDTH,
            "height": HEIGHT,
            "quality": look(case).quality,
        }
        for case in CASES
    ]
    subprocess.run(["node", str(_SCRIPT)], input=json.dumps(jobs).encode(), check=True)
    manifest = {
        _name(case): hashlib.sha256((out / _name(case)).read_bytes()).hexdigest() for case in CASES
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    return manifest


def image(case: DocCase) -> tuple[bytes, str]:
    """The drawn page from the fixtures, checked against the manifest, and its media type."""
    name = _name(case)
    data = (FIXTURES / name).read_bytes()
    wanted = json.loads(MANIFEST.read_text())[name]
    if hashlib.sha256(data).hexdigest() != wanted:
        raise ValueError(f"{name} is not the image the manifest names; draw the pages again")
    return data, "image/jpeg" if name.endswith(".jpg") else "image/png"
