"""Is this message the person talking about their day or how they feel, with nothing asked?
(ADR 0034, A-74.)

Rules only, and not wired to a reply yet. They settle the plain cases and say "unsure" for the
rest, which a model on a route that keeps nothing decides. Three answers:

- "listen": they say how they feel and ask for nothing. The reply reflects what was said and
  offers no advice, plan or task.
- "other": something is asked, or it is a task, a fact or a note. The turn goes as it does now.
- "unsure": the rules do not settle it.

A crisis or a minor's signal is never "listen": those paths come first and are unchanged.
"""

import re
import unicodedata
from typing import Literal

from pa_sakha_core.safety import is_crisis, is_minor_signal, normalize

Verdict = Literal["listen", "other", "unsure"]

MIN_WORDS = 6  # shorter than this, a feeling word alone does not make a rant ("tired today")


def _words(terms: tuple[str, ...]) -> re.Pattern[str]:
    # Latin terms as whole words or phrases; Devanagari anywhere, since suffixes attach.
    parts = [
        re.escape(t) if re.search(r"[ऀ-ॿ]", t) else rf"(?<![a-z]){re.escape(t)}(?![a-z])"
        for t in terms
    ]
    return re.compile("|".join(parts))


# How they feel, in their own words. Not a clinical list: no word here names a condition.
_FEELING = _words(
    (
        "tired", "exhausted", "drained", "fed up", "frustrated", "frustrating", "annoyed",
        "angry", "furious", "upset", "sad", "lonely", "alone", "hurt", "stressed", "overwhelmed",
        "anxious", "worried", "scared", "ashamed", "embarrassed", "disappointed", "hopeless",
        "miserable", "cried", "crying", "sick of", "cant take", "cannot take", "hate my",
        "hate this", "so unfair", "nobody listens", "no one listens", "nobody cares",
        "worst day", "bad day", "awful day", "day was awful", "rough day", "terrible day",
        "thakeko", "thakyo", "thakai", "dikka", "dikkai", "risa", "ris uthyo", "ris uthcha",
        "dukha", "dukhi", "eklo", "ekdam garo", "garo bhayo", "garho bhayo", "tension",
        "pir", "chinta", "dar lagyo", "dar lagcha", "laaj", "runu", "roye", "royeko",
        "man dukhyo", "man bhari", "wakka", "jhyau", "kasaile bujhdaina", "kasaile sundaina",
        "pareshan", "thak gaya", "thak gayi", "gussa", "udaas", "udas", "akela", "akeli",
        "थाकेको", "थाक्यो", "थकाइ", "दिक्क", "रिस", "दुःख", "दुख", "एक्लो", "गाह्रो", "तनाव",
        "पिर", "चिन्ता", "डर", "लाज", "रोएँ", "रोएको", "मन भारी", "वाक्क", "कसैले बुझ्दैन",
        "कसैले सुन्दैन", "परेशान", "थक गया", "थक गई", "गुस्सा", "उदास", "अकेला", "अकेली",
    )
)  # fmt: skip
# Something is asked of Sakha: advice, an answer or a thing to do.
_ASKED = _words(
    (
        "what should i", "what do i do", "what can i do", "what would you", "how do i",
        "how can i", "how should i", "should i", "can you", "could you", "would you",
        "will you", "please", "help me", "advise", "advice", "suggest", "any idea", "any tips",
        "tell me", "remind me", "remember to", "add to", "add a", "schedule", "set a", "note that",
        "plan my", "plan for", "draft", "write a", "find out", "look up",
        # Their items or memory changed or looked up: a rant's turn could not do it.
        "forget", "correct my", "change my", "update my", "delete", "remove", "cancel my",
        "cancel the", "on my list", "to my list", "from my list", "finished", "i paid", "when did",
        "when was", "where did", "rakha", "rakhnu", "birsideu", "birsa", "hatau", "hataideu",
        "tiresake", "tiresakey", "list ma", "list mein", "daal do", "hata do", "bhool jao",
        "राख्नु", "सूची", "बिर्सि", "हटाउ", "तिरिसके", "डाल दो", "हटा दो", "भूल जाओ",
        "why does", "why do", "why is", "why did",
        "ke garne", "ke garu", "k garne", "k garu", "kasari", "kina kasaile",
        "sallah", "sujhav", "bhana na",
        "bhannus", "bhanidinu", "samjhau", "samjhaideu", "samjhaidinu", "yaad dilau", "rakhdeu",
        "rakhideu", "rakhidinu", "garideu", "garidinu", "help gara", "maddat",
        "kya karu", "kya karun", "kya karna", "kaise", "batao", "bata do", "yaad dila",
        "के गर्ने", "के गरुँ", "के गरूँ", "कसरी", "किन कसैले", "सल्लाह", "सुझाव", "भन न", "भन्नुस्",
        "सम्झाऊ", "सम्झाइदेऊ", "सम्झाइदिनु", "राखिदेऊ", "राखिदिनु", "गरिदेऊ", "गरिदिनु", "मद्दत",
        "क्या करूँ", "क्या करूं", "क्या करना", "कैसे", "क्यों कोई", "बताओ", "बता दो", "याद दिला",
    )
)  # fmt: skip
# A day, a time or an amount of work to do: the shape of a task or an appointment.
_TASK = re.compile(
    r"(?<![a-z])(?:tomorrow|tonight|by (?:mon|tues|wednes|thurs|fri|satur|sun)day|deadline|"
    r"due|at [0-9]{1,2}(?: ?[ap]m|:[0-9]{2})|bholi|parsi|kal|note|"
    r"[0-9]{1,2} baje|भोलि|पर्सि|बजे|कल)(?![a-z])"
)
_UNCERTAIN = _words(
    (
        "felt a bit off", "naramro lagyo", "ajeeb sa lag", "नरमाइलो लाग्यो",
        "boss said", "she wrote", "usle malai", "usne kaha", "उसले भन्यो", "उसने कहा",
        "great just what", "love being ignored", "wah kya din", "वाह कस्तो राम्रो दिन",
        "वाह क्या दिन",
    )
)  # fmt: skip
_SOCIAL = _words(("hi", "thanks", "thank you"))
_FIRST_PERSON = _words(
    (
        "i",
        "im",
        "ive",
        "me",
        "my",
        "ma",
        "malai",
        "mero",
        "mera",
        "meri",
        "mujhe",
        "main",
        "म",
        "मलाई",
        "मेरो",
        "मेरी",
        "मुझे",
        "मैं",
    )
)


def heard(text: str) -> Verdict:
    """What the rules make of one message the person typed or said."""
    if is_crisis(text) or is_minor_signal(text):
        return "other"
    said = normalize(text)
    if "?" in unicodedata.normalize("NFKC", text) or _ASKED.search(said):
        return "other"
    feeling = _FEELING.search(said) is not None
    if _UNCERTAIN.search(said) or (feeling and _SOCIAL.match(said)):
        return "unsure"  # a quoted feeling, sarcasm or a greeting is not a clear rant
    if not feeling:
        # No feeling word: a note, a fact or a task, unless it is long talk about themselves.
        long_talk = len(said.split()) >= 8 and _FIRST_PERSON.search(said)
        return "unsure" if long_talk and not _TASK.search(said) else "other"
    if _TASK.search(said):
        return "unsure"  # "so tired, and the report is due tomorrow": a feeling and a task
    return "listen" if len(said.split()) >= MIN_WORDS else "unsure"
