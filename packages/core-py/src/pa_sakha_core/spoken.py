"""A spoken answer matched to one of a card's options on the server (report 53 section 4,
step 2.3 of the evening replan of 2026-11-07), so every client shares one reading of "the
second one", "dosro", "दोस्रो" or an option's own words across scripts. The match is shown on
the card before it is claimed; the client sends the answer. Nothing here calls a model.
"""

import re
from collections.abc import Sequence

from pa_sakha_core.memory.text import normalize, phonetic_fold

# Words around a position that say nothing of it: "the first one", "option 2", "number dui",
# "dosro wota", "please pick the second".
_FILLER = frozenset(
    "the a an option options number choice choices vikalp नम्बर विकल्प wota वटा ko please "
    "pick choose select go with take i want malai gara garnus garnuhos hai ni chhan छान्नुहोस् "
    "गर गर्नुस् गर्नुहोस् it that lai le ma ka ki sanga sang लाई ले मा का की सँग".split()
)
_POSITIONS: tuple[frozenset[str], ...] = (
    frozenset("1 १ one first pahilo pahila pehla pehli ek पहिलो पहिला प्रथम एक".split()),
    frozenset("2 २ two second dosro dusra doosra dui do दोस्रो दुसरा दूसरा दुई दो".split()),
    frozenset("3 ३ three third tesro tisra teesra tin teen तेस्रो तीसरा तिसरा तीन".split()),
    frozenset("4 ४ four fourth chautho chautha char chaar चौथो चौथा चार".split()),
    frozenset(
        "5 ५ five fifth pachau panchau paanchau pach paanch panch पाँचौं पाँचौ पाचौ पाँच पांच".split()
    ),
)
_LAST = frozenset("last antim aakhiri akhiri अन्तिम आखिरी".split())
# A yes on a card with one option picks it; on any other card it picks nothing.
_YES = frozenset("yes yeah yep ok okay ho हो huncha hunchha हुन्छ thik ठीक thikcha ठिक".split())
_MARKS = re.compile(r"[.,?!।:;\"'()\[\]{}-]+")


def _clean(text: str) -> str:
    return normalize(_MARKS.sub(" ", text))


def spoken_choice(words: str, options: Sequence[str]) -> str | None:
    """The option `words` chose, or None when none or more than one fits: an option's own
    words; a position in English, romanised Nepali or Devanagari ("the first one", "dosro",
    "नम्बर ३", "last"); a yes on a card with one option; then the words and an option read
    alike across scripts by their phonetic keys (`memory.text.phonetic_fold`), whole words
    only, so "No" is not inside "not now"."""
    said = _clean(words)
    if not said or not options:
        return None
    cleaned = [(o, _clean(o)) for o in options]
    exact = [o for o, c in cleaned if c and c == said]
    if len(exact) == 1:
        return exact[0]
    tokens = [t for t in said.split() if t not in _FILLER]
    if len(tokens) > 1:  # "the first one", "last one", "the one with the bill"
        tokens = [t for t in tokens if t != "one"]
    if (len(tokens) == 1 and tokens != ["one"]) or said == "one":  # "the one" says nothing
        (token,) = tokens
        for i, names in enumerate(_POSITIONS):
            if token in names:
                return options[i] if i < len(options) else None
        if token in _LAST:
            return options[-1]
        if token in _YES and len(options) == 1:
            return options[0]
    folded = phonetic_fold(" ".join(tokens) or said)
    if not folded:
        return None
    keys = [(o, phonetic_fold(c)) for o, c in cleaned]
    alike = [o for o, k in keys if k and k == folded]
    if len(alike) == 1:
        return alike[0]
    padded = f" {folded} "
    within = [
        o
        for o, k in keys
        if k and (f" {k} " in padded or (len(folded) >= 3 and padded.strip() in k.split()))
    ]
    if len(within) == 1:
        return within[0]
    wanted = [t for t in folded.split() if len(t) >= 3]
    if wanted:
        covered = [o for o, k in keys if all(t in k.split() for t in wanted)]
        if len(covered) == 1:
            return covered[0]
    return None
