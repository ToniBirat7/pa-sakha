"""Only clear plans are removed from undated episodes."""

from datetime import date
from zoneinfo import ZoneInfo

import pytest

from pa_sakha_core.dump.ahead import told_ahead
from pa_sakha_core.dump.extract import sort_output
from pa_sakha_core.dump.schema import DumpExtraction
from pa_sakha_evals.membench.episodes import generate_episodes

TRUE: dict[str, list[str]] = {
    "English": [
        "I will go to Patan tomorrow.",
        "We'll visit Sita next week.",
        "I am going to call Ram.",
        "We're going to leave on Friday.",
        "I'm going to see the doctor tomorrow.",
        "I plan to move to Delhi next month.",
        "I intend to submit the form.",
        "I have a flight tomorrow.",
        "Tomorrow I have an interview.",
        "The meeting is next week.",
    ],
    "romanised Nepali": [
        "Bholi Patan janchu.",
        "Parsi Sita lai bhetna janchu.",
        "Arko hapta ghar aauchu.",
        "Bholi report garchu.",
        "Ma Patan janechu.",
        "Ma kaam garnechu.",
        "Bholi meeting chha.",
    ],
    "romanised Hindi": [
        "Kal Patan jaunga.",
        "Agle hafte Delhi jaungi.",
        "Main kal phone karunga.",
        "Agla hafta milunga.",
        "Main ghar aaungi.",
        "Agle hafte interview hai.",
    ],
    "Devanagari": [
        "भोलि पाटन जान्छु।",
        "पर्सि काम गर्छु।",
        "अर्को हप्ता घर आउँछु।",
        "भोलि मेरो बैठक छ।",
        "म पाटन जानेछु।",
        "अगले हफ्ते दिल्ली जाऊँगा।",
        "कल मैं फोन करूँगी।",
        "अगले महीने वह आएगा।",
    ],
}

FALSE: dict[str, list[str]] = {
    "English": [
        "I went to Patan yesterday.",
        "I used to visit Patan.",
        "I was going to visit Patan but didn't.",
        "I planned to visit Patan and went.",
        "Every Sunday I walk to Patan.",
        "I have an appointment today.",
        "I met Sita this morning.",
        "I said I will visit Patan yesterday.",
        "I already went to Patan and will return tomorrow.",
        "Maybe I could visit Patan.",
        "I hope the trip went well.",
        "My flight landed yesterday.",
    ],
    "romanised Nepali": [
        "Hijo Patan gaye.",
        "Asti kaam gare.",
        "Bholi Patan gaye.",
        "Ma harek din Patan janchu.",
        "Patan janchu.",
        "Hijo Patan janechu bhaneko thiye.",
        "Bholi meeting bhayo.",
        "Aaja dherai thakai lagyo.",
        "Hijo rati film here.",
        "Shayad Patan jane hola.",
    ],
    "romanised Hindi": [
        "Kal Patan gaya tha.",
        "Kal rent de diya.",
        "Kal Patan jaun?",
        "Kal flight hai.",
        "Kal main Delhi ja raha tha.",
        "Main jaane wala tha par nahi gaya.",
        "Har din main bazaar jaata hoon.",
        "Maine kaha tha ki kal jaunga.",
        "Aaj office mein behas ho gayi.",
        "Kal raat film dekhi.",
        "Shayad agle hafte ja sakta hoon.",
    ],
    "Devanagari": [
        "हिजो पाटन गएँ।",
        "आज धेरै थकाइ लाग्यो।",
        "भोलि पाटन गएँ।",
        "म हरेक आइतबार पाटन जान्छु।",
        "पाटन जान्छु।",
        "हिजो जानेछु भनेको थिएँ।",
        "कल मैं दिल्ली गया था।",
        "कल मेरी उड़ान है।",
        "कल दिल्ली जाऊँगा कहा था, पर गया नहीं।",
        "हर दिन मैं टहलता हूँ।",
        "अगले हफ्ते शायद दिल्ली जाऊँ?",
        "आज अफिसमा झगडा भयो।",
        "कल रात फिल्म देखी।",
    ],
}


@pytest.mark.parametrize("quote", [q for cases in TRUE.values() for q in cases])
def test_clear_future(quote: str) -> None:
    assert told_ahead(quote)


@pytest.mark.parametrize("quote", [q for cases in FALSE.values() for q in cases])
def test_not_clearly_future(quote: str) -> None:
    assert not told_ahead(quote)


@pytest.mark.parametrize(
    "quote",
    [
        "I have a meeting next Friday.",
        "I have a meeting on Friday.",
        "I have a meeting this weekend.",
        "I have a meeting on the 5th.",
        "Bholi meeting chha.",
        "Parsi meeting chha.",
        "Arko hapta meeting chha.",
        "भोलि मेरो बैठक छ।",
        "पर्सि मेरो बैठक छ।",
        "अर्को हप्ता मेरो बैठक छ।",
        "Kal Patan jaunga.",
    ],
)
def test_named_day_plan_is_told_ahead(quote: str) -> None:
    assert told_ahead(quote)


@pytest.mark.parametrize(
    "quote",
    [
        "I had a meeting last Friday.",
        "Hijo meeting bhayo.",
        "हिजो बैठक भयो।",
        "Kal Patan gaya tha.",
    ],
)
def test_past_named_day_is_not_told_ahead(quote: str) -> None:
    assert not told_ahead(quote)


def test_sort_drops_undated_plan_and_counts_it() -> None:
    text = "I will go to Patan tomorrow. I went to Bhaktapur yesterday."
    out = DumpExtraction.model_validate(
        {
            "episodes": [
                {"quote": "I will go to Patan tomorrow."},
                {"quote": "I went to Bhaktapur yesterday."},
            ]
        }
    )
    result = sort_output(out, text, ZoneInfo("Asia/Kathmandu"), said_on=date(2026, 10, 14))
    assert result.dropped == 1
    assert [(e.quote, e.day) for e in result.episodes] == [
        ("I went to Bhaktapur yesterday.", date(2026, 10, 14))
    ]


def test_sort_drops_undated_named_day_meeting() -> None:
    quote = "I have a meeting next Friday."
    out = DumpExtraction.model_validate({"episodes": [{"quote": quote}]})
    result = sort_output(out, quote, ZoneInfo("Asia/Kathmandu"), said_on=date(2026, 10, 14))
    assert (result.episodes, result.dropped) == ([], 1)


def test_no_oracle_episode_is_classified_as_future() -> None:
    quotes = [episode.quote for case in generate_episodes() for episode in case.episodes]
    assert quotes
    assert [quote for quote in quotes if told_ahead(quote)] == []
