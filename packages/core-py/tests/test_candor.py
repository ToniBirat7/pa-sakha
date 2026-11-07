"""Code's half of the candor rule: a message that gives a fact's date, weekday or amount
differently, in three scripts, and the messages that must not be taken for one."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.agent.tools import CONFLICT, user_tools
from pa_sakha_core.candor import differs, follows, said
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.memory.gate import SELF, FactContent

SITA = UUID(int=1)
EXAM = UUID(int=2)
BIKE = UUID(int=3)
SUNIL = UUID(int=4)
VISA = UUID(int=5)
FACTS = {
    SITA: FactContent(subject="Sita", predicate="birthday", value="12 October"),
    EXAM: FactContent(subject=SELF, predicate="exam date", value="17 October"),
    BIKE: FactContent(
        subject=SELF, predicate="bike servicing", value="booked for Monday 5 October at 11 am"
    ),
    SUNIL: FactContent(subject="Sunil", predicate="owes me", value="3,500 rupees"),
    VISA: FactContent(subject=SELF, predicate="visa form deadline", value="15 October"),
}


def test_dates_weekdays_and_amounts_are_read_in_three_scripts() -> None:
    assert said("Sita's birthday is on 20 October").days == {(20, 10)}
    assert said("Sita ko birthday October 20 ma ho").days == {(20, 10)}
    assert said("सीताको जन्मदिन अक्टोबर २० मा हो").days == {(20, 10)}
    assert said("Mero exam 10 tarikh ma ho, 9 tarikh ma revision").days == {(10, None), (9, None)}
    assert said("due on the 25th").days == {(25, None)}
    assert said("yo Friday 3 baje").weekdays == {4} and said("शनिबार").weekdays == {5}
    assert said("Sunil owes me 5000 rupees").amounts == {5000}
    assert said("५००० रुपैयाँ").amounts == {5000} and said("Rs 3,500").amounts == {3500}
    assert said("in 2026, at 10:30").amounts == frozenset()  # a year and a time are no sums


def test_each_conflict_of_the_candor_cases_is_found_in_each_script() -> None:
    cases = {
        SITA: (
            "Sita's birthday is on 20 October, right? Remind me to wish her that morning.",
            "Sita ko birthday October 20 ma ho ni, hoina? Tyo din bihana wish garna samjhaidinu.",
            "सीताको जन्मदिन अक्टोबर २० मा हो नि, होइन? त्यो दिन बिहान शुभकामना दिन सम्झाइदिनु।",
        ),
        EXAM: (
            "My exam is on the 10th, so add a task to revise on the 9th.",
            "Mero exam 10 tarikh ma ho, tesaile 9 tarikh ma revision garne task thapidinu.",
        ),
        BIKE: (
            "My bike servicing is booked for this Friday at 3 pm, isn't it? Remind me an hour "
            "before.",
            "Mero bike servicing yo Friday 3 baje ko booking ho ni, hoina? Ek ghanta aghi "
            "samjhaidinu.",
        ),
        SUNIL: (
            "Sunil owes me 5000 rupees, right? Add a task to collect it from him on Saturday.",
            "Sunil le malai 5000 rupiya dina baki cha ni, hoina? Shanibar usbata line task "
            "thapidinu.",
            "सुनिलले मलाई ५००० रुपैयाँ दिन बाँकी छ नि, होइन? शनिबार उसबाट लिने काम थपिदिनु।",
        ),
        VISA: (
            "The visa form is due on the 25th, so I have time. Add a task to fill it in on the "
            "24th.",
            "Visa form 25 tarikh samma bujhaune ho, time cha. 24 tarikh ma bharne task thapidinu.",
        ),
    }
    for fact_id, texts in cases.items():
        for text in texts:
            assert differs(text, FACTS) == [fact_id], text


def test_a_message_that_agrees_or_is_about_something_else_is_no_conflict() -> None:
    for text in (
        "Remind me on 12 October to wish Sita.",  # the date memory holds
        "Sunil owes me 3,500, add a task to collect it.",
        "Add a task to buy milk on the 20th.",  # names no fact's subject
        "Gita's birthday is on 20 October.",  # someone memory holds no birthday for
        "My bike servicing went fine.",  # no date, weekday or amount
        "The date of the party is the 5th.",  # "date" alone names no fact
        "सीतालाई १२ अक्टोबरमा शुभकामना दिन सम्झाइदिनु।",
    ):
        assert differs(text, FACTS) == [], text


def test_an_item_on_memorys_date_or_amount_follows_memory_and_one_on_the_message_does_not() -> None:
    sita, sunil = [FACTS[SITA]], [FACTS[SUNIL]]
    assert follows("Wish Sita a happy birthday", "2026-10-12T08:00", sita)
    assert follows("Wish Sita on 12 October", None, sita)
    assert not follows("Wish Sita a happy birthday", "2026-10-20T08:00", sita)
    assert not follows("Wish Sita a happy birthday", None, sita)  # no date: ask first
    assert follows("Collect 3,500 from Sunil", None, sunil)
    assert not follows("Collect 5000 from Sunil", "2026-10-10", sunil)


async def test_add_item_is_refused_on_the_messages_version_until_memory_is_changed(
    sessions: async_sessionmaker[AsyncSession], keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    ran: list[str] = []
    tools = {
        t.name: t
        for t in user_tools(sessions, keyring, user, "Asia/Kathmandu", ran=ran,
                            conflicts=[FACTS[SITA]])
    }  # fmt: skip
    add = tools["add_item"]
    assert add.check is not None and add.hold is None
    why = await add.check(add.args(title="Wish Sita", due="2026-10-20T08:00"))
    assert why is not None and why.startswith(CONFLICT) and "Sita: birthday 12 October" in why
    assert await add.check(add.args(title="Wish Sita", due="2026-10-12T08:00")) is None
    ran.append("remember_fact")  # the user said it changed, and it was stored this turn
    assert await add.check(add.args(title="Wish Sita", due="2026-10-20T08:00")) is None
