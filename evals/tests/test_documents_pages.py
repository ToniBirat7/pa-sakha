import hashlib
import json
from pathlib import Path

import pytest

from pa_sakha_evals.documents import draw
from pa_sakha_evals.documents.cases import CASES
from pa_sakha_evals.documents.read import parse, prompt


def test_every_page_is_drawn_and_is_the_image_the_manifest_names() -> None:
    manifest = json.loads(draw.MANIFEST.read_text())
    assert len(CASES) == 60 and len(manifest) == len(draw.EVERY) == 71
    for case in CASES:
        data, media = draw.image(case)
        photo = case.condition != "clean"
        assert media == ("image/jpeg" if photo else "image/png"), case.id
        assert data[:3] == (b"\xff\xd8\xff" if photo else b"\x89PN"), case.id
        assert 5_000 < len(data) < 400_000, case.id


def test_an_image_that_changed_on_disk_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = CASES[0]
    name = next(iter(n for n in json.loads(draw.MANIFEST.read_text()) if n.startswith(case.id)))
    folder = tmp_path / "pages"
    folder.mkdir()
    (folder / name).write_bytes(b"not the page")
    (folder / "manifest.json").write_text(
        json.dumps({name: hashlib.sha256(b"the page").hexdigest()})
    )
    monkeypatch.setattr(draw, "FIXTURES", folder)
    monkeypatch.setattr(draw, "MANIFEST", folder / "manifest.json")
    with pytest.raises(ValueError, match="draw the pages again"):
        draw.image(case)


def test_a_page_shows_its_lines_hides_one_field_and_is_the_same_each_time() -> None:
    for case in CASES:
        html = draw.page(case)
        assert html == draw.page(case)
        assert html.count('class="blot"') == (1 if case.hidden else 0), case.id
        assert ("rotateZ" in html) == (case.condition != "clean"), case.id
    clean, hard = draw.look(CASES[0]), draw.look(next(c for c in CASES if c.condition == "hard"))
    assert clean == draw.Look() and hard.quality < 70 and hard.blur > 1


def test_a_reply_is_read_as_fields_and_nothing_else() -> None:
    case = next(c for c in CASES if c.kind == "bill")
    asked = prompt(case)
    assert "utility bill" in asked and "- due: the due date" in asked
    reply = """Here are the fields:
- payee: Nepal Electricity Authority
* **amount**: Rs. 2,340.50
due: `2083-06-29`
phone: 9800000000
amount: Rs. 9,999
not a field line"""
    assert parse(case, reply) == {
        "payee": "Nepal Electricity Authority",
        "amount": "Rs. 2,340.50",  # the first answer for a field stands
        "due": "2083-06-29",
    }
    routine = next(c for c in CASES if c.kind == "routine")
    assert "- row2.start: the start time, row 2 of the table" in prompt(routine)
