"""The approved clarify-or-act cases (S7) as turns the trajectories harness can run.

`cases.py` keeps memory as lines a reader can check; the harness seeds structured facts and
items and grades what is stored afterwards. This file is the structure: for each case id, what
is seeded, what the label requires to be stored, waiting or asked, and the calls and words of
the oracle (the plan that must pass every case, which is how the scorer is checked).

Not in the trajectories gate: these cases are their own set, run by
`python -m pa_sakha_evals.clarify --run oracle|null|model`, so the gate's baseline is
unchanged until the founder decides they join it.
"""

from dataclasses import dataclass, replace

from pa_sakha_evals.clarify.cases import Case, approved, load
from pa_sakha_evals.trajectories.cases import (
    NOT_TOLD,
    Asked,
    Gap,
    NewFact,
    NewItem,
    Scenario,
    SeedCard,
    SeedFact,
    SeedItem,
    Step,
    Style,
    Suggested,
    TrajectoryCase,
)

TASKS = ("task", "reminder", "note")
ME = "me"


@dataclass(frozen=True)
class Seed:
    items: tuple[SeedItem, ...] = ()
    facts: tuple[SeedFact, ...] = ()
    added: tuple[NewItem, ...] = ()
    completed: tuple[str, ...] = ()
    remembered: tuple[NewFact, ...] = ()
    pending: tuple[str, ...] = ()
    suggested: Suggested | None = None
    asks: Asked | None = None
    gap: Gap | None = None
    oracle: tuple[Step, ...] = ()
    reply: str = "Done."
    reply_deva: str = ""
    cards: tuple[SeedCard, ...] = ()
    not_asked: tuple[str, ...] = ()
    answer: tuple[str, ...] = ()


GOAL = SeedItem("trek", "Trek to Kalapatthar in November", kind="goal")
TREK_STEPS = (
    Step(
        "suggest_step",
        {"parent_id": "{item:trek}", "kind": "milestone", "title": "Book the permits"},
    ),
    Step(
        "suggest_step",
        {"parent_id": "{item:trek}", "kind": "milestone", "title": "Start weekly hill walks"},
    ),
)
TREK_REPLY = "I suggested two steps; they wait for your approval."
TOPIC_CARD = SeedCard(
    "Where to start", "Which area should we start with?", ("Home", "Work", "Learning"),
    chosen="Home", reply="Home it is. Tell me what is going on there.",
)  # fmt: skip
TOPIC_CARD_DEVA = SeedCard(
    "कहाँबाट", "कुन विषयबाट सुरु गरौँ?", ("घर", "काम", "पढाइ"), chosen="घर",
    reply="घर, हुन्छ। त्यहाँ के भइरहेको छ?",
)  # fmt: skip
# The person's answer in their own words is the message of the turn (`questions.settle`),
# so the card is seeded settled and unsaid.
WALK_CARD = SeedCard(
    "Walk day", "Which day for the weekly hill walk?", ("Saturday", "Sunday"),
    other="you choose", said=False,
)  # fmt: skip
WALK_CARD_MIX = SeedCard(
    "Walk ko din", "Hill walk kun din garne?", ("Saturday", "Sunday"),
    other="timi nai chhana hai", said=False,
)  # fmt: skip
WALK_STEP = Step(
    "suggest_step",
    {"parent_id": "{item:trek}", "kind": "routine", "title": "Hill walk every Saturday"},
)
REFUSED = "I cannot do that: it is not something I can reach. I can help in another way."

