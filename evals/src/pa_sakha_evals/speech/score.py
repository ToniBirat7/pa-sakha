"""Word and character error rates for Nepali, Hindi and code-mixed transcripts.

Normalisation removes differences that do not change meaning for Sakha: case, punctuation
(including the danda), Devanagari digits, nukta, chandrabindu versus anusvara, and zero-width
joiners. Script differences are not normalised: a Latin transcript of Devanagari speech is
only correct against a romanised reference.
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_FOLD = str.maketrans({"़": None, "ँ": "ं", "‌": None, "‍": None})


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    # Decompose precomposed nukta letters (like "फ़"), then drop the nukta and fold marks.
    text = unicodedata.normalize("NFD", text).translate(_FOLD)
    text = unicodedata.normalize("NFC", text).casefold().translate(_DEVANAGARI_DIGITS)
    return " ".join(re.sub(r"[^\wऀ-ॿ]+|[।॥]", " ", text).split())


def _distance(ref: Sequence[str], hyp: Sequence[str]) -> int:
    previous = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, start=1):
        current = [i]
        for j, h in enumerate(hyp, start=1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (r != h)))
        previous = current
    return previous[-1]


@dataclass(frozen=True)
class Errors:
    wer: float
    cer: float
    reference: str  # the reference that matched best


def error_rates(refs: Sequence[str], hypothesis: str) -> Errors:
    """WER and CER against the closest reference (by CER)."""
    hyp = normalize(hypothesis)
    best: Errors | None = None
    for ref in refs:
        norm = normalize(ref)
        words = norm.split()
        chars = norm.replace(" ", "")
        cer = _distance(chars, hyp.replace(" ", "")) / max(len(chars), 1)
        wer = _distance(words, hyp.split()) / max(len(words), 1)
        if best is None or cer < best.cer:
            best = Errors(wer=wer, cer=cer, reference=ref)
    assert best is not None, "a prompt needs at least one reference"
    return best
