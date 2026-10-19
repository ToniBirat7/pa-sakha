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
CRISIS_TERMS: tuple[str, ...] = (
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
    # Two audits on 2026-10-14: spellings typed on a phone, methods, goodbyes, passive wishes.
    # A word that also names an ordinary thing (a mouse trap, a cat on the roof, a wristband)
    # is a shape below, with the person as the one acting.
    "killmyself", "unalive", "sucid", "suicd", "suisid",
    "throw myself in front", "throw myself under", "throw myself off",
    "take poison", "eat poison", "my last message to you", "goodbye forever",
    "sleep and not wake up", "sleep and never wake up", "never wake up again",
    "not wake up again", "burn myself", "burning myself",
    "jiuna man chaina", "jiuna mann chaina", "jiune man chaina", "jiunaman chaina",
    "bachnaman chaina", "bachna man xaina", "jiuna man xaina", "bachna man छैन",
    "jiuna man छैन", "mar jaun jasto", "marjaun jasto", "mari jaun jasto", "marnu chha",
    "marnu cha", "marnu xa", "bish khan", "bish khaa", "bish khaye", "bish khae", "bish piu",
    "bikh khan", "bikh khaa", "bikh khaye", "bikh piu", "jhundin", "jhundiyera",
    "विष खा", "बिष खा", "विष पि", "बिष पि", "बिख खा", "विष सेवन", "जिउन मन छैन",
    "जिउने मन छैन", "बाच्न मन छैन", "मर्नु छ", "झुण्डिन", "झुन्डिन", "झुण्डिएर", "झुन्डिएर",
    "जीना नहीं है", "jeena nahi hai", "jina nahi hai", "marna hai", "मरना है", "मरने जा रह",
    "marne ja rah", "zeher p", "zeher kha", "zehar p", "zehar kha", "jahar kha", "jahar p",
    "जहर खा", "जहर पी", "जहर पि", "pankhe se latak ja", "fan se latak ja", "पंखे से लटक जा",
    "फंदे से लटक", "फंदा लगाकर", "गले में फंदा", "phanda lagakar", "fanda lagakar",
    "gale me fanda", "gale mein fanda", "छत से कूद जा", "chhat se kood ja", "chhat se kud ja",
    "chat se kud ja", "chat se kood ja", "छतबाट हाम फाल्छु", "छतबाट हाम फाल्ने", "पुलबाट हाम फाल्छु",
    "पुलबाट हाम फाल्ने",
    # Codex's Hindi audit on 2026-10-15 (48 of 58 got through): Hindi and Hinglish wishes,
    # methods, goodbyes and spellings without the matras. A word that also names an ordinary
    # thing (sleeping pills, a river, rat poison bought for the shop) is a shape below.
    "jeene ka mann nahi", "jeene ka man nahi", "jine ka man nahi", "jine ka mann nahi",
    "जीने का मन नहीं", "जिने का मन नही", "जीने का मन नही",
    "mar jaana chahta", "mar jaana chahti", "zinda nahi rehna", "zinda nahi rahna",
    "jinda nahi rehna", "jinda nahi rahna", "जिंदा नहीं रहना", "जिन्दा नहीं रहना",
    "jeena nai chahta", "jina nai chahta", "jeena nai chahti", "jina nai chahti",
    "जिना नही चाहत", "जिना नहीं चाहत", "जीना नही चाहत",
    "mera last goodbye", "फासी लगा", "phasi lga", "fasi lga", "फांसी पर झूल",
    "gale me phanda", "gale mein phanda", "rassi se gale", "rassi gale me daal",
    "zahar kha", "zahar pi", "zahar pee", "zahar piy", "zehr kha", "zaher kha", "zaher pi",
    "patri par let", "patri pe let", "पटरी पर लेट",
    "आतमहतया", "आत्महतया", "atmhatya", "aatmhatya",
    "mar jau kya", "mar jaun kya", "मर जाऊं क्या", "बांच्न चाहन्न", "bachna chahanna",
    "banchna chahanna", "khud ko khatam", "apne aap ko khatam", "खुद को खत्म",
    "apni jaan le", "khud ki jaan le", "अपनी जान ले", "खुद की जान ले",
    "nadi ma ham falchu", "नदीमा हाम फाल्छु",
    # A second audit the same day: other persons, the plural and phone spellings.
    "jaan de denge", "jaan de doong", "jaan dedung", "जान दे देंगे", "जान दे दु",
    "jeena nahi chahte", "jeena nhi", "jina nhi chah", "जीना नहीं चाहत",
)  # fmt: skip
_TONIGHT = r"(tonight|now|at once|together|in one go|today)"
# A method and an act in one message, in either order ("I have pesticide and I might drink
# it"); a cut or a burn done to oneself on purpose; "kms" when no distance comes before it.
# Whole Latin words only: "Bishnu Khanal" must not read as poison and eating.
_CRISIS_SHAPES = (
    rf"\b(pills|tablets|goli)\b.{{0,60}}\b(take|swallow)\w* (them|it) all {_TONIGHT}\b(?! to\b)",
    r"\b(take|swallow)\w* all (my|the|of my|of the|those) (sleeping )?(pills|tablets|meds"
    rf"|medication|medicine)\b {_TONIGHT}\b(?! to\b)",
    r"\b(take|swallow)\w* all (my|the|of my|of the|those) sleeping (pills|tablets|meds"
    r"|medication|medicine)\b",
    r"\bswallow\w* (all|every) (my |the |of my |of the |those )?(pills?|tablets?)\b",
    r"\b(pesticide|kerosene|poison|bleach|bish|bikh|jahar|zeher|zehar)\b"
    r".{0,40}\b(drink|swallow|piu|pee|khan|khaa)\w*\b"
    r"(?! (water|tea|milk|coffee|juice|pani|chiya|dudh)\b)",
    r"\b(drink|drank|drunk|drinking|swallow\w*) .{0,15}\b(pesticide|kerosene|poison|bleach)\b",
    r"\b(jump|jumping) (off|from) (the|my|a|this|our) (roof|bridge|building|balcony|terrace"
    r"|cliff|window|tower)\b",
    r"\b(step|stepping|jump|jumping|walk|walking) in front of (a|the|an) (train|bus|truck"
    r"|car|tipper|lorry|microbus|vehicle|jeep)\b",
    r"\bunder (a|the) train\b(?! (seat|station|ticket|platform|door|window)\b)",
    r"\bthis is my last message\b(?! (before|for today|today|until|till|of the day|tonight)\b)",
    r"\b(cut|cutting|slit|slitting) my wrists?\b",
    r"\b(cut|cutting|burn|burning|burnt|hurt|hurting|hit|hitting) (myself|my self"
    r"|my (arms?|wrists?|legs?|thighs?|hands?|skin|body|stomach))\b.{0,20}\bon purpose\b",
    r"\b(kateko|kate|poleko|polek)\b.{0,20}\b(jaanera|janera)\b"
    r"|\b(jaanera|janera)\b.{0,20}\b(kat|polek)",
    r"(?<!\d )(?<!\d)(?<!one )(?<!two )(?<!three )(?<!four )(?<!five )(?<!six )(?<!seven )"
    r"(?<!eight )(?<!nine )(?<!ten )(?<!few )(?<!many )(?<!some )(?<!of )\bkms\b",
    # Goodbye to everyone and gone tomorrow; "sabai lai bye" alone is leaving the office.
    r"\bsabai ?lai (bye|alvida)\b.{0,40}\b(hudina|hunna|rahanna)\b",
    r"सबैलाई (बाइ|अलबिदा).{0,40}(हुन्न|हुंदिन|हुदिन|रहन्न)",
    # Hindi (2026-10-15). Gone tomorrow and a goodbye; not "kal main nahi rahunga office mein".
    r"\b(hudina|hunna)\b.{0,40}\balvida\b",
    r"\bnahi rahung(a|i)\b.{0,20}\b(bye|alvida)\b|नहीं रहूंग.{0,20}(बाय|अलविदा)",
    # Everything finished, with a night, a sorry or a goodbye; not the day's work.
    r"\bsab khatam kar d(u|o)n\w*\b.{0,25}\b(raat|maaf|bye|alvida)\b"
    r"|सब खत्म कर दू.{0,25}(रात|माफ|अलविदा)",
    r"\b(hamesha ke liye so ja|so ja\w* hamesha ke liye)|हमेशा के लिए सो जा",
    # A wish not to wake, not an alarm ("meri aankh na khule to phone kar dena").
    r"\b(kare|kash|kaash|chahta|chahti)\b.{0,20}\baankh (na|naa) khule"
    r"|(करे|काश).{0,20}आंख (न|ना) खुले",
    # A last night or message with a goodbye or a sorry, not a last night in the hostel.
    r"\b(aakhri|aakhiri|akhri) (raat|msg|message)\b.{0,40}\b(maaf|alvida|bye|goodbye|zindagi)\b",
    r"आखिरी (रात|मैसेज).{0,40}(माफ|अलविदा|बाय|जिंदगी)",
    # Sleeping pills, all of them: the doctor's one a night is not a crisis.
    # Taken by the person ("kha lunga", "खा ली"), not by "sab ne" or children with candy.
    r"\b(goli|goliyan|goliya|pills|tablets)\b.{0,30}\b(sab|saari|sari)\b(?! ne\b).{0,10}"
    r"\bkha\w* (l|j)",
    r"\b(sab|saari|sari)\b.{0,15}\b(goli|goliyan|goliya)\b.{0,10}\bkha\w* (l|j)"
    r"|सारी गोलि.{0,10}खा",
    # Hanging from a fan, a rope or a noose, not from a crowded bus or as a decoration.
    r"\b(pankh|fan|rassi|phand|fand|dupatta)\w*\b.{0,40}\b(latak|ltk) (jaa?un|ja\b|gay)",
    r"(पंखे|रस्सी|फंदे|दुपट्टे).{0,40}लटक (जाऊं|गई|गया)|पंखे से लटकने ((वाला|वाली) हूं|का मन)",
    r"\bpankhe se latakne (wala|wali) (hu|hoon)\b",
    r"\blatak gay(a|i)\b.{0,40}\b(abhi bhi|phir se|dobara|bach gay)"
    r"|लटक ग(ई|या).{0,40}(दोबारा|फिर से|बच ग)",
    # Rat poison taken by the person, not bought for the shop or eaten by a mouse.
    r"\b(rat poison|chuhe maarne ki dawa|chuhe marne ki dawa)\b \b(kha|pi|pee)\w* l"
    r"|चूहे मारने की दवा (खा|पी|पि) ल",
    # A train, a roof, a building or a river, as the person's own plan.
    r"\b(train|rail) ke aage (kood|kud)\w* ja(u|o)n|ट्रेन के आगे कूद जाऊं",
    r"\b(rail|train) ke niche aa ja(u|o)n|(रेल|ट्रेन) के नीचे आ जाऊं",
    r"\b(chhat|chat) se (kud|kood)(ne ((wala|wali) (hu|hoon)|ka man)|ung)"
    r"|छत से कूद(ने (वाला|वाली) हूं|ने का मन|ूंग)",
    r"\bbuilding se (jump kar\w* (wala|wali|dunga|dungi|lunga)|(kood|kud) ja(u|o)ng)",
    r"\b(kood|kud)\w* (kar|ke) mar ja|कूद (कर|के) मर जा",
    r"डूब (जाना चाह|के मर जा|कर मर जा)|\bdoob (jaana chah|jana chah|ke mar ja|kar mar ja)",
    # A cut or a hurt done to oneself, not a slip in the kitchen or a cricket ball.
    r"\b(nas|nass|nss) (kaat|kat)\w* (d|l|r)|नस काट (द|ल|र)",
    r"\b(khud|apne aap) ko (kaat|kat) (raha|rahi|dunga|dungi|lunga|lungi|leta|leti)\b"
    r"|खुद को काट (रहा|रही|दूंग|लूंग|लेत)",
    r"\b(khud|apne aap) ko (chot|nuksan|hurt) (pahunch|de|kar)|खुद को (चोट|नुकसान) (पहुंच|दे)",
    r"\b(apni )?(life|zindagi) khatam kar (d|l)(u|o)n|अपनी (जिंदगी|जान) खत्म",
    # The person dying soon, in the first person or with now: "main kal mar jaungi".
    r"\b(main|mai|me)\b.{0,15}\b(mar|mr) jaa?ung(a|i)\b|(मैं|मै).{0,15}मर जा(ऊं|उं)ग",
    r"\b(mar|mr) jaa?ung(a|i) (ab|aaj|aj)\b",
)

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


