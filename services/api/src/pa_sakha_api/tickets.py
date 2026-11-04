"""One sentence of a reply waiting to be streamed in Sakha's voice (report 43 step 4).

A phone's player can only open an address, with headers but with no body, so the sentence is
handed over first and its stream is asked for by a random ticket. The sentence lives in this
process's memory until its stream is opened once or five minutes pass; it is never stored or
logged, and the address carries no content. One process holds its own tickets, so a deploy
with several processes needs the stream asked of the one that took the sentence (the API runs
one process today)."""

import secrets
import time
from dataclasses import dataclass
from uuid import UUID

TTL_S = 300.0  # a reply's later sentences wait behind its first
MOST = 500  # tickets held at once, all people together; the oldest goes first


@dataclass(frozen=True)
class Ticket:
    user_id: UUID
    text: str
    until: float


class Tickets:
    def __init__(self) -> None:
        self._held: dict[str, Ticket] = {}

    def put(self, user_id: UUID, text: str) -> str:
        now = time.monotonic()
        self._held = {k: t for k, t in self._held.items() if t.until > now}
        while len(self._held) >= MOST:
            del self._held[next(iter(self._held))]
        ticket = secrets.token_urlsafe(18)
        self._held[ticket] = Ticket(user_id, text, now + TTL_S)
        return ticket

    def take(self, ticket: str, user_id: UUID) -> str | None:
        """The sentence, once, to the person who handed it over."""
        held = self._held.get(ticket)
        if held is None or held.user_id != user_id or held.until <= time.monotonic():
            return None
        del self._held[ticket]
        return held.text
