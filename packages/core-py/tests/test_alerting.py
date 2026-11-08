"""Alerts reach a person: once per fault, never as a flood, and with nothing a person wrote."""

import asyncio
import logging
import re
from pathlib import Path
from urllib.parse import parse_qs

import httpx2
from pydantic import SecretStr

from pa_sakha_core.alerting import PUSHOVER, Alerts, ErrorsToAlerts, Pushover, create_alerts
from pa_sakha_core.settings import Settings


class Phone:
    def __init__(self) -> None:
        self.told: list[tuple[str, bool]] = []

    async def send(self, message: str, *, urgent: bool) -> None:
        self.told.append((message, urgent))


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


async def test_a_fault_that_goes_on_alerts_once_until_the_gap_has_passed() -> None:
    phone, clock = Phone(), Clock()
    alerts = Alerts(phone, gap=6 * 3600, clock=clock)
    assert await alerts.tell("provider watch:\nfast: 40% unanswered", key="provider watch")
    clock.now = 3600
    assert not await alerts.tell("provider watch:\nfast: 55% unanswered", key="provider watch")
    assert await alerts.tell("service level:\nchat 91%", key="service level")
    clock.now = 6 * 3600
    assert await alerts.tell("provider watch:\nfast: 60% unanswered", key="provider watch")
    assert [m.splitlines()[1] for m, _ in phone.told] == [
        "fast: 40% unanswered",
        "chat 91%",
        "fast: 60% unanswered",
    ]


async def test_a_new_finding_is_not_hidden_by_one_that_goes_on() -> None:
    phone, clock = Phone(), Clock()
    alerts = Alerts(phone, clock=clock)
    assert await alerts.tell("slot 3 at 82%", keys=["slot # at #%"])
    clock.now = 3600
    assert not await alerts.tell("slot 3 at 85%", keys=["slot # at #%"])
    both = ["slot # at #%", "fast: # of # unanswered"]
    assert await alerts.tell("slot 3 at 88%\nfast: 0 of 40 unanswered", keys=both)
    clock.now = 2 * 3600
    assert not await alerts.tell("slot 3 at 90%\nfast: 0 of 41 unanswered", keys=both)
    assert len(phone.told) == 2


async def test_many_different_faults_in_an_hour_do_not_become_a_flood() -> None:
    phone, clock = Phone(), Clock()
    alerts = Alerts(phone, hourly=3, clock=clock)
    assert [await alerts.tell(f"fault {n}") for n in range(5)] == [True, True, True, False, False]
    clock.now = 3600
    assert await alerts.tell("fault 5")
    assert len(phone.told) == 4


async def test_with_no_sender_or_a_failing_one_nothing_is_raised() -> None:
    assert not await Alerts(None).tell("anything")

    class Down:
        async def send(self, message: str, *, urgent: bool) -> None:
            raise httpx2.ConnectError("no route")

    assert not await Alerts(Down()).tell("anything")


async def test_an_alert_that_did_not_go_out_is_tried_again_at_the_next_finding() -> None:
    """Not six hours later: nobody was told. A refusal (4xx) is the exception, since
    Pushover blocks an address that keeps sending what it refuses."""

    class Flaky:
        def __init__(self) -> None:
            self.answers: list[int] = [503, 200, 401, 200]
            self.told: list[str] = []

        async def send(self, message: str, *, urgent: bool) -> None:
            status = self.answers.pop(0)
            request = httpx2.Request("POST", PUSHOVER)
            httpx2.Response(status, request=request).raise_for_status()
            self.told.append(message)

    phone, clock = Flaky(), Clock()
    alerts = Alerts(phone, clock=clock)
    assert not await alerts.tell("provider watch:\nfast: 40%", key="provider watch")
    clock.now = 3600
    assert await alerts.tell("provider watch:\nfast: 55%", key="provider watch")
    assert not await alerts.tell("service level:\nchat 91%", key="service level")  # refused
    clock.now = 2 * 3600
    assert not await alerts.tell("service level:\nchat 90%", key="service level")
    assert phone.told == ["provider watch:\nfast: 55%"] and len(phone.answers) == 1


async def test_an_error_record_alerts_with_its_template_and_never_its_values() -> None:
    phone = Phone()
    handler = ErrorsToAlerts(Alerts(phone))
    logger = logging.getLogger("pa_sakha_core.test_alerting")
    logger.addHandler(handler)
    try:
        logger.warning("a warning is not an alert")
        logger.error("sorting failed for %s: %s", "0199-user-id", "Aama's medicine")
        await asyncio.sleep(0)
        await asyncio.sleep(0)
    finally:
        logger.removeHandler(handler)
    assert phone.told == [("pa_sakha_core.test_alerting: sorting failed for %s: %s", True)]


async def test_pushover_gets_the_message_and_a_priority_and_is_off_without_its_settings() -> None:
    seen: list[dict[str, list[str]]] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        assert str(request.url) == PUSHOVER
        seen.append(parse_qs(request.content.decode()))
        return httpx2.Response(200, json={"status": 1})

    def settings(**given: SecretStr) -> Settings:
        return Settings(_env_file=None, environment="test", **given)  # pyright: ignore[reportCallIssue]

    async with httpx2.AsyncClient(transport=httpx2.MockTransport(answer)) as http:
        await Pushover(http, "app", "person").send("chat 91%", urgent=True)
        assert seen == [
            {
                "token": ["app"],
                "user": ["person"],
                "title": ["Sakha"],
                "message": ["chat 91%"],
                "priority": ["1"],
            }
        ]
        on = settings(alert_pushover_token=SecretStr("app"), alert_pushover_user=SecretStr("me"))
        assert await create_alerts(on, http).tell("x" * 2000)
        assert len(seen[1]["message"][0]) == 1024 and seen[1]["priority"] == ["0"]
        half = settings(alert_pushover_token=SecretStr("app"))
        assert not await create_alerts(half, http).tell("only one of the two is set")
        assert len(seen) == 2


def test_no_error_record_builds_its_message_from_values() -> None:
    """The template is what leaves, so it must be written out in the code: a message built
    with an f-string or by joining would carry its values to the sender's service."""
    root = Path(__file__).parents[3]
    built = re.compile(r"\b(log|logger|logging)\.(error|exception|critical)\(\s*(f[\"']|[^\"'\s)])")
    sources = [*root.glob("services/*/src/**/*.py"), *root.glob("packages/*/src/**/*.py")]
    found = [p.name for p in sources if built.search(p.read_text(encoding="utf-8"))]
    assert found == []
