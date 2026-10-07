"""The itemised bills of the documents suite, and the count of the sum check's alarms on them."""

from collections import Counter

from pa_sakha_core.sums import mismatch
from pa_sakha_evals.documents import draw
from pa_sakha_evals.documents.itemised import ITEMISED, written
from pa_sakha_evals.documents.written import alarms


def test_twelve_bills_in_every_way_of_writing_and_each_drawn() -> None:
    assert len(ITEMISED) == 12 and len({c.id for c in ITEMISED}) == 12
    assert Counter(c.language for c in ITEMISED) == {"en": 3, "ne": 3, "mixed": 3, "ne_roman": 3}
    assert sum("vat" in c.fields for c in ITEMISED) == 4
    for case in ITEMISED:
        draw.image(case)  # the drawn page is the one the manifest names


def test_every_bill_adds_up_so_an_alarm_on_a_true_reading_is_false() -> None:
    for case in ITEMISED:
        assert mismatch(written(case)) is None, case.id


def test_an_alarm_is_counted_true_when_the_reader_misread_an_amount() -> None:
    read = [(case, written(case)) for case in ITEMISED]
    assert alarms(read) == "0 alarms on 12 bills: 0 where an amount was misread, 0 false"
    first = ITEMISED[0]
    item = first.fields["item1"].value
    misread = written(first).replace(item, item[:-1] + ("3" if item[-1] != "3" else "8"), 1)
    assert (
        alarms([(first, misread)]) == "1 alarms on 1 bills: 1 where an amount was misread, 0 false"
    )
