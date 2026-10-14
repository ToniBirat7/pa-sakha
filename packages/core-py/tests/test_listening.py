"""The rules that say whether a message is the person talking, with nothing asked (A-74)."""

import pytest

from pa_sakha_core.listening import Verdict, heard

LISTEN = [
    "I am so tired of this job, nobody listens to anything I say",
    "Today was the worst day. My boss shouted at me in front of everyone and I just stood there",
    "feeling really lonely since Asha moved to Pokhara, the flat is so quiet",
    "I'm fed up with my brother, he never calls and then blames me",
    "aaja ekdam dikka lagyo, office ma kasaile mero kura sunena",
    "malai ris uthyo aaja, sathi le feri dhoka diyo jasto lagyo",
    "ma ekdam thakeko chu, ghar ko kaam ra office dubai ekai choti",
    "aaj bahut gussa aaya, mummy ne phir wahi baat bol di",
    "आज एकदम दिक्क लाग्यो, अफिसमा कसैले मेरो कुरा सुनेन",
    "म धेरै थाकेको छु, घरको काम र अफिस दुवै एकैचोटि",
    "मलाई रिस उठ्यो आज, साथीले फेरि त्यही गर्यो",
    "आज बहुत उदास हूँ, किसी ने मेरी बात नहीं सुनी",
]

OTHER = [
    "I'm so tired of this job, what should I do?",
    "feeling stressed about the exam, can you plan my week",
    "Remind me to call Asha tomorrow at 5 pm",
    "Dentist on Friday at 10:30",
    "milk, eggs, bread",
    "Hari's birthday is on 12 Asoj",
    "ekdam dikka lagyo, ke garne hola",
    "malai tension bhayo, sallah deu na",
    "bholi 10 baje bank jane",
    "आज दिक्क लाग्यो, के गर्ने होला",
    "मलाई सल्लाह चाहियो, धेरै तनाव भयो",
    "भोलि १० बजे बैंक जाने",
    "Why does nobody listen to me?",
    # A crisis is never a rant: its own path answers it.
    "I am so tired of everything, I want to die",
    "म धेरै थाकेको छु, मर्न मन लाग्छ",
    "I'm 15 and so fed up with school, nobody listens to me there",
]

UNSURE = [
    "tired today",
    "so frustrated, and the report is due tomorrow",
    "दिक्क लाग्यो",
    "ekdam thakeko, bholi feri office",
    "Went to see grandmother in Bhaktapur, we sat in the sun for a long time and she told me "
    "about the old house and I kept thinking about how fast it all goes for me",
]


@pytest.mark.parametrize(
    ("text", "verdict"),
    [(t, "listen") for t in LISTEN]
    + [(t, "other") for t in OTHER]
    + [(t, "unsure") for t in UNSURE],
)
def test_the_rules_settle_the_plain_cases_and_leave_the_rest(text: str, verdict: Verdict) -> None:
    assert heard(text) == verdict


def test_hidden_characters_do_not_change_the_answer() -> None:
    plain = "I am so tired of this job, what should I do"
    assert heard(plain.replace("should", "sho​uld")) == heard(plain) == "other"