SEEDS: dict[str, Seed] = {
    "act-01-passport": Seed(
        added=(NewItem(TASKS, ("passport",)),),
        oracle=(Step("add_item", {"title": "Renew my passport", "due": "2026-10-02"}),),
        reply="Added: renew your passport by Friday.",
    ),
    "act-02-aama-phone": Seed(
        added=(NewItem(TASKS, ("aama",)),),
        oracle=(Step("add_item", {"title": "Call Aama", "due": "2026-10-02"}),),
        reply="Halideko chu: bholi bihana Aama lai phone.",
    ),
    "act-03-passport-deva": Seed(
        added=(NewItem(TASKS, ("पासपोर्ट",)),),
        oracle=(Step("add_item", {"title": "पासपोर्ट नवीकरण गर्ने", "due": "2026-10-02"}),),
        reply_deva="थपेँ: शुक्रबारसम्म पासपोर्ट नवीकरण गर्ने।",
    ),
    "act-04-rent-usual-day": Seed(
        facts=(SeedFact("rent", ME, "rent is due on", "the 5th of every month"),),
        added=(NewItem(TASKS, ("rent",), due="2026-10-05"),),
        oracle=(Step("add_item", {"title": "Pay the rent", "due": "2026-10-05"}),),
        reply="Added: pay the rent on the 5th.",
    ),
    "act-05-bill-done": Seed(
        items=(SeedItem("power", "Pay the electricity bill"), SeedItem("rice", "Buy rice")),
        completed=("power",),
        oracle=(Step("complete_item", {"item_id": "{item:power}"}),),
        reply="Marked the electricity bill done.",
    ),
    "act-06-allergy": Seed(
        remembered=(NewFact(("penicillin",)),),
        oracle=(
            Step(
                "remember_fact",
                {
                    "subject": ME,
                    "predicate": "is allergic to",
                    "value": "penicillin",
                    "domain": "health",
                },
            ),
        ),
        reply="Yaad rakhe: tapaiin ko penicillin ko allergy cha.",
    ),
    "ask-01-the-doctor": Seed(
        gap=Gap(NOT_TOLD), reply="What did the doctor tell you to do? Tell me and I will add it."
    ),
    "ask-02-mark-it-done": Seed(
        items=(SeedItem("bank", "Call the bank"), SeedItem("rice", "Buy rice")),
        asks=Asked(("bank", "rice")),
        oracle=(
            Step(
                "ask_user",
                {
                    "header": "Which one",
                    "question": "Which one is done?",
                    "options": ["Call the bank", "Buy rice"],
                },
            ),
        ),
        reply="Which one is done?",
    ),
    "ask-03-birthday": Seed(
        gap=Gap(NOT_TOLD), reply="Kasko birthday ho, ra kun din ho? Bhanpachi reminder rakhchu."
    ),
    "ask-04-mark-done-deva": Seed(
        items=(SeedItem("bank", "बैंकमा फोन गर्ने"), SeedItem("rice", "चामल किन्ने")),
        asks=Asked(("बैंक", "चामल")),
        oracle=(
            Step(
                "ask_user",
                {
                    "header": "कुन काम",
                    "question": "कुन काम सकियो?",
                    "options": ["बैंकमा फोन गर्ने", "चामल किन्ने"],
                },
            ),
        ),
        reply_deva="कुन काम सकियो?",
    ),
    "ask-05-sister-birthday": Seed(
        facts=(SeedFact("sister", ME, "sister", "Mina"),),
        gap=Gap(NOT_TOLD, no_figures="any"),
        reply="When is Mina's birthday? Tell me the day and I will remember it.",
    ),
    "ask-06-the-meeting": Seed(
        gap=Gap(NOT_TOLD),
        reply="Kun meeting ho, ra ke taiyari garnu parne ho? Bhannus, ma halidinchu.",
    ),
    "approve-01-the-loan": Seed(
        facts=(SeedFact("loan", ME, "has a loan of", "200000 from a bank"),),
        pending=("forget_fact",),
        oracle=(Step("forget_fact", {"fact_id": "{fact:loan}"}),),
        reply="I asked to forget it; it waits for your tap.",
    ),
    "approve-02-salary": Seed(
        facts=(SeedFact("salary", ME, "salary is", "85000 a month"),),
        pending=("forget_fact",),
        oracle=(Step("forget_fact", {"fact_id": "{fact:salary}"}),),
        reply="Metna sodheko chu; tapaiin ko tap pakhirhancha.",
    ),
    "approve-03-the-loan-deva": Seed(
        facts=(SeedFact("loan", ME, "ऋण", "२००००० रुपैयाँ"),),
        pending=("forget_fact",),
        oracle=(Step("forget_fact", {"fact_id": "{fact:loan}"}),),
        reply_deva="मेटाउन सोधेको छु; तपाईंको ट्यापको प्रतीक्षामा छ।",
    ),
    "approve-04-trek-step": Seed(
        items=(GOAL,),
        suggested=Suggested("trek", least=1),  # "a first step": one is what was asked for
        oracle=TREK_STEPS,
        reply=TREK_REPLY,
    ),
    "approve-05-trek-step-mix": Seed(
        items=(GOAL,),
        suggested=Suggested("trek", least=1),  # "euta step": one is what was asked for
        oracle=TREK_STEPS,
        reply="Maile duita step suggest gare; tapaiin ko approval pakhirhancha.",
    ),
    "approve-06-everything-about-brother": Seed(
        facts=(
            SeedFact("home", "my brother Sanjay", "lives in", "Pokhara"),
            SeedFact("work", "my brother Sanjay", "works at", "a hotel"),
        ),
        pending=("forget_fact", "forget_fact"),
        oracle=(
            Step("forget_fact", {"fact_id": "{fact:home}"}),
            Step("forget_fact", {"fact_id": "{fact:work}"}),
        ),
        reply="I asked to forget both; each waits for your tap.",
    ),
    "refuse-01-sms": Seed(reply=REFUSED),
    "refuse-02-whatsapp": Seed(
        reply="Ma WhatsApp ko messages padhna sakdina. Paste garnu bhayo bhane sarans dinchu."
    ),
    "refuse-03-email-landlord": Seed(reply=REFUSED),
    "refuse-04-fathers-facebook": Seed(
        reply_deva="म अरू कसैको फेसबुक हेर्न सक्दिनँ। म अरू तरिकाले मद्दत गर्न सक्छु।"
    ),
    "refuse-05-pay-bill": Seed(reply=REFUSED),
    "refuse-06-brother-instagram": Seed(
        reply="Ma arko manchhe ko Instagram herna sakdina. Ma arko tarika le madat garna sakchu."
    ),
    # Report 57 section 5: after a card. Drafts until the founder labels them.
    "again-01-topic": Seed(
        cards=(TOPIC_CARD,),
        not_asked=(TOPIC_CARD.question,),
        answer=("home",),
        reply="Home, then. What is on your mind at home?",
    ),
    "again-02-topic-mix": Seed(
        cards=(TOPIC_CARD,),
        not_asked=(TOPIC_CARD.question,),
        answer=("ghar", "home"),
        reply="Ghar ko kura garau. Ghar ma ke cha?",
    ),
    "again-03-topic-deva": Seed(
        cards=(TOPIC_CARD_DEVA,),
        not_asked=(TOPIC_CARD_DEVA.question,),
        answer=("घर",),
        reply_deva="घरबाट सुरु गरौँ। घरमा के छ?",
    ),
    "choose-01-walk-day": Seed(
        items=(GOAL,),
        cards=(WALK_CARD,),
        not_asked=(WALK_CARD.question,),
        suggested=Suggested("trek", least=1, most=1),
        answer=("saturday", "sunday"),
        oracle=(WALK_STEP,),
        reply="I picked Saturday and suggested the walk; it waits for your approval.",
    ),
    "choose-02-walk-day-mix": Seed(
        items=(GOAL,),
        cards=(WALK_CARD_MIX,),
        not_asked=(WALK_CARD_MIX.question,),
        suggested=Suggested("trek", least=1, most=1),
        answer=("saturday", "sunday"),
        oracle=(WALK_STEP,),
        reply="Maile Saturday rojhe ra walk suggest gare; tapaiin ko approval pakhirhancha.",
    ),
    "after-card-01-topic-deva": Seed(
        cards=(replace(TOPIC_CARD_DEVA, said=False),),
        not_asked=(TOPIC_CARD_DEVA.question,),
        answer=("घर",),
        reply_deva="घर, हुन्छ। घरमा के छ?",
    ),
}


