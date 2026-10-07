import pytest

from pa_sakha_evals.devanagari import devanagari_language


@pytest.mark.parametrize(
    "text",
    [
        "मैंने हरिलाई फोन करने का काम पूरा कर दिया है।",  # the reply that showed the gap
        "अभी व्यस्त हूँ, बाद में बात करते हैं।",  # a danda right after the Hindi word
        "कल सुबह 9 बजे याद दिला दूँगा।",
        "इस हफ्ते बहुत काम है।",
    ],
)
def test_hindi(text: str) -> None:
    assert devanagari_language(text) == "hi"


@pytest.mark.parametrize(
    "text",
    [
        "हरिलाई फोन गर्ने काम सकियो।",
        "भोलि बिहान ९ बजे सम्झाउँछु।",
        "मैले तपाईंको meeting भोलिलाई सारेको छु।",
    ],
)
def test_nepali(text: str) -> None:
    assert devanagari_language(text) == "ne"


def test_one_hindi_word_is_not_enough() -> None:
    assert devanagari_language("व्यस्त ठाउँ हो है।") == "unknown"  # "है" is a Nepali tag too


@pytest.mark.parametrize("text", ["धन्यवाद", "Okay, done.", "सीताको जन्मदिन १२ अक्टोबरमा हो।"])
def test_too_little_to_tell(text: str) -> None:
    assert devanagari_language(text) == "unknown"
