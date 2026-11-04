"""Whether a model run holds a provider's API data (report 47 section 1).

Google's Workspace policy forbids "using user data to create, train, or improve a machine
learning or artificial intelligence model beyond that specific user's personalized model",
for "data derived from" its scopes, and the free Gemini keys use what they get to improve
Google's models, with human reviewers. So once a run holds such data (a calendar event read
by a tool, a plan's calendar lines), no later request of that run may go to an endpoint that
trains, whatever the founder's decisions allow for the person's own words (A-92, A-97);
masking does not change it. The router wraps every training endpoint to refuse such a
request (`llm.router.NotOnProviderData`), so its chain falls through to one that does not
train, or the run fails rather than send it.
"""

from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar

# What the run being served holds, by source ("google"); None outside `LlmRuntime.run`. A
# list, so a tool that runs in a task of its own adds to the run's own.
_HELD: ContextVar[list[str] | None] = ContextVar("provider_data", default=None)


@contextmanager
def run_holding(*sources: str) -> Generator[None]:
    """The scope of one run, holding `sources` from its start (a prompt built from them)."""
    token = _HELD.set(list(sources))
    try:
        yield
    finally:
        _HELD.reset(token)


def hold(source: str) -> None:
    """The run now holds `source`'s API data: its later requests go to no training endpoint.
    Called where such data is put in front of a model, as a tool returns it."""
    held = _HELD.get()
    if held is None:  # no run: a tool called outside one, as in its own tests
        return
    held.append(source)


def held() -> tuple[str, ...]:
    """The sources the run being served holds."""
    return tuple(_HELD.get() or ())