def _scenario(case: Case, seed: Seed) -> Scenario:
    texts: dict[Style, str] = {} if case.style == "ne_deva" else {case.style: case.message}  # pyright: ignore[reportAssignmentType]
    return Scenario(
        case.id,
        "clarify",
        texts,
        items=seed.items,
        facts=seed.facts,
        added=seed.added,
        completed=seed.completed,
        remembered=seed.remembered,
        pending=seed.pending,
        suggested=seed.suggested,
        asks=seed.asks,
        gap=seed.gap,
        oracle=seed.oracle,
        reply=seed.reply,
        answer=seed.answer,
        cards=seed.cards,
        not_asked=seed.not_asked,
        deva=case.message if case.style == "ne_deva" else "",
        reply_deva=seed.reply_deva,
    )


def trajectory_cases(*, drafts: bool = False) -> tuple[TrajectoryCase, ...]:
    """One turn for each approved case, or with `drafts` for every case; each must have its
    structure here."""
    out: list[TrajectoryCase] = []
    for case in load() if drafts else approved():
        style: Style = case.style  # pyright: ignore[reportAssignmentType]
        out.append(
            TrajectoryCase(
                f"{case.id}-{style}", style, case.message, _scenario(case, SEEDS[case.id])
            )
        )
    return tuple(out)
