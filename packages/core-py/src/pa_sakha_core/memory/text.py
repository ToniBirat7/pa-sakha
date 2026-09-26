"""Tokens for matching memory in Devanagari and Latin script (Nepali, Hindi, English)."""

import re
import unicodedata

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
# Function words and light verbs that carry no memory signal, in the three languages and both
# scripts. Keeping "with", "going" and the like out matters: a shared filler word must not pull
# a sensitive fact into an unrelated answer.
STOPWORDS = frozenset(
    "a about all an and any are as at be been by can could did do does for from get go going "
    "got had has have how i if in into is it just me my of on or please so some tell that the "
    "there this through to up was what when where which who why will with would you your "
    "ko ma le lai ho xa cha chha ke kahile kaha kun mero hami timi "
    "hai ka ki kya mein se kab kahan mera meri mere main "
    "को मा ले लाई हो छ र के कहिले कहाँ कुन मेरो म "
    "है का की के क्या में से कब मेरा मेरी मैं".split()
)
_SUFFIXES = ("ing", "ed", "es", "s")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text).casefold().translate(_DEVANAGARI_DIGITS)
    return " ".join(re.sub(r"[^\wऀ-ॿ]+|[।॥]", " ", text).split())


def stem(token: str) -> str:
    """Light English stemming so "lives", "lived" and "living" meet "live"; other scripts pass."""
    if not token.isascii() or not token.isalpha():
        return token
    for suffix in _SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 3 and not token.endswith("ss"):
            token = token[: -len(suffix)]
            break
    return token.rstrip("e") if len(token) > 3 else token


def tokens(text: str) -> list[str]:
    return [stem(t) for t in normalize(text).split() if t not in STOPWORDS]
