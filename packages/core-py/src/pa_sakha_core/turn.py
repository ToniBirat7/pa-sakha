"""Which chat turn is running: the id of the person's message it answers (ADR 0030, A-46).

What a turn writes carries this id (`turn_id` on items, approvals, questions and audit rows,
filled in by the column's default), so a turn that is run again after its process died can
see what the first attempt already did and repeat none of it. No content.
"""

from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import UUID

_TURN: ContextVar[UUID | None] = ContextVar("turn", default=None)


def current() -> UUID | None:
    """The turn in progress; None outside a chat turn (a dump, a ritual, an approval)."""
    return _TURN.get()


@contextmanager
def answering(message_id: UUID | None) -> Generator[None]:
    token = _TURN.set(message_id)
    try:
        yield
    finally:
        _TURN.reset(token)
