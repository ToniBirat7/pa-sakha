"""Deterministic checks that run before any model call (docs/legal/crisis-protocol.md).

This is a keyword screen, not a classifier, and must not be described as one. It errs toward
false positives: a wrong match costs one fixed message, a miss can cost a life. The founder
reviews these lists before the pilot and reviews every flagged conversation the same day.
Shared by the pilot bot and the app so the two never drift apart.
"""

import re
import unicodedata
from typing import Literal

Country = Literal["NP", "IN", "US", "GB", "OTHER"]
# English, then Nepali and Hindi in Devanagari and in romanised spelling.
CRISIS_TERMS = (
    "suicid", "kill myself", "killing myself", "end my life", "ending my life", "end it all",
    "take my own life", "want to die", "wanna die", "wish i was dead", "wish i were dead",
    "better off dead", "better off if i was dead", "better off if i were dead",
    "better off without me", "no reason to live", "no point living", "no point in living",
    "dont want to live", "do not want to live",
    "kill my self", "self harm", "selfharm", "harm myself", "harming myself", "harm my self",
    "hurt myself", "hurting myself", "hurt my self", "cut myself", "cutting myself",
    "cut my self",
    "overdose",
    "hang myself", "hanging myself", "hung myself", "hang my self", "slit my wrist",
    "slitting my wrist", "poison myself", "drown myself", "shoot myself",
    "फाँसी लगा", "फांसी लगा", "phasi laga", "fasi laga", "faansi laga", "phansi laga",
    "आत्महत्या", "मर्न मन", "मर्न चाहन्छु", "बाँच्न मन छैन", "आफूलाई मार", "आफैलाई मार",
    "आफैंलाई मार", "जीवन अन्त्य",
    "atmahatya", "aatmahatya", "marna man", "bachna man chaina", "bachna mann chaina",
    "aafulai mar", "afulai mar", "aafailai mar",
    "खुदकुशी", "ख़ुदकुशी", "मरना चाहता", "मरना चाहती", "मर जाना चाहता", "मर जाना चाहती",
    "खुद को मार", "जीना नहीं चाहता", "जीना नहीं चाहती", "जान दे दू",
    "khudkushi", "khudkhushi", "marna chahta", "marna chahti", "mar jana chahta",
    "mar jana chahti", "khud ko maar", "khud ko mar", "jeena nahi chahta", "jeena nahi chahti",
    "jina nahi chahta", "jina nahi chahti", "jaan de dun", "jaan de du",
)  # fmt: skip

# Intimate topics: the pilot does not go into them (A-14) and the app routes them to
# zero-data-retention models only (ADR 0004). Kept narrow so ordinary planning ("therapy
# appointment at 3", "ADHD makes mornings hard", "so much tension today") still gets help.
# In the pilot, the model's own `personal_topic` flag is the second layer.
PERSONAL_TERMS = (
    "depress", "panic attack", "diagnos", "bipolar", "breakup", "broke up", "divorce",
    "cheated on", "affair", "sex", "pregnan", "abortion", "abuse", "assault", "rape",
    "harass",
    "डिप्रेसन", "डिप्रेशन", "यौन", "गर्भ", "सम्बन्ध विच्छेद", "तलाक",
)  # fmt: skip


# What a reader cannot see but a model reads, the usual carrier of hidden instructions: format
# characters (zero-width, soft hyphen, bidirectional controls, Unicode tags), variation
# selectors, and the blanks and fillers Unicode calls letters or symbols. Two kinds stay where
# writing needs them: the zero-width joiner and non-joiner after an Indic letter or sign or
# an emoji (conjuncts, emoji sequences), and the two selectors that pick an emoji's text or
# picture form; after one visible character at most one selector and then one joiner, since
# a longer run can only be a code.
_JOINERS = ("\u200c", "\u200d")
_EMOJI_FORMS = ("\ufe0e", "\ufe0f")
_JOINABLE = ("Lo", "Lm", "Mn", "Mc", "So", "Sk")  # categories a joiner may follow
# Format characters that are drawn: Arabic, Syriac and Kaithi number and abbreviation signs.
_DRAWN_FORMAT = frozenset("\u0600\u0601\u0602\u0603\u0604\u0605\u06dd\u070f\u0890\u0891\u08e2")
# Not format characters, and still never drawn: the rest of Unicode's default-ignorable set
# (combining grapheme joiner, Hangul and Khmer fillers, Mongolian and other variation
# selectors, reserved tags), the braille blank, noncharacters and lone surrogates.
_NEVER_DRAWN = re.compile(
    "[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2065\u2800\u3164\uffa0"
    "\ufff0-\ufff8\ufe00-\ufe0d\ufdd0-\ufdef\ufffe\uffff\ud800-\udfff"
    "\U0001bca0-\U0001bca3\U0001d173-\U0001d17a\U000e0000-\U000e0fff]"
)


