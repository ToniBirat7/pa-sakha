"""Conservative check for an undated episode that describes what is still ahead."""

import re

_PAST_OR_HABIT = re.compile(
    r"\b(?:yesterday|last (?:night|week|month|year|monday|tuesday|wednesday|thursday|"
    r"friday|saturday|sunday)|ago|used to|was going to|"
    r"were going to|had planned|planned to|didn'?t|did not|already|every (?:day|week|"
    r"month|sunday|monday|tuesday|wednesday|thursday|friday|saturday)|"
    r"hijo|asti|gare|gaye|gayeko|bhayo|thiyo|jaane wala tha|jaane wali thi|"
    r"gaya tha|gayi thi|kiya tha|kaha tha|roz|har (?:din|hafte|ravivar))\b"
    r"|(?:हिजो|अस्ति|गएँ|गयो|गरेँ|भयो|थियो|कल गया|कल गई|किया था|"
    r"जाने वाला था|जाने वाली थी|कहा था|गया नहीं|थिएँ|थिए|रोज|हर दिन|हर रविवार)",
    re.IGNORECASE,
)
_EN_FUTURE = re.compile(
    r"\b(?:i|we)\s+(?:will|am going to|are going to|plan to|intend to)\b"
    r"|\b(?:i|we)'ll\b"
    r"|\b(?:i'm|we're)\s+going to\b"
    r"|\b(?:i|we)\s+(?:have|have got)\s+(?:an?\s+)?(?:appointment|meeting|"
    r"flight|interview|exam)\b.{0,50}\b(?:tomorrow|next week|next month)\b"
    r"|\b(?:tomorrow|next week|next month)\b.{0,50}\b(?:appointment|meeting|"
    r"flight|interview|exam)\b"
    r"|\b(?:appointment|meeting|flight|interview|exam)\s+is\s+"
    r"(?:tomorrow|next week|next month)\b",
    re.IGNORECASE,
)
_EN_NAMED_DAY = re.compile(
    r"\b(?:appointment|meeting|flight|interview|exam)\b.{0,50}\b"
    r"(?:(?:on|next) (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
    r"|this weekend|on the \d{1,2}(?:st|nd|rd|th))\b"
    r"|\b(?:(?:on|next) (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
    r"|this weekend|on the \d{1,2}(?:st|nd|rd|th))\b.{0,50}\b"
    r"(?:appointment|meeting|flight|interview|exam)\b",
    re.IGNORECASE,
)
_ROMAN_TIME = re.compile(
    r"\b(?:bholi|parsi|arko (?:hapta|mahina)|agla (?:hafta|mahina)|"
    r"agle (?:hafte|mahine))\b",
    re.IGNORECASE,
)
_ROMAN_FUTURE = re.compile(
    r"\b(?:jaunga|jaungi|jaaunga|jaaungi|karunga|karungi|milunga|milungi|"
    r"aaunga|aaungi|janechu|garnechu|aaunechu|hunechu)\b",
    re.IGNORECASE,
)
_ROMAN_WITH_TIME = re.compile(
    r"\b(?:janchu|jaanchu|jaunchu|garchu|aauchu|auchhu|hunchu|"
    r"meeting (?:chha|cha|hai)|flight (?:chha|cha|hai)|interview (?:chha|cha|hai))\b",
    re.IGNORECASE,
)
_DEVA_TIME = re.compile(r"(?:भोलि|पर्सि|अर्को हप्ता|अर्को महिना|अगले हफ्ते|अगले महीने)")
_DEVA_FUTURE = re.compile(
    r"[\u0900-\u097f]+(?:ऊँगा|ऊँगी|ूँगा|ूँगी|ेगा|ेगी|ेंगे|एगा|एगी|नेछु|नेछन्)"
    r"(?=$|[\s।,.!?])"
)
_DEVA_WITH_TIME = re.compile(r"(?:जान्छु|गर्छु|आउँछु|हुन्छु|बैठक छ|मिटिङ छ|उडान छ|मीटिंग है|उड़ान है)")


def told_ahead(quote: str) -> bool:
    """Return true only for a clear future plan or scheduled event in the quote."""
    if _PAST_OR_HABIT.search(quote):
        return False
    if _EN_FUTURE.search(quote) or _EN_NAMED_DAY.search(quote) or _ROMAN_FUTURE.search(quote):
        return True
    if _ROMAN_TIME.search(quote) and _ROMAN_WITH_TIME.search(quote):
        return True
    if _DEVA_FUTURE.search(quote):
        return True
    return bool(_DEVA_TIME.search(quote) and _DEVA_WITH_TIME.search(quote))
