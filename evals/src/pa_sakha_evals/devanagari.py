"""Nepali or Hindi, for a short text in Devanagari: the script alone passes a Hindi reply to a
Nepali writer (Flash-Lite answered a Nepali message "मैंने ... कर दिया है।", progress log Day 12).

Words and endings each language writes and the other does not, chosen on half of Tatoeba's
Nepali and Hindi sentences (CC BY 2.0 FR, https://tatoeba.org/en/downloads, read 2026-10-07)
and measured once on the other half, 2,000 texts at each length: no Nepali text called Hindi
at one, two or three sentences; Hindi called Hindi 74.8, 97.2 and 99.8 percent of the time,
and Nepali 0.05 percent at most. Words both languages use (को, के, हो, मा, आप) count for
neither; "है" is a Nepali tag too ("ल है"), so one Hindi word is never enough.
"""

import re
import unicodedata
from typing import Literal

# Devanagari letters and digits, not the danda: "है।" is the word "है".
_WORD = re.compile(r"[ऀ-ॣ०-ॿ]+")
_NEPALI = frozenset(
    "छ छन् छैन छु छौं छौ छिन् थियो थिए थिएँ भयो भएको हुन्छ हुँदैन हुदैन होइन हैन "
    "गर्नु गरेको गरें गरेँ गर्छु गर्न गर्ने गर्नुहोस् पनि र तर अनि तपाईं तपाईँ तपाई "
    "म मलाई मैले मेरो हामी तिमी तिम्रो त्यो यो उनी उहाँ ऊ धेरै राम्रो थाहा लागि कुरा "
    "आफ्नो एउटा केही कति किन भने भन्दा अहिले भोलि हिजो बेलुका सकियो होला ठिक हुन्".split()
)
_NEPALI_ENDINGS = (
    "लाई", "हरू", "हरु", "बाट", "सँग", "ेको", "एको", "छु", "छौं", "छन्", "्छ",
    "ुहोस्", "ुहोला", "नुस्", "नुभयो", "्यो", "दैन", "नेछ", "नन्", "ेँ", "िन्", "्दै",
)  # fmt: skip
_HINDI = frozenset(
    "है हैं हूँ हूं था थी थे थीं में से की का ने नहीं नही और भी करना करने किया "
    "दिया गया गई रहा रही रहे मैंने मुझे मैं तुम हम हमें तुम्हें उन्हें यह वह लिए "
    "क्या तो बहुत उसे उसने उसकी उसके वे कुछ ही चाहिए सकता सकती सकते इस "
    "अभी कोई क्यों कौन मेरे तुम्हारा तुम्हारी आपका आपकी आपके अपना अपनी अपने "
    "कितने कितना कितनी होने हुआ हुई हुए वहाँ लेकिन अगर कब करो करता करती करते "
    "चाहता चाहती चाहते लगता होता होती होते रहता जाता हमने तुमने आपने उन्होंने "
    "उनके उनकी इसे इसका इसकी इसके मुझसे पहले सुबह शाम".split()
)
_HINDI_ENDINGS = ("ूँगा", "ूंगा", "ेगा", "ेंगे", "ेगी")


def _ends(word: str, endings: tuple[str, ...]) -> bool:
    return any(len(word) > len(e) and word.endswith(e) for e in endings)


def devanagari_language(text: str) -> Literal["ne", "hi", "unknown"]:
    """Hindi only on two Hindi words and more than twice the Nepali ones; English words and
    a one-word reply ("धन्यवाद") leave it unknown."""
    ne = hi = 0
    for word in _WORD.findall(unicodedata.normalize("NFC", text)):
        if word in _HINDI or _ends(word, _HINDI_ENDINGS):
            hi += 1
        elif word in _NEPALI or _ends(word, _NEPALI_ENDINGS):
            ne += 1
    if hi >= 2 and hi > 2 * ne:
        return "hi"
    if ne >= 1 and ne >= hi:
        return "ne"
    return "unknown"