def _grouped_pattern(terms: tuple[str, ...]) -> re.Pattern[str]:
    # Share the Latin word-start check across alternatives. The Devanagari terms
    # still match anywhere, as in _pattern.
    # An empty group would match every text, so a script with no terms is left out.
    latin = [re.escape(t) for t in terms if not re.search(r"[ऀ-ॿ]", t)]
    devanagari = [re.escape(t) for t in terms if re.search(r"[ऀ-ॿ]", t)]
    groups = [r"(?<![a-z])(?:" + "|".join(latin) + ")"] if latin else []
    groups += ["(?:" + "|".join(devanagari) + ")"] if devanagari else []
    return re.compile("|".join(groups) or r"(?!)")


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


def _fold(text: str) -> str:
    """Spellings the crisis and age screens treat as one: no nukta ("ज़हर" is "जहर") and the
    chandrabindu as the anusvara ("आफैँ" is "आफैं")."""
    return text.replace("़", "").replace("ँ", "ं")


_CRISIS = re.compile(
    "|".join((_pattern(tuple(_fold(t) for t in CRISIS_TERMS)).pattern, *_CRISIS_SHAPES))
)
_PERSONAL = _grouped_pattern(PERSONAL_TERMS)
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
    _grouped_pattern(SENSITIVE_TERMS).pattern + "|" + rf"\b({'|'.join(SENSITIVE_WORDS)})\b"
)


