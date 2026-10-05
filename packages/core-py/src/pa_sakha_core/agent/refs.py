"""Short refs in place of row ids in what a model reads and writes (report 30, X3).

A row id is a UUID: 36 characters that carry nothing a model can use, cost about twenty
tokens each, and can be miscopied one character at a time into another id that looks just as
real. A prompt shows "r12" instead and code maps it back, so an id the model makes up names
nothing and is refused, and a prompt with hundreds of facts is a third shorter.

One `Refs` lives for one model run. Refs are numbered in the order ids first appear, so the
start of a prompt that has not changed reads the same on the next turn (a provider's prefix
cache needs that); a ref means nothing outside its run and is never stored.
"""

import re
from typing import Any, cast

UUID_TEXT = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
REF = re.compile(r"r[1-9]\d*")
# Said in a tool's schema where an argument is an id, in place of `format: uuid`.
HOW = 'An id as shown to you, such as "r12"'


class UnknownRefError(ValueError):
    """The model gave a ref it was never shown."""


class Refs:
    def __init__(self) -> None:
        self._short: dict[str, str] = {}
        self._long: dict[str, str] = {}

    def shorten(self, text: str) -> str:
        """`text` with every row id replaced by its ref."""

        def short(found: re.Match[str]) -> str:
            long = found.group()
            if long not in self._short:
                self._short[long] = f"r{len(self._short) + 1}"
                self._long[self._short[long]] = long
            return self._short[long]

        return UUID_TEXT.sub(short, text)

    def expand(self, value: str) -> str:
        """The id a ref names. Anything that is not a ref is returned as it is, for the
        caller's own validation to judge; a ref that was never shown is refused."""
        ref = value.strip("[] ")
        if not REF.fullmatch(ref):
            return value
        if ref not in self._long:
            raise UnknownRefError(f'There is no "{ref}". Use an id exactly as it was shown to you')
        return self._long[ref]

    def expand_args(self, args: dict[str, Any], ids: frozenset[str]) -> dict[str, Any]:
        """`args` with the refs in its id arguments (`ids`, from `model_schema`) mapped back."""
        return {name: self._mapped(value) if name in ids else value for name, value in args.items()}

    def _mapped(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.expand(value)
        if isinstance(value, list):  # a list of ids the model says it was shown
            entries = cast(list[Any], value)
            return [self._long.get(e.strip("[] "), e) if isinstance(e, str) else e for e in entries]
        return value


def model_schema(schema: dict[str, Any]) -> tuple[dict[str, Any], frozenset[str]]:
    """A tool's argument schema as the model is shown it, and the names of its id arguments:
    where the tool takes a row id the model is asked for a ref."""
    properties: dict[str, dict[str, Any]] = schema.get("properties", {})
    lists = frozenset(name for name, said in properties.items() if said.get("refs"))
    ids = frozenset(name for name, said in properties.items() if _is_id(said))
    shown = {
        name: (
            {"type": "string", "description": f"{said['description']}. {HOW}"}
            if "description" in said
            else {"type": "string", "description": HOW}
        )
        | ({"default": said["default"]} if "default" in said else {})
        if name in ids
        else {key: value for key, value in said.items() if key != "refs"}
        for name, said in properties.items()
    }
    return schema | {"properties": shown}, ids | lists


def _is_id(said: dict[str, Any]) -> bool:
    options: list[dict[str, Any]] = said.get("anyOf", [said])
    return any(option.get("format") == "uuid" for option in options)
