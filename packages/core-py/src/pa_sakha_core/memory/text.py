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
    "ko ma le lai ho xa cha chha ke kahile kaha kun mero hami timi sanga dekhi bata samma "
    "hai ka ki kya mein se kab kahan mera meri mere main "
    "को मा ले लाई हो छ र के कहिले कहाँ कुन मेरो म सँग संग बाट देखि सम्म हरू हरु "
    "है का की के क्या में से कब मेरा मेरी मैं".split()
)
_SUFFIXES = ("ings", "ing", "ed", "es", "s")  # "ings" first: "mornings" meets "morning"
# Nepali writes its case markers and its plural onto the word ("सीताको", "घरमा", "साथीहरूलाई"),
# so the word a fact was stored under is the start of the word a question uses. Longest first.
_JOINED = (
    "हरूको",
    "हरुको",
    "देखि",
    "सम्म",
    "लाई",
    "बाट",
    "सँग",
    "संग",
    "हरू",
    "हरु",
    "को",
    "का",
    "की",
    "ले",
    "मा",
)
# Single-syllable markers that are also valid stems in family words and names ("काका", "काकी",
# "काले", "मामा", "कामा"): unjoining never leaves one of these alone as the stem. Multi-character
# postpositions ("सँग", "बाट", "देखि") are not family stems, so compound case endings like
# "सँगको" unjoin to "सँग" and then filter out through STOPWORDS.
_SHORT_MARKERS = frozenset(("को", "का", "की", "ले", "मा"))
# Romanised Nepali words ending in a pronounced "-e" ("ए") that the English silent-"e" rule must
# not strip ("baje" is बजे, not "baj").
_ROMANISED_E = frozenset(
    (
        "baje",
        "gate",
        "bhare",
        "garne",
        "aaune",
        "jane",
        "khane",
        "bhane",
        "kale",
        "rame",
        "pahile",
        "ahile",
        "kahile",
        "maile",
        "timile",
        "usle",
        "hamile",
        "manche",
    )
)
_DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def has_devanagari(text: str) -> bool:
    """True when the text contains any Devanagari character."""
    return bool(_DEVANAGARI.search(text))


def across_scripts(a: str, b: str) -> bool:
    """True when one word is Devanagari and the other is not: a phonetic key only joins words
    written in different scripts, because two Latin words that fold alike ("may", "Maya") are
    different words."""
    return has_devanagari(a) != has_devanagari(b)


_DEVA_VOWELS = {
    "अ": "a",
    "आ": "a",
    "इ": "i",
    "ई": "i",
    "उ": "u",
    "ऊ": "u",
    "ऋ": "ri",
    "ए": "e",
    "ऐ": "ai",
    "ओ": "o",
    "औ": "au",
}
_DEVA_MATRAS = {
    "ा": "a",
    "ि": "i",
    "ी": "i",
    "ु": "u",
    "ू": "u",
    "ृ": "ri",
    "े": "e",
    "ै": "ai",
    "ो": "o",
    "ौ": "au",
}
_DEVA_CONSONANTS = {
    "क": "k",
    "ख": "k",
    "ग": "g",
    "घ": "g",
    "ङ": "ng",
    "च": "c",
    "छ": "c",
    "ज": "j",
    "झ": "j",
    "ञ": "n",
    "ट": "t",
    "ठ": "t",
    "ड": "d",
    "ढ": "d",
    "ण": "n",
    "त": "t",
    "थ": "t",
    "द": "d",
    "ध": "d",
    "न": "n",
    "प": "p",
    "फ": "p",
    "ब": "b",
    "भ": "b",
    "म": "m",
    "य": "y",
    "र": "r",
    "ल": "l",
    "ळ": "l",
    "व": "b",
    "श": "s",
    "ष": "s",
    "स": "s",
    "ह": "h",
}
_ASPIRATED_DIGRAPHS = (
    ("chh", "c"),
    ("ch", "c"),
    ("sh", "s"),
    ("kh", "k"),
    ("gh", "g"),
    ("jh", "j"),
    ("th", "t"),
    ("dh", "d"),
    ("ph", "p"),
    ("bh", "b"),
)
_LONG_VOWELS = (("aa", "a"), ("ee", "i"), ("ii", "i"), ("oo", "u"), ("uu", "u"))
_DEDUP = re.compile(r"(.)\1+")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text).casefold().translate(_DEVANAGARI_DIGITS)
    return " ".join(re.sub(r"[^\wऀ-ॿ]+|[।॥]", " ", text).split())