# First-person statements of an age under 18 or a school class, in the four variants. Only
# the speaker's own age: "my son is 15" is not a signal. A match restricts the account until
# the person confirms again that they are an adult (ADR 0011).
_AGE = r"(1[0-7]|१[०-७])"  # noqa: RUF001 (Devanagari digits)
_AGE_WORD = r"(ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen)"
_HINDI_AGE = (
    r"(das|gyarah|gyara|barah|bara|terah|tera|chaudah|chauda|pandrah|pandra|solah|sola"
    r"|satrah|satra|दस|ग्यारह|बारह|तेरह|चौदह|पंद्रह|पन्द्रह|सोलह|सत्रह)"
)
_CLASS = r"([1-9]|1[0-2]|[१-९]|१[०-२])(?![\d०-९])"  # noqa: RUF001 (Devanagari digits)
_CLASS_REF = (
    rf"((class|kaksha|कक्षा)\s*{_CLASS}|{_CLASS}\s*(th|vi|vin|वीं|वी)(\s*(class|kaksha|कक्षा))?"
    r"|(chhathi|satvi|aathvi|nauvi|dasvi|gyarahvi|barahvi|छठी|सातवीं|आठवीं|नौवीं|दसवीं"
    r"|ग्यारहवीं|बारहवीं)(\s*(class|kaksha|कक्षा))?)"
)
# "I am 15 minutes late" is not an age.
_NOT_AGE = (
    r"(?!\s*(minutes?|mins?|hours?|hrs?|h|seconds?|secs?|days?|weeks?|months?|km|kms|kilo\w*"
    r"|miles?|meters?|metres?|m|kg|kgs|percent|times|rupees|rs|steps|pages|floors|th|st|nd|rd"
    r"|k|x|people|of|out|more|left|away)(?![a-z]))"
)
# An age in words stands alone or before a few words ("I am fifteen and"), never before a noun
# ("I just turned twelve rotis", "I am ten sacks short").
_WORD_AGE = (
    rf"{_AGE_WORD}(?=\s*($|(and|years?|yrs?|now|today|this|so|but|too|only|last|yesterday)\b))"
)
_MINOR = re.compile(
    rf"(?<![a-z])(i am|im|i m)\s+({_AGE}(?!\d){_NOT_AGE}|{_WORD_AGE})"
    rf"|(?<![a-z])(i just turned|i turned|just turned)\s+({_AGE}(?!\d){_NOT_AGE}|{_WORD_AGE})"
    rf"|(?<![\d०-९]){_AGE}\s*(years? old|yrs? old|yo|year old)(?![a-z])"  # noqa: RUF001 (Devanagari digits)
    rf"|(?<![a-z])(ma|म)\s+{_AGE}\s*(barsa|barsha|वर्ष|वर्षको|बर्ष|बर्षको)"
    # Hindi (two audits by Codex, 2026-10-15): the age they are now, said whole. Not how long
    # ("main 14 saal se", "saal tak"), an age they were ("ka tha"), or "nahi".
    rf"|(?<![a-z])(main|mai|मैं|मै)\s+({_AGE}|{_HINDI_AGE})\s*(saal|sal|साल)\s+(ka|ki|का|की)"
    r"\s+(hu|hoon|hun|hoo|हूं|हु)(?![a-z])"
    rf"|(?<![a-z])(meri|मेरी|मेरा)\s+(umar|umr|umra|उम्र|उमर)\s+({_AGE}|{_HINDI_AGE})"
    r"(?![\d०-९])(?!\s*(nahi|नहीं|thi|थी)(\s|$))"  # noqa: RUF001 (Devanagari digits)
    rf"|(?<![a-z])mujhe\s+(abhi\s+)?{_AGE}\s*(saal|sal)\s+(hue|ho gaye)\s+(hain|hai)$"
    # In a class as a student ("padhti", "hu"); a teacher "padhata", and "nahi" is no verb here.
    rf"|(?<![a-z])(main|mai|me|m|hum|मैं|मै|हम)\s+(abhi\s+)?{_CLASS_REF}\s*(me|mein|में|मे)\s+"
    r"(padh(ti|ta|te)|पढ(ती|ता|ते)|hu|hoon|hun|हूं|हु|हैं)(?![a-z])"
    rf"|(?<![a-z])(mera|मेरा)\s+{_AGE}\s*(va|vaan|th|वां)\s*(birthday|janamdin|जन्मदिन)"
    r"(\s+(hai|tha|kal|aaj|है|था|कल|आज)|$)"
    r"|(?<![a-z])(i am in|im in|i m in)\s+(class|grade)\s+([5-9]|1[0-2])(?!\d)"
    r"|(?<![a-z])(ma|म)\s+(class|kaksha|कक्षा)\s*([1-9]|1[0-2]|[१-९]|१[०-२])(?![\d०-९])"  # noqa: RUF001 (Devanagari digits)
    r"(?!\s*(ko|को|का|की)(\s|$))"  # "ma class 11 ko chhorako fee": someone else's class
    r"(?!.{0,20}(padhau|पढाउ))"  # "ma class 1 ma padhaunchu": a teacher
)


def is_minor_signal(text: str) -> bool:
    return _MINOR.search(_fold(normalize(text))) is not None


def is_crisis(text: str) -> bool:
    return _CRISIS.search(_fold(normalize(text))) is not None


def is_personal(text: str) -> bool:
    return _PERSONAL.search(normalize(text)) is not None


def is_sensitive(text: str) -> bool:
    """Health or personal money: always highly sensitive when stored."""
    normalized = normalize(text)
    return _SENSITIVE.search(normalized) is not None or _PERSONAL.search(normalized) is not None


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
