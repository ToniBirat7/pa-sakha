"""Labelled turns for the turn-routing decision (`TurnRoute`, #36), synthetic (A-15).

The label is True when a good answer takes several steps over the user's items, calendar or
memory (rescheduling many things, planning a week, weighing options against goals), and
False for a quick answer, one capture, a greeting or one lookup. The set mixes English,
romanised Nepali, Devanagari Nepali and Hindi, as users write.
"""

from dataclasses import dataclass
from typing import Literal

Style = Literal["en", "ne_mix", "ne_deva", "hi_mix"]


@dataclass(frozen=True)
class RouteCase:
    text: str
    needs_agent: bool
    style: Style


FAST: list[tuple[str, Style]] = [
    ("Good morning!", "en"),
    ("Remind me to call the bank at 3.", "en"),
    ("When is Sita's birthday?", "en"),
    ("Thanks, that helps.", "en"),
    ("Add milk to my list.", "en"),
    ("What's on my list today?", "en"),
    ("Mark the report as done.", "en"),
    ("Snooze the gym reminder to tomorrow.", "en"),
    ("How do I say no politely to a meeting?", "en"),
    ("I finished the slides.", "en"),
    ("Aaja ke garne ho?", "ne_mix"),
    ("Bholi 9 baje Ram lai phone garna samjhaunu.", "ne_mix"),
    ("Dhanyabad dai.", "ne_mix"),
    ("Didi ko birthday kahile ho?", "ne_mix"),
    ("Report sakiyo.", "ne_mix"),
    ("शुभ प्रभात।", "ne_deva"),
    ("भोलि बिहान बैंक जानु छ, सम्झाइदिनु।", "ne_deva"),
    ("मेरो सूचीमा के छ?", "ne_deva"),
    ("Kal subah 8 baje yaad dila dena.", "hi_mix"),
    ("Shukriya, bas itna hi.", "hi_mix"),
    ("Aaj kya karna hai?", "hi_mix"),
    ("मीटिंग का समय क्या है?", "hi_mix"),
    ("Note: idea for a tea stall app.", "en"),
    ("Who is Hari again?", "en"),
]

AGENT: list[tuple[str, Style]] = [
    ("Move everything from Friday to Monday and tell me what clashes.", "en"),
    ("Plan my week around the grant deadline and my gym days.", "en"),
    ("I have three job offers; compare them against my goals for this year.", "en"),
    ("Go through my open tasks and drop anything older than a month I never touched.", "en"),
    ("Make a study plan for my exam in 3 weeks using my free evenings.", "en"),
    ("Which promises to people am I behind on, and draft a plan to catch up?", "en"),
    ("Reorganise tomorrow: the client call moved to 10 and I need 2 hours for the report.", "en"),
    ("Look at last month and tell me what kept slipping and why.", "en"),
    ("Split the wedding prep into tasks and spread them over the next 6 weeks.", "en"),
    ("Everyone's birthdays this quarter, and remind me a week before each.", "en"),
    ("Yo hapta ko sabai kaam heri, deadline anusar plan banai deu.", "ne_mix"),
    ("Shukrabar ko sabai kaam Sombar ma sari deu ra ke ke thokkinchha bhana.", "ne_mix"),
    ("Mero goals anusar yo mahina ko plan banau.", "ne_mix"),
    ("Exam lai 3 hapta chha, study plan banai deu.", "ne_mix"),
    ("यो हप्ताका सबै काम हेरेर प्राथमिकता अनुसार योजना बनाइदिनु।", "ne_deva"),
    ("पुराना नछोएका कामहरू हेरेर के हटाउने भनिदिनु।", "ne_deva"),
    ("Is hafte ke saare kaam dekh ke ek plan bana do.", "hi_mix"),
    ("Friday ke sab kaam Monday pe shift karo aur clash batao.", "hi_mix"),
    ("मेरे goals के हिसाब से अगले महीने की योजना बनाओ।", "hi_mix"),
    ("Pichhle mahine kya kya reh gaya, aur kyun, dekh ke batao.", "hi_mix"),
]

CASES = [RouteCase(t, False, s) for t, s in FAST] + [RouteCase(t, True, s) for t, s in AGENT]

# Written on 2026-09-29 after the `TurnRoute` wording was rewritten from misses on CASES, and
# before the new wording saw them: a check that the fix generalizes. Kept out of the gate so
# its baseline keeps one dataset; `--set held-out` runs it.
HELD_OUT_FAST: list[tuple[str, Style]] = [
    ("Put eggs and bread on the shopping list.", "en"),
    ("What time is my dentist appointment?", "en"),
    ("Cancel the reminder about the plumber.", "en"),
    ("Where does Maya work?", "en"),
    ("Done with the tax form.", "en"),
    ("Can you explain what a Roth account is?", "en"),
    ("Ama lai 5 baje phone garna samjhaideu.", "ne_mix"),
    ("Mero list ma ke ke baki chha?", "ne_mix"),
    ("Bihani ko hidai sakiyo.", "ne_mix"),
    ("राम को नम्बर के हो?", "ne_deva"),
    ("आजको बैठक कति बजे हो?", "ne_deva"),
    ("Doodh list mein daal do.", "hi_mix"),
    ("Priya ka birthday kab hai?", "hi_mix"),
    ("Gym wala reminder kal pe kar do.", "hi_mix"),
]
HELD_OUT_AGENT: list[tuple[str, Style]] = [
    ("Clear my Thursday: push every task there to next week and tell me what that breaks.", "en"),
    ("Build me a 10-day plan to finish the thesis draft around my classes.", "en"),
    ("Look over everything I promised people this month and tell me what is overdue.", "en"),
    ("Should I take the Pokhara job or stay? Weigh it against what I said I want.", "en"),
    ("Go through my notes from last week and turn the ideas into tasks with dates.", "en"),
    ("Arko hapta ko kaam deadline anusar milai deu, gym ko din chhodera.", "ne_mix"),
    ("Pohor dekhi ke ke goals chhutyo, heri ra karan bhana.", "ne_mix"),
    ("अर्को महिनाको बजेट र कामको योजना मेरो लक्ष्य अनुसार बनाइदिनु।", "ne_deva"),
    ("सोमबारका सबै काम बुधबार सारेर के ठोक्किन्छ भनिदिनु।", "ne_deva"),
    ("Agle do hafte ki padhai ka plan bana do, exam ke hisaab se.", "hi_mix"),
    ("Mere saare pending kaam dekh ke purane wale hata do.", "hi_mix"),
]
HELD_OUT = [RouteCase(t, False, s) for t, s in HELD_OUT_FAST] + [
    RouteCase(t, True, s) for t, s in HELD_OUT_AGENT
]
