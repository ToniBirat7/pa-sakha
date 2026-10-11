"""Which chat turn is running: the id of the person's message it answers (ADR 0030, A-46).

What a turn writes carries this id (`turn_id` on items, approvals, questions and audit rows,
filled in by the column's default), so a turn that is run again after its process died can
see what the first attempt already did and repeat none of it. No content.
"""

import hashlib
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


# Which process this is, when it has said so (the API with its workflows running does): the
# id it runs under, for which it holds an advisory lock as long as it lives
# (`pa_sakha_api.alive`). A message is stored with it, so a message left unanswered by a
# process that is gone can be told from one whose turn is still running. Not content.
_process: dict[str, str | None] = {"id": None}


def run_as(executor_id: str | None) -> None:
    _process["id"] = executor_id


def process() -> str | None:
    return _process["id"]


def lock_key(executor_id: str) -> int:
    """The advisory lock that says this process is alive: a signed 64-bit number."""
    return int.from_bytes(hashlib.sha256(executor_id.encode()).digest()[:8], signed=True)
