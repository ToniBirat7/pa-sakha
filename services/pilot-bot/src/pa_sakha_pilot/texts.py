"""Every fixed message the bot sends. Keep in step with docs/legal/pilot-consent.md and
docs/legal/ai-disclosure.md; product copy never says therapy, counselling or treatment."""

from pa_sakha_core.db.models import Ritual
from pa_sakha_pilot.settings import PilotSettings

DISCLOSURE = "Reminder: I'm Sakha, an AI assistant, not a person."

# The four confirmations in pilot-consent.md, asked one at a time.
CONSENT_QUESTIONS = (
    "I am 18 or older.",
    "I understand Sakha is an AI, that the person running this pilot reads the conversations, "
    "and that Sakha is not for emergencies or health advice.",
    "I agree that my messages are stored encrypted as described, and sent to the AI providers "
    "listed (OpenAI, Anthropic or Google), outside my country, which keep them for 30 to 55 "
    "days to detect abuse and do not train on them.",
    "I understand I can send /stop or /delete at any time.",
)


def intro(consent_url: str) -> str:
    return (
        "Hi, I'm Sakha, an AI planning assistant in a small pilot. For 3 weeks I'll send a "
        "short morning plan prompt and an evening check-in.\n\n"
        "Before we start: I'm an AI, and the person running the pilot reads the conversations. "
        "I'm not for emergencies or health advice, and during the pilot I stay with planning "
        "rather than very personal topics. Telegram chats with bots are not end-to-end "
        f"encrypted.\n\nPlease read the full details first: {consent_url}\n\n"
        "Then confirm each point. If you say no to any, I delete everything and stop."
    )


ASK_COUNTRY = (
    "Thanks. Where are you? This sets your reminder times and the help lines I show if you "
    "ever need them."
)


def welcome(settings: PilotSettings, timezone: str | None) -> str:
    when = (
        f"I'll message you around {settings.morning_at:%H:%M} and {settings.evening_at:%H:%M} "
        f"your time ({timezone})."
        if timezone
        else "Send /timezone followed by your time zone, for example /timezone Asia/Dubai, so I "
        "know when to message you."
    )
    return f"{DISCLOSURE}\n\nYou're in. {when}\n\n{HELP}"


HELP = (
    "Reply to my prompts in English, Nepali or Hindi. Commands:\n"
    "/stop - stop the daily prompts\n"
    "/start - start them again\n"
    "/timezone Area/City - change your time zone\n"
    "/delete - stop and delete everything I hold about you"
)
RESUMED = "Welcome back. Your daily prompts are on again."
STOPPED = "Okay, no more prompts. Send /start to begin again, or /delete to remove your data."
DELETED = "Done. I've stopped and deleted your messages and your Telegram id."
DECLINED = "No problem. I've deleted everything from this chat and won't message you again."
SEND_START = "Please send /start to begin."
DAILY_LIMIT = "I've reached today's limit for this pilot. Let's pick this up tomorrow."
REPLY_FAILED = "Sorry, I couldn't reply just now. Please try again in a few minutes."
TIMEZONE_HELP = "Send /timezone followed by a time zone name, for example /timezone Asia/Kathmandu."


def timezone_set(name: str) -> str:
    return f"Time zone set to {name}."


RITUAL_PROMPTS: dict[Ritual, str] = {
    "morning": (
        "Good morning. What are the one to three things that matter most today? "
        "Tell me in any order and I'll help you pick a first small step."
    ),
    "evening": (
        "Evening check-in: what got done today, what moves to tomorrow, and one thing that "
        "went well?"
    ),
}


def founder_alert(telegram_id: int) -> str:
    """Who to review, never what they said."""
    return (
        f"Crisis screen matched for participant {telegram_id}; resources were sent. Review "
        f"today: python -m pa_sakha_pilot.admin read {telegram_id} --reason crisis-review"
    )
