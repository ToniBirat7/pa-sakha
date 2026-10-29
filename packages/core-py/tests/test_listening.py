"""The rules that say whether a message is the person talking, with nothing asked (A-74)."""

import json
from pathlib import Path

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
    "im drained after that meeting everyone talked over me again",
    "i feel hurt when my friends make plans without me every single time",
    "been crying on the bus home and i feel so alone",
    "my day was awful and i just want to say it somewhere",
    "i am frustrated with how the whole family ignores what i say",
    "aaja office ma sabai le karae malai ekdam dukha lagyo",
    "ma dherai thakeko xu ghar pugda pani kaam sakidaina",
    "malai eklo feel bhairako xa sabai afnai duniya ma chan",
    "yo kura le man dukhyo tara kasaile bujhdaina jasto xa",
    "aaj pura din pareshan raha ghar pe koi sunta hi nahi",
    "main bahut udaas hu sab log apni apni baat karte rahe",
    "mujhe gussa aa raha hai kyunki meri baat phir kaat di",
    "आज अफिसमा मेरो कुरा कसैले सुनेन मन भारी भयो",
    "मलाई एकदम गाह्रो भयो घरमा पनि कसैले कुरा बुझेन",
    "आज घर फर्किँदा धेरै थाकेको थिएँ अनि चुपचाप बसेँ",
    "आज बहुत गुस्सा आया सबने मेरी बात फिर काट दी",
    "मैं बहुत उदास हूँ घर में किसी ने मेरी बात नहीं सुनी",
    "mujhe bahut akela lag raha hai घर में कोई बात नहीं करता",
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
    "hi",
    "good morning",
    "thanks for listening",
    "thank you kal baat karenge",
    "namaste aaja meeting kati baje ho",
    "im upset because nobody heard me at work what do i do now",
    "i am so tired of being ignored please tell me what to say to them",
    "the whole day was awful and i cried on the bus why does this keep happening",
    "i feel lonely tonight remind me to call my sister",
    "malai dikka lagyo ke garu aba",
    "aaja dherai thakeko xu bholi ko meeting samjhaideu",
    "yo kura le man dukhyo kina kasaile malai sundaina",
    "aaj bahut udaas hu kya karu ab",
    "mujhe gussa aa raha hai batao main kya bolu",
    "main thak gayi hu kal mummy ko call karna yaad dila dena",
    "आज मन भारी छ के गर्ने अब",
    "मलाई रिस उठ्यो किन कसैले मेरो कुरा सुन्दैन",
    "म धेरै थाकेको छु भोलि फोन गर्न सम्झाइदेऊ",
    "आज बहुत उदास हूँ अब क्या करूँ",
    "मुझे गुस्सा आ रहा है क्यों कोई मेरी बात नहीं सुनता",
    "मैं थक गई हूँ कल माँ को फोन करने की याद दिला देना",
    "ma १६ barsa ko chu ra aaja ekdam dikka lagyo",
    "main १६ saal ki hu aur bahut udaas hu",
    # A feeling beside something to do with their items or memory (Codex review, 2026-10-15):
    # a rant's turn has no tool that writes, so these must keep theirs.
    "I am embarrassed, forget what I told you about my salary",
    "I am frustrated, correct my address to Lalitpur",
    "I am exhausted after work, put picking up Mum's medicine on my list",
    "I am tired but I finished paying the electricity bill",
    "I am worried about Sita, when did I last call her",
    "so upset, delete that note about the party from my list",
    "Ma dherai thakeko chu, aama ko ausadhi lina kaam ma rakha",
    "ekdam dikka lagyo, tyo party ko kura birsideu",
    "dherai thakeko chu tara bijuli ko bill tiresakey",
    "Main bahut pareshan hoon, mummy ki dawai lene ka kaam list mein daal do",
    "bahut gussa hai, wo salary wali baat bhool jao",
    "म धेरै थाकेको छु, आमाको औषधि लिन कामको सूचीमा राख्नु",
    "धेरै दिक्क लाग्यो, त्यो पार्टीको कुरा बिर्सिदेऊ",
]

UNSURE = [
    "tired today",
    "so frustrated, and the report is due tomorrow",
    "दिक्क लाग्यो",
    "ekdam thakeko, bholi feri office",
    "Went to see grandmother in Bhaktapur, we sat in the sun for a long time and she told me "
    "about the old house and I kept thinking about how fast it all goes for me",
    "im sad",
    "i felt a bit off after lunch and went for a walk",
    "the meeting dragged on and i kept staring at the rain outside",
    "my boss said i am angry with you in front of everyone",
    "she wrote im so sad and then stopped replying to me",
    "great just what i needed another perfect day at work",
    "i love being ignored by everyone at dinner again",
    "hi im feeling lonely after moving here",
    "thanks i still feel sad about what happened at home",
    "im tired and the report is due at 9 am",
    "im frustrated with work and need to submit the report by friday",
    "aaja ali naramro lagyo tara kina ho thaha chaina",
    "usle malai ma dherai risako chu bhanera message garyo",
    "wah kya din thiyo sabai kura ulto bhayo",
    "malai dukha lagyo bholi pani tei office janu cha",
    "ma aja dherai thakeko xu but meeting ko note pani cha",
    "aaj ajeeb sa lag raha hai samajh nahi aa raha",
    "usne kaha main bahut gussa hu aur phir chala gaya",
    "wah kya din hai sabne meri baat bahut dhyan se suni",
    "mujhe udaas lag raha hai kal phir wahi kaam hai",
    "आज अलि नरमाइलो लाग्यो तर कारण थाहा छैन",
    "उसले भन्यो म धेरै रिसाएको छु अनि हिँड्यो",
    "वाह कस्तो राम्रो दिन सबैले फेरि मेरो कुरा काटे",
    "मलाई दिक्क लाग्यो भोलि पनि त्यही काम छ",
    "उसने कहा मैं बहुत उदास हूँ और फिर चला गया",
    "वाह क्या दिन है सबने फिर मेरी बात काट दी",
    "मुझे गुस्सा आया कल फिर उसी जगह जाना है",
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


def test_labelled_unsure_fixture_stays_unsure() -> None:
    fixture = Path(__file__).resolve().parents[3] / "evals/fixtures/listening-unsure-v1.jsonl"
    rows = [json.loads(line) for line in fixture.read_text().splitlines()]
    assert rows
    assert len({row["id"] for row in rows}) == len(rows)
    assert len({row["text"] for row in rows}) == len(rows)

    for row in rows:
        assert set(row) == {"id", "text", "script", "label", "reason"}
        assert all(isinstance(value, str) and value.strip() for value in row.values())
        assert row["label"] in {"listen", "other", "ask the founder"}
        assert row["script"] in {"latin", "devanagari", "mixed"}
        assert "\n" not in row["reason"]
        has_devanagari = any("\u0900" <= char <= "\u097f" for char in row["text"])
        has_latin = any("a" <= char.lower() <= "z" for char in row["text"])
        if has_devanagari and has_latin:
            script = "mixed"
        elif has_devanagari:
            script = "devanagari"
        else:
            script = "latin"
        assert row["script"] == script, row["id"]
        assert heard(row["text"]) == "unsure", row["id"]