def unjoined(token: str) -> str:
    """A Devanagari word without the markers joined to its end, so "सीताको" and "सीतालाई" meet
    "सीता". Taken off until none is left, so that a word and the same word with a marker always
    come out alike, whatever the word ends in ("मामा" and "मामाको"). At least two characters
    stay, never a stem that ends in a halanta ("जम्मा" is not "जम्" with a marker), and never
    a short single-syllable marker: uncle, aunt and a name ("काका", "काकी", "काले") all came out
    as "का" and met each other."""
    while True:
        for marker in _JOINED:
            rest = token[: -len(marker)]
            if (
                token.endswith(marker)
                and len(rest) >= 2
                and not rest.endswith("्")
                and rest not in _SHORT_MARKERS
            ):
                token = rest
                break
        else:
            return token


def fold(text: str) -> str:
    """Normalized text with every Devanagari word unjoined: what a name is compared in."""
    return " ".join(unjoined(t) if _DEVANAGARI.match(t) else t for t in normalize(text).split())


def _romanise_devanagari(token: str) -> str:
    """One-way romanisation of an unjoined Devanagari token by the fixed consonant/vowel table."""
    out: list[str] = []
    n = len(token)
    for i, ch in enumerate(token):
        if ch in _DEVA_VOWELS:
            out.append(_DEVA_VOWELS[ch])
        elif ch in _DEVA_MATRAS:
            out.append(_DEVA_MATRAS[ch])
        elif ch in _DEVA_CONSONANTS:
            out.append(_DEVA_CONSONANTS[ch])
            j = i + 1
            while j < n and token[j] == "़":
                j += 1
            if j < n and (token[j] in _DEVA_MATRAS or token[j] == "्"):
                continue
            if j < n and any(c in _DEVA_CONSONANTS or c in _DEVA_VOWELS for c in token[j:]):
                out.append("a")
        elif ch in "ंँ":  # anusvara and chandrabindu: romanised Nepali writes both "n" (gaun)
            out.append("n")
    return "".join(out)


def phonetic_key(token: str, *, strict: bool = False) -> str:
    """One-way fold from Devanagari or Latin to a canonical Latin phonetic key (A25).

    Devanagari is unjoined and romanised by a fixed table; both scripts then drop aspiration,
    vowel length and post-consonant inherent/long 'a' (preserving initial 'a' and diphthongs
    'ai'/'au') so 'माया', 'maya' and 'maayaa' meet, and 'मिटिङ' meets 'meeting'. Never converts
    Latin to Devanagari. `strict` keeps a word-final 'a', for deciding that two names are one
    person: "Ram" and "Rama" (राम, रमा) are two people, so only `strict` keys may merge them."""
    s = unicodedata.normalize("NFC", token).casefold().translate(_DEVANAGARI_DIGITS).strip()
    if not s or s.isdigit():
        return s
    if _DEVANAGARI.search(s):
        s = _romanise_devanagari(unjoined(s))
    else:
        if s.endswith("ings") and len(s) > 6:
            s = s[:-1]
        elif s.endswith("s") and not s.endswith("ss") and len(s) > 4:
            s = s[:-1]
    for src, dst in _ASPIRATED_DIGRAPHS:
        s = s.replace(src, dst)
    s = s.replace("v", "b").replace("w", "b").replace("f", "p")
    for src, dst in _LONG_VOWELS:
        s = s.replace(src, dst)
    if len(s) > 1:
        s = s.replace("ai", "E").replace("au", "O")
        tail = "a" if strict and s.endswith("a") else ""
        s = s[0] + s[1 : len(s) - len(tail)].replace("a", "") + tail
        s = s.replace("E", "ai").replace("O", "au")
    return _DEDUP.sub(r"\1", s)


def phonetic_fold(text: str) -> str:
    """Normalized text with every word reduced to its Latin phonetic key."""
    return " ".join(k for t in normalize(text).split() if (k := phonetic_key(t)))


