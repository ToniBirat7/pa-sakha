"""Exact figures kept from the provider (ADR 0034, A-73): what a model request carries is
masked on its way out and what the model answers is mapped back on its way in.

The agent, its tools and the caller only ever hold the person's real text. A copy of each
request goes to the model with figures and identifiers as handles ("[m1 money]"); the response
has its handles put back before anything reads it, so a tool gets the real value as its
argument, a quote in an extraction matches the capture, and the reply shows the person their
own figure. One `Vault` serves a whole run, so a figure has the same handle in every request.

A second layer, not a promise: patterns miss what they were not written for, and an intimate
turn still goes only to an endpoint that keeps nothing (ADR 0009).
"""

import dataclasses
import json
import re
from collections.abc import Callable
from typing import Any, cast

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    RetryPromptPart,
    SystemPromptPart,
    TextContent,
    TextPart,
    ThinkingPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import ModelRequestContext

from pa_sakha_core.masking import Vault

# A handle still being written, in every form `Vault.unmask` reads: "[M1 Money", "[ m1" and a
# "$m1" that may yet become "$m12" showed raw, or showed the wrong figure, until they ended.
_OPEN = re.compile(r"(?:\[\s*(?:[mM](?:[0-9]+(?:\b[^\]\n]{0,24})?)?)?|\$\s?(?:m[0-9]*)?)$")


def _strings(value: Any, change: Callable[[str], str]) -> Any:
    """The same value with every string in it changed, keys and text parts too; numbers,
    pictures and the rest as they are."""
    if isinstance(value, str):
        return change(value)
    if isinstance(value, TextContent):
        return dataclasses.replace(value, content=change(value.content))
    if isinstance(value, dict):
        pairs = cast(dict[Any, Any], value).items()
        return {_strings(key, change): _strings(inner, change) for key, inner in pairs}
    if isinstance(value, list | tuple):
        items = [_strings(inner, change) for inner in cast(list[Any], value)]
        return items if isinstance(value, list) else tuple(items)
    return value


def _args(args: Any, change: Callable[[str], str]) -> Any:
    """Tool arguments arrive as a dict or as JSON text: changed inside their strings, so a
    restored value can never break the JSON around it."""
    if not isinstance(args, str):
        return _strings(args, change)
    try:
        return json.dumps(_strings(json.loads(args), change), ensure_ascii=False)
    except ValueError:
        return change(args)


def _message(message: ModelMessage, change: Callable[[str], str]) -> ModelMessage:
    parts: list[Any] = []
    for part in message.parts:
        if isinstance(part, SystemPromptPart | TextPart | ThinkingPart):
            parts.append(dataclasses.replace(part, content=change(part.content)))
        elif isinstance(part, UserPromptPart | ToolReturnPart | RetryPromptPart):
            parts.append(dataclasses.replace(part, content=_strings(part.content, change)))
        elif isinstance(part, ToolCallPart):
            parts.append(dataclasses.replace(part, args=_args(part.args, change)))
        else:
            parts.append(part)
    if isinstance(message, ModelRequest):
        said = message.instructions
        return dataclasses.replace(
            message, parts=parts, instructions=change(said) if said else said
        )
    return dataclasses.replace(message, parts=parts)


def masked_request(
    vault: Vault, context: ModelRequestContext, seen: dict[str, str] | None = None
) -> ModelRequestContext:
    """A copy for the provider; the run's own messages are left as they are. Each request of
    a run carries the ones before it again, so a run passes one `seen` and a text is masked
    once (a turn of three requests took 13 ms without it)."""
    seen = {} if seen is None else seen

    def mask(text: str) -> str:
        if text not in seen:
            seen[text] = vault.mask(text)
        return seen[text]

    # Only a model's own parts may hold a handle the vault gave out; a request's parts are
    # the person's words, our prompt and tools' results, which can carry someone else's.
    def strict(text: str) -> str:
        key = f"\0{text}"  # its own place in `seen`: the same words may differ when theirs
        if key not in seen:
            seen[key] = vault.mask(text, theirs=True)
        return seen[key]

    parameters = context.model_request_parameters
    said = parameters.instruction_parts
    if said:
        hidden = [dataclasses.replace(p, content=strict(p.content)) for p in said]
        parameters = dataclasses.replace(parameters, instruction_parts=hidden)
    return dataclasses.replace(
        context,
        messages=[
            _message(m, strict if isinstance(m, ModelRequest) else mask) for m in context.messages
        ],
        model_request_parameters=parameters,
    )


def restored(vault: Vault, response: ModelResponse) -> ModelResponse:
    answered = _message(response, vault.unmask)
    assert isinstance(answered, ModelResponse)
    return answered


def restored_so_far(vault: Vault, text: str) -> str:
    """Text still being written, as the person may see it: handles put back, and one cut off
    at the end left out until its last character arrives."""
    return vault.unmask(_OPEN.sub("", text))