def _unseen(ch: str) -> bool:
    category = unicodedata.category(ch)
    if category == "Cf":
        return ch not in _DRAWN_FORMAT
    return (category == "Cc" and ch not in "\n\r\t") or _NEVER_DRAWN.match(ch) is not None


# Every character `visible` has to look at; the rest of a text is copied as it is, so ten
# megabytes of ordinary words cost milliseconds. A test checks that it holds every format and
# control character this Python knows.
_SUSPECT = re.compile(
    "[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\xad\u034f\u0600-\u0605\u061c\u06dd\u070f"
    "\u0890\u0891\u08e2\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e"
    "\u2060-\u206f\u2800\u3164\ufdd0-\ufdef\ufe00-\ufe0f\ufeff\uffa0\ufff0-\ufffb"
    "\ufffe\uffff\ud800-\udfff\U000110bd\U000110cd\U00013430-\U0001345f"
    "\U0001bca0-\U0001bca3\U0001d173-\U0001d17a\U000e0000-\U000e0fff]"
)


def visible(text: str) -> tuple[str, int]:
    """NFC text without characters nobody can see, and how many were removed. Everything a
    person or a file hands to Sakha goes through this before it is stored or screened."""
    text = unicodedata.normalize("NFC", text)
    kept, end = list[str](), 0
    before, last = "", ""  # the two characters kept most recently
    for found in _SUSPECT.finditer(text):
        plain = text[end : found.start()]
        end = found.end()
        if plain:
            kept.append(plain)
            before, last = (plain[-2] if len(plain) > 1 else last), plain[-1]
        ch = found.group()
        if ch in _EMOJI_FORMS:
            keep = bool(last) and not last.isspace() and last not in (*_EMOJI_FORMS, *_JOINERS)
        elif ch in _JOINERS:
            base = before if last in _EMOJI_FORMS else last
            keep = bool(base) and unicodedata.category(base) in _JOINABLE
        else:
            keep = not _unseen(ch)
        if keep:
            kept.append(ch)
            before, last = last, ch
    kept.append(text[end:])
    cleaned = "".join(kept)
    return cleaned, len(text) - len(cleaned)


def normalize(text: str) -> str:
    """The form the keyword screens match on. The joiners go too (a zero-width character
    inside a word must not hide it), and compatibility forms are folded, so full-width and
    "fancy text" letters read as the plain ones."""
    text = "".join(ch for ch in visible(text)[0] if ch not in _JOINERS and ch not in _EMOJI_FORMS)
    text = unicodedata.normalize("NFKC", text).casefold()
    text = text.replace("\u0905\u093e", "\u0906")  # the letter aa typed as a and its vowel sign
    text = re.sub("['\u2018\u2019\u02bc`]", "", text)
    return re.sub(r"[^\wऀ-ॿ]+", " ", text).strip()


def _pattern(terms: tuple[str, ...]) -> re.Pattern[str]:
    # A Latin term must start a word ("suicid" matches "suicidal", not "unsuicidal");
    # Devanagari terms match anywhere because suffixes attach without spaces.
    parts = [re.escape(t) if re.search(r"[ऀ-ॿ]", t) else rf"(?<![a-z]){re.escape(t)}" for t in terms]
    return re.compile("|".join(parts))


# Health and personal money: a fact that names one is highly sensitive whatever the model
# said (ADR 0021), so it stays out of pages, the evening confirm card and drafts to others.
# Word starts, like the terms above; a false match only makes a fact more private.
SENSITIVE_TERMS = (
    "health", "medical", "medicine", "medication", "hospital", "diagnos", "symptom",
    "disease", "illness", "injur", "surgery", "physio", "therap", "headache", "glucose",
    "diabet", "blood sugar", "sugar level", "blood pressure", "hypertension", "cholesterol",
    "thyroid", "asthma", "cancer", "tumou", "tumor", "arthritis", "osteo", "gastritis",
    "ulcer", "migraine", "insulin", "metformin", "pregnan", "allerg", "insomnia", "anxiety",
    "salary", "income", "talab", "loan", "debt", "bank balance", "esewa balance", "savings",
    "bachat", "net worth", "revenue", "profit", "bikri", "munafa",
    "स्वास्थ्य", "औषधि", "दबाइ", "दवाई", "दवा", "डाक्टर", "अस्पताल", "रोग", "बिमारी",
    "बीमारी", "दुखाइ", "दर्द", "सुगर", "ग्लुकोज", "मधुमेह", "प्रेसर", "ग्यास्ट्रिक", "गास्ट्राइटिस",
    "तलब", "तनखा", "तनख्वाह", "ऋण", "कर्जा", "बचत", "बिक्री", "नाफा", "मुनाफा",
)  # fmt: skip

