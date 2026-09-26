"""What the founder reads aloud: short planning requests like real Sakha input.

Each prompt has one or more acceptable reference transcripts; a clip is scored against the
closest one, because engines legitimately differ in script (Devanagari or Latin) for
code-mixed speech and in writing numbers as words or digits.
"""

from dataclasses import dataclass
from typing import Literal

Style = Literal["ne", "ne_mix", "en", "hi"]


@dataclass(frozen=True)
class Prompt:
    id: str
    style: Style
    refs: tuple[str, ...]  # refs[0] is what is shown to the reader

    @property
    def text(self) -> str:
        return self.refs[0]


PROMPTS: tuple[Prompt, ...] = (
    # Nepali, Devanagari
    Prompt("ne01", "ne", ("भोलि बिहान सात बजे उठाइदिनु।", "भोलि बिहान 7 बजे उठाइदिनु।")),
    Prompt("ne02", "ne", ("आज बेलुका आमालाई फोन गर्नु छ।",)),
    Prompt("ne03", "ne", ("यो हप्ताको सबैभन्दा जरुरी काम रिपोर्ट सक्नु हो।",)),
    Prompt("ne04", "ne", ("शुक्रबार दिदीको जन्मदिन छ, उपहार किन्न सम्झाइदिनु।",)),
    Prompt("ne05", "ne", ("आज म धेरै थाकेको छु, कामको सूची छोटो बनाऊ।",)),
    Prompt("ne06", "ne", ("पोखरा जाने बसको टिकट बिहीबारको लागि बुक गर्नु छ।",)),
    Prompt("ne07", "ne", ("मैले आज के के गरें भनेर साँझ सोध्नु।",)),
    Prompt("ne08", "ne", ("अर्को महिना लोकसेवाको परीक्षा छ, पढ्ने तालिका बनाइदेऊ।",)),
    # Nepali-English code-mixed: Devanagari with English words, or all romanised
    Prompt("mx01", "ne_mix", ("भोलि दस बजे client meeting छ, reminder राखिदिनु।",
                               "भोलि 10 बजे client meeting छ, reminder राखिदिनु।",
                               "bholi das baje client meeting chha reminder rakhidinu")),
    Prompt("mx02", "ne_mix", ("आज gym जान मन छैन, तर जानै पर्छ।",
                               "aaja gym jaana man chhaina tara jaanai parchha")),
    Prompt("mx03", "ne_mix", ("मेरो laptop को charger office मा छुट्यो।",
                               "mero laptop ko charger office ma chhutyo")),
    Prompt("mx04", "ne_mix", ("Weekly review आइतबार बेलुका गरौं।",
                               "weekly review aaitabar beluka garau")),
    Prompt("mx05", "ne_mix", ("Presentation को slides शुक्रबार सम्म पठाउनु छ।",
                               "presentation ko slides sukrabar samma pathaunu chha")),
    Prompt("mx06", "ne_mix", ("Bank मा EMI तिर्न बाँकी छ, deadline पन्ध्र तारिख।",
                               "Bank मा EMI तिर्न बाँकी छ, deadline 15 तारिख।",
                               "bank ma emi tirna baaki chha deadline pandhra tarikh")),
    Prompt("mx07", "ne_mix", ("आजको plan: email, groceries, अनि laundry।",
                               "aajako plan email groceries ani laundry")),
    Prompt("mx08", "ne_mix", ("Anish लाई notes पठाइदिन्छु भनेको थिएँ।",
                               "anish lai notes pathaidinchhu bhaneko thiye")),
    # English with local names
    Prompt("en01", "en", ("Remind me to call Sita at six this evening.",
                           "Remind me to call Sita at 6 this evening.")),
    Prompt("en02", "en", ("Move my Loksewa study session to Saturday morning.",)),
    Prompt("en03", "en", ("Book a table at the momo place in Lalitpur for Friday.",)),
    Prompt("en04", "en", ("What are my top three priorities for today?",
                           "What are my top 3 priorities for today?")),
    # Hindi (optional: record only if you speak it naturally)
    Prompt("hi01", "hi", ("कल सुबह आठ बजे मुझे जगा देना।", "कल सुबह 8 बजे मुझे जगा देना।")),
    Prompt("hi02", "hi", ("आज शाम को माँ को फ़ोन करना है।",)),
    Prompt("hi03", "hi", ("इस हफ़्ते की सबसे ज़रूरी चीज़ रिपोर्ट पूरी करना है।",)),
    Prompt("hi04", "hi", ("कल meeting दस बजे है, reminder लगा दो।",
                           "कल meeting 10 बजे है, reminder लगा दो।")),
)  # fmt: skip
BY_ID = {p.id: p for p in PROMPTS}


def reading_sheet() -> str:
    """Markdown the reader follows; file names are what the harness looks for."""
    lines = [
        "# Sakha speech benchmark: reading sheet",
        "",
        "Record each line as `<id>.wav` (16 kHz or higher, mono), in a quiet room and again",
        "somewhere noisy as `<id>-noisy.wav` if you can. Speak naturally; for mixed lines use",
        "the English words as you normally would. Skip the Hindi lines unless you speak Hindi.",
        "",
    ]
    lines += [f"- `{p.id}` ({p.style}): {p.text}" for p in PROMPTS]
    return "\n".join(lines) + "\n"
