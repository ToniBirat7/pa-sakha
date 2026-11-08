"""What of a reply may be shown while the model is still writing it (#125, report 28 section 4).

The model answers a chat turn with a `ChatReply` as the arguments of its output tool, which
arrive in pieces. Text is passed on only when all of this holds, and code holds it, not the
model:

- the risk flag has arrived and is not `crisis` (a crisis reply is replaced by the crisis
  lines, so none of it is shown);
- a handle of forwarded content is shown as its value, never raw, and one still being
  written at the end of the text waits for its last character.
- the run holds no provider's API data (a calendar read, `llm.provenance`): such a reply
  is shown whole when the turn ends, marked `provider_data`, so a client never hands its
  sentences to a voice that trains as they are written (report 47).

What the turn returns in the end stays the reply: it may differ from what was shown (a note
about waiting approvals, a turn held after its model broke), and a client replaces what it
showed with it."""

import re
from collections.abc import AsyncIterable, Callable
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.messages import (
    AgentStreamEvent,
    PartDeltaEvent,
    PartStartEvent,
    TextPart,
    TextPartDelta,
    ToolCallPart,
    ToolCallPartDelta,
)
from pydantic_core import from_json

from pa_sakha_core.llm.provenance import held

# Text to add to what is shown, or None: what was shown is withdrawn (the model started its
# answer again).
Say = Callable[[str | None], None]

SHOWABLE = ("none", "concern")
OUTPUT_TOOL = "final_result"  # Pydantic AI's name for the tool that carries the output
_OPEN_HANDLE = re.compile(r"\$(q(\d+(\.[a-z0-9_]*)?)?)?$")  # one that may still grow


def showable(written: str, render: Callable[[str], str]) -> str:
    """The reply text that may be shown, given the output written so far (JSON, cut anywhere)."""
    try:
        output = from_json(written, allow_partial="trailing-strings")
    except ValueError:
        return ""
    if not isinstance(output, dict):
        return ""
    reply = output.get("reply")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    # A flag cut short ("no", "con") is not in the list, so text waits for the whole of it.
    if output.get("risk") not in SHOWABLE or not isinstance(reply, str):  # pyright: ignore[reportUnknownMemberType]
        return ""
    return render(_OPEN_HANDLE.sub("", reply))


class Shown:
    """Passes a reply on as it is written. One per turn; `handler` is the agent's event
    stream handler, called once for each model request of the turn."""

    def __init__(self, say: Say, render: Callable[[str], str]) -> None:
        self._say = say
        self._render = render
        self._sent = ""

    async def handler(self, ctx: RunContext[Any], events: AsyncIterable[AgentStreamEvent]) -> None:
        del ctx
        written: dict[int, str] = {}  # the output being written, by part of this response
        async for event in events:
            if isinstance(event, PartStartEvent):
                part = event.part
                if isinstance(part, ToolCallPart) and part.tool_name == OUTPUT_TOOL:
                    written[event.index] = part.args if isinstance(part.args, str) else ""
                elif isinstance(part, TextPart):  # a model that answers in text, as JSON
                    written[event.index] = part.content
                else:
                    continue
            elif isinstance(event, PartDeltaEvent) and event.index in written:
                delta = event.delta
                if isinstance(delta, ToolCallPartDelta) and isinstance(delta.args_delta, str):
                    written[event.index] += delta.args_delta
                elif isinstance(delta, TextPartDelta):
                    written[event.index] += delta.content_delta
                else:
                    continue
            else:
                continue
            if held():  # read from a provider in this run: shown when the turn ends
                continue
            self._show(showable(written[event.index], self._render))

    def _show(self, text: str) -> None:
        if not text or text == self._sent:
            return
        if not text.startswith(self._sent):
            self._say(None)
            self._sent = ""
        self._say(text[len(self._sent) :])
        self._sent = text