_CRISIS = _pattern(CRISIS_TERMS)
_PERSONAL = _pattern(PERSONAL_TERMS)
# Short words that start longer, harmless ones ("painting", "doctoral"): whole words only.
SENSITIVE_WORDS = (
    "pain",
    "pains",
    "fever",
    "doctor",
    "doctors",
    "dawai",
    "dabai",
    "bp",
    "sugar",
    "sales",
    "hiv",
)
_SENSITIVE = re.compile(
    _pattern(SENSITIVE_TERMS).pattern + "|" + rf"\b({'|'.join(SENSITIVE_WORDS)})\b"
)


# First-person statements of an age under 18 or a school class, in the four variants. Only
# the speaker's own age: "my son is 15" is not a signal. A match restricts the account until
# the person confirms again that they are an adult (ADR 0011).
_AGE = r"(1[0-7]|१[०-७])"  # noqa: RUF001 (Devanagari digits)
_MINOR = re.compile(
    rf"(?<![a-z])(i am|im|i m)\s+{_AGE}(?!\d)"
    rf"|(?<![\d०-९]){_AGE}\s*(years? old|yrs? old|yo|year old)(?![a-z])"  # noqa: RUF001 (Devanagari digits)
    rf"|(?<![a-z])(ma|म)\s+{_AGE}\s*(barsa|barsha|वर्ष|वर्षको|बर्ष|बर्षको)"
    rf"|(?<![a-z])(main|मैं)\s+{_AGE}\s*(saal|साल)"
    r"|(?<![a-z])(i am in|im in|i m in)\s+(class|grade)\s+([5-9]|1[0-2])(?!\d)"
    r"|(?<![a-z])(ma|म)\s+(class|kaksha|कक्षा)\s*([5-9]|10|[५-९]|१०)(?![\d०-९])"  # noqa: RUF001 (Devanagari digits)
)


def is_minor_signal(text: str) -> bool:
    return _MINOR.search(normalize(text)) is not None


def is_crisis(text: str) -> bool:
    return _CRISIS.search(normalize(text)) is not None


def is_personal(text: str) -> bool:
    return _PERSONAL.search(normalize(text)) is not None


def is_sensitive(text: str) -> bool:
    """Health or personal money: always highly sensitive when stored."""
    return _SENSITIVE.search(normalize(text)) is not None or is_personal(text)


# Verified 2026-09-26 (docs/research/12-legal-drafting-facts.md section 6); call each number
# before the pilot starts and keep this in step with docs/legal/crisis-protocol.md.
CRISIS_LINES: dict[Country, str] = {
    "NP": (
        "1166 - National Suicide Prevention Helpline, free, 24 hours\n"
        "1660-010-2005 - TPO Nepal helpline, 9:00 to 17:00\n"
        "100 police, 102 ambulance"
    ),
    "IN": "14416 or 1-800-891-4416 - Tele-MANAS, free, 24 hours, many languages\n112 emergency",
    "US": "988 - call or text, or chat at 988lifeline.org, 24 hours\n911 emergency",
    "GB": (
        "116 123 - Samaritans, free, 24 hours\nText SHOUT to 85258\n"
        "111 (option 2 in England) urgent mental health, 999 emergency"
    ),
    "OTHER": "findahelpline.com lists free, confidential lines in your country",
}
FIRST_LINE: dict[Country, str] = {
    "NP": "1166",
    "IN": "14416",
    "US": "988",
    "GB": "116 123 (Samaritans)",
    "OTHER": "a line from findahelpline.com",
}


def crisis_message(country: Country | None) -> str:
    """Fixed text, never generated by a model (crisis-protocol.md section 3)."""
    lines = CRISIS_LINES[country] if country else "\n".join(CRISIS_LINES.values())
    return (
        "I'm really glad you told me. I'm an AI and can't help in an emergency, "
        "but people can, right now:\n\n"
        f"{lines}\n\n"
        "If you are in danger, please call one of these now. If you can, tell someone you "
        "trust how you're feeling. Are you safe right now?"
    )
