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
_DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text).casefold().translate(_DEVANAGARI_DIGITS)
    return " ".join(re.sub(r"[^\wऀ-ॿ]+|[।॥]", " ", text).split())


def unjoined(token: str) -> str:
    """A Devanagari word without the markers joined to its end, so "सीताको" and "सीतालाई" meet
    "सीता". Taken off until none is left, so that a word and the same word with a marker always
    come out alike, whatever the word ends in ("मामा" and "मामाको"). At least two characters
    stay, never a stem that ends in a halanta ("जम्मा" is not "जम्" with a marker), and never
    one that is itself a marker: uncle, aunt and a name ("काका", "काकी", "काले") all came out
    as "का" and met each other."""
    while True:
        for marker in _JOINED:
            rest = token[: -len(marker)]
            if (
                token.endswith(marker)
                and len(rest) >= 2
                and not rest.endswith("्")
                and rest not in _JOINED
            ):
                token = rest
                break
        else:
            return token


def fold(text: str) -> str:
    """Normalized text with every Devanagari word unjoined: what a name is compared in."""
    return " ".join(unjoined(t) if _DEVANAGARI.match(t) else t for t in normalize(text).split())


def stem(token: str) -> str:
    """Light stemming: English so "lives", "lived" and "living" meet "live", Devanagari by
    taking off joined markers; anything else passes."""
    if _DEVANAGARI.match(token):
        return unjoined(token)
    if not token.isascii() or not token.isalpha():
        return token
    for suffix in _SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 3 and not token.endswith("ss"):
            token = token[: -len(suffix)]
            break
    return token.rstrip("e") if len(token) > 3 else token


def tokens(text: str) -> list[str]:
    return [stem(t) for t in normalize(text).split() if t not in STOPWORDS]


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


def with_relations(words: set[str]) -> set[str]:
    """The words of a question and the other names for the relations among them."""
    return words.union(*(_RELATED.get(w, ()) for w in words))


# A topic asked about in other words than the stored predicate's: "kaam garchu" meets
# "employer", "piunchu" meets "drink preferences". A question names its topic; what the
# fact is about stays in the predicate.
_TOPICS = (
    ("work", "job", "employer", "office", "kaam", "jagir", "काम", "जागिर"),
    ("drink", "piunchu", "piuncha", "piune", "पिउँछु", "पिउँछ", "पिउने"),
)
_TOPIC_WORDS = {
    word: group
    for names in _TOPICS
    for group in [frozenset(t for name in names for t in tokens(name))]
    for word in group
}


def with_topics(words: set[str]) -> set[str]:
    """The words of a question and the other names for the topics among them."""
    return words.union(*(_TOPIC_WORDS.get(word, ()) for word in words))


def is_relation(words: set[str]) -> bool:
    """Whether `words` are a relation and nothing else ("father", "दाइ")."""
    return bool(words) and all(w in _RELATED for w in words)
