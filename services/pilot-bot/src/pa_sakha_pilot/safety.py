"""Pilot-only safety text and onboarding choices; the screens live in pa_sakha_core.safety."""

from pa_sakha_core.safety import CRISIS_LINES as CRISIS_LINES
from pa_sakha_core.safety import FIRST_LINE
from pa_sakha_core.safety import Country as Country
from pa_sakha_core.safety import crisis_message as crisis_message
from pa_sakha_core.safety import is_crisis as is_crisis
from pa_sakha_core.safety import is_personal as is_personal

COUNTRIES: dict[Country, str] = {
    "NP": "Nepal",
    "IN": "India",
    "US": "United States",
    "GB": "United Kingdom",
    "OTHER": "Somewhere else",
}
DEFAULT_TIMEZONES: dict[Country, str | None] = {
    "NP": "Asia/Kathmandu",
    "IN": "Asia/Kolkata",
    "US": "America/New_York",
    "GB": "Europe/London",
    "OTHER": None,
}


def personal_redirect(country: Country | None) -> str:
    line = FIRST_LINE[country] if country else "a crisis line"
    return (
        "During this pilot I don't go into health, relationships or other very personal "
        "topics, so I'll stay with your plans. If something is weighing on you, talking to "
        f"someone you trust or a professional can help, and if you're not safe, call {line}."
    )