def stem(token: str) -> str:
    """Light stemming: English so "lives", "lived" and "living" meet "live", Devanagari by
    taking off joined markers; romanised Nepali words ending in pronounced '-e' ("baje") stay
    whole; anything else passes."""
    if _DEVANAGARI.match(token):
        return unjoined(token)
    if not token.isascii() or not token.isalpha():
        return token
    if token in _ROMANISED_E or token.endswith(("je", "he")):
        return token
    for suffix in _SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 3 and not token.endswith("ss"):
            token = token[: -len(suffix)]
            break
    if token in _ROMANISED_E or token.endswith(("je", "he")):
        return token
    if len(token) > 3 and token.endswith("y") and token[-2] not in "aeiou":
        return token[:-1] + "i"  # "study", "studies" and "studied" meet as "studi"
    return token.rstrip("e") if len(token) > 3 else token


def tokens(text: str) -> list[str]:
    return [
        s for t in normalize(text).split() if t not in STOPWORDS and (s := stem(t)) not in STOPWORDS
    ]


def indexed_tokens(text: str) -> frozenset[str]:
    """Surface tokens and their prefixed Latin phonetic keys (`~key`), for indexing and matching
    across scripts in retrieval."""
    out: set[str] = set()
    for t in normalize(text).split():
        if t in STOPWORDS:
            continue
        s = stem(t)
        if s in STOPWORDS:
            continue
        out.add(s)
        key = phonetic_key(t)
        if len(key) >= 2:
            out.add(f"~{key}")
    return frozenset(out)


# A relation said in Nepali, romanised or not, meets its English name. The broad English
# words can ask about either sibling; an elder or younger word only asks about its own group.
_RELATIONS = (
    ("brother", "dai", "daju", "bhaiya", "दाइ", "दाजु"),
    ("brother", "bhai", "भाइ"),
    ("sister", "didi", "दिदी"),
    ("sister", "bahini", "bahin", "बहिनी", "बहिनि"),
    ("mother", "mom", "mum", "aama", "amma", "आमा"),
    ("father", "dad", "buwa", "buba", "baba", "बुवा", "बुबा", "बाबा"),
    ("husband", "srimaan", "श्रीमान"),
    ("wife", "srimati", "श्रीमती"),
    ("son", "chora", "choro", "छोरा"),
    ("daughter", "chhori", "chori", "छोरी"),
)
_RELATED = {
    stemmed: group
    for names in _RELATIONS
    for group in [frozenset(stem(w) for w in names)]
    for stemmed in group
    if stemmed not in {"brother", "sister"}
}
for broad, groups in (("brother", _RELATIONS[:2]), ("sister", _RELATIONS[2:4])):
    _RELATED[broad] = frozenset(stem(w) for names in groups for w in names)
_RELATED["bro"] = _RELATED["brother"]


# Everyday words for the same thing, so that a question meets a fact said another way: the boss
# is "my manager", the office is where she "works at", "ghar" is where she "lives in". Kept to
# words that mean the same wherever they are said; anything wider waits for vectors (I14).
_SAME = (
    ("manager", "boss", "supervisor", "hakim", "हाकिम"),
    ("work", "job", "office", "employer", "company", "kaam", "jagir", "काम", "जागिर", "अफिस"),
    ("live", "home", "house", "ghar", "घर"),
    ("doctor", "daktar", "डाक्टर"),
)
_SAME_WORDS = {
    stemmed: group
    for names in _SAME
    for group in [frozenset(stem(w) for w in names)]
    for stemmed in group
}


def with_same_words(words: set[str]) -> set[str]:
    """The words of a question and the everyday words for the same things."""
    return words.union(*(_SAME_WORDS.get(w, ()) for w in words))


# Words by which a question is about the person who asks. They are stop words, since nearly
# every message has one, so a question about her own work would otherwise rank everyone's
# "works at" alike. "main" is left out for the English word.
_FIRST_PERSON = frozenset(
    "i me my mine myself mero meri malai maile mera mere mujhe म मेरो मेरी मेरा मलाई मैले मैं मुझे".split()
)


def asks_about_self(text: str) -> bool:
    """Whether `text` speaks in the first person ("Where do I work?", "Mero gaun kun ho?").
    Romanised "ma" is "I" only as the first word: elsewhere it is mostly "in" ("ghar ma")."""
    said = normalize(text).split()
    return not _FIRST_PERSON.isdisjoint(said) or said[:1] == ["ma"]


def with_relations(words: set[str]) -> set[str]:
    """The words of a question and the other names for the relations among them."""
    return words.union(*(_RELATED.get(w, ()) for w in words))


def is_relation(words: set[str]) -> bool:
    """Whether `words` are a relation and nothing else ("father", "दाइ")."""
    return bool(words) and all(w in _RELATED for w in words)
