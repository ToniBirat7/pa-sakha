"""What of a page is in the text the app's reader writes out (`documents written`)."""

from pa_sakha_evals.documents.cases import CASES
from pa_sakha_evals.documents.score import Gold
from pa_sakha_evals.documents.written import Written, found


def test_a_page_written_out_whole_has_every_field_and_an_empty_one_has_none() -> None:
    for case in CASES:
        lines = "\n".join(f"{line.label} {line.shown}" for line in case.lines)
        whole = Written(case, f"{case.heading}\n{lines}", 0.0).counts()
        assert whole["found"] == whole["gold"] > 0, case.id
        assert whole["digits_found"] == whole["digits"], case.id
        assert Written(case, "", 0.0).counts()["found"] == 0


def test_a_value_is_found_beside_its_label_and_a_misread_one_is_not() -> None:
    page = (
        "हिमाल नेट ब्रोडबान्ड\nग्राहक नं ७३०-४द-५२७\nतिर्नुपर्ने रकम: रु १,०८३\nKathmandu Upatyaka\nLimited"
    )
    assert found(Gold("amount", "रु १,०८३"), page)
    assert not found(Gold("amount", "रु १,०८८"), page)
    assert not found(Gold("id", "७३०-४८-५२७"), page)  # one digit read as a letter
    assert found(Gold("name", "Kathmandu Upatyaka Limited"), page)  # wrapped onto two lines
    assert not found(Gold("date", "2083-08-14"), page)
