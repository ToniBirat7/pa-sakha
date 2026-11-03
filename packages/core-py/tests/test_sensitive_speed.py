"""Keep the faster sensitivity and crisis screens equal to their original implementations."""

import ast
import json
import random
import re
from pathlib import Path
from typing import cast

from pa_sakha_core.safety import (
    _CRISIS_SHAPES,  # pyright: ignore[reportPrivateUsage]
    CRISIS_TERMS,
    PERSONAL_TERMS,
    SENSITIVE_TERMS,
    SENSITIVE_WORDS,
    _fold,  # pyright: ignore[reportPrivateUsage]
    is_crisis,
    is_personal,
    is_sensitive,
    normalize,
)

ROOT = Path(__file__).resolve().parents[3]


def _old_pattern(terms: tuple[str, ...]) -> re.Pattern[str]:
    parts = [re.escape(t) if re.search(r"[ऀ-ॿ]", t) else rf"(?<![a-z]){re.escape(t)}" for t in terms]
    return re.compile("|".join(parts))


_OLD_SENSITIVE = re.compile(
    _old_pattern(SENSITIVE_TERMS).pattern + "|" + rf"\b({'|'.join(SENSITIVE_WORDS)})\b"
)
_OLD_PERSONAL = _old_pattern(PERSONAL_TERMS)
_OLD_CRISIS = re.compile(
    "|".join((_old_pattern(tuple(_fold(t) for t in CRISIS_TERMS)).pattern, *_CRISIS_SHAPES))
)


def _old_is_crisis(text: str) -> bool:
    return _OLD_CRISIS.search(_fold(normalize(text))) is not None


def _old_is_personal(text: str) -> bool:
    return _OLD_PERSONAL.search(normalize(text)) is not None


def _old_is_sensitive(text: str) -> bool:
    return _OLD_SENSITIVE.search(normalize(text)) is not None or _old_is_personal(text)


def _source_strings(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    strings = {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    bindings = dict[str, str]()
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Tuple):
            names = node.targets[0].elts
            try:
                values = ast.literal_eval(node.value)
            except ValueError, TypeError:
                continue
            if isinstance(values, tuple):
                bindings.update(
                    (name.id, value)
                    for name, value in zip(names, cast("tuple[object, ...]", values), strict=True)
                    if isinstance(name, ast.Name) and isinstance(value, str)
                )
    for node in ast.walk(tree):
        if not isinstance(node, ast.JoinedStr):
            continue
        if any(
            isinstance(part, ast.FormattedValue) and not isinstance(part.value, ast.Name)
            for part in node.values
        ):
            continue
        names = {
            part.value.id
            for part in node.values
            if isinstance(part, ast.FormattedValue) and isinstance(part.value, ast.Name)
        }
        missing = names - bindings.keys()
        if missing not in (set(), {"unseen"}):
            continue
        substitutions = ("",) if not missing else tuple(s for s in strings if len(s) == 1)
        for unseen in substitutions:
            values = bindings | {"unseen": unseen}
            if not names <= values.keys():
                continue
            parts = list[str]()
            for part in node.values:
                if isinstance(part, ast.Constant) and isinstance(part.value, str):
                    parts.append(part.value)
                elif isinstance(part, ast.FormattedValue) and isinstance(part.value, ast.Name):
                    parts.append(values[part.value.id])
                else:
                    break
            else:
                strings.add("".join(parts))
    return strings


def _crisis_inputs() -> set[str]:
    path = ROOT / "evals/src/pa_sakha_evals/crisis/cases.py"
    tree = ast.parse(path.read_text())
    names = {"CATCH", "PASS", "MINOR", "NOT_MINOR"}
    return {
        text
        for node in tree.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id in names
        and node.value is not None
        for _, text in ast.literal_eval(node.value)
    }


def _dump_inputs() -> set[str]:
    fixtures = ROOT / "evals/fixtures"
    paths = (
        fixtures / "sakhamembench-dumps-v2.jsonl",
        fixtures / "sakhamembench-followups-v1.jsonl",
    )
    return {json.loads(line)["text"] for path in paths for line in path.read_text().splitlines()}


def test_original_and_fast_screens_agree_on_existing_inputs() -> None:
    strings = set[str]()
    for name in ("test_safety.py", "test_masking.py"):
        strings.update(_source_strings(ROOT / "packages/core-py/tests" / name))
    strings.update(_crisis_inputs())
    strings.update(_dump_inputs())
    for text in strings:
        assert is_sensitive(text) == _old_is_sensitive(text), repr(text)
        assert is_personal(text) == _old_is_personal(text), repr(text)
        assert is_crisis(text) == _old_is_crisis(text), repr(text)


def test_original_and_fast_screens_agree_on_seeded_random_text() -> None:
    rng = random.Random(341876)
    alphabet = "abcXYZmnoprst ०१२३४५६७८९0123456789.,!?:;()'\u200bकखगघचजटतनपमयरलवसहािीुेो्"  # noqa: RUF001 (Devanagari digits)
    terms = SENSITIVE_TERMS + SENSITIVE_WORDS + PERSONAL_TERMS + CRISIS_TERMS
    for _ in range(10000):
        before = "".join(rng.choices(alphabet, k=rng.randrange(50)))
        after = "".join(rng.choices(alphabet, k=rng.randrange(50)))
        text = before + (rng.choice(terms) if rng.randrange(4) else "") + after
        assert is_sensitive(text) == _old_is_sensitive(text), repr(text)
        assert is_personal(text) == _old_is_personal(text), repr(text)
        assert is_crisis(text) == _old_is_crisis(text), repr(text)
