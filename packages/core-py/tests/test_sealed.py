from sqlalchemy import LargeBinary

from pa_sakha_core.db.models import Base
from pa_sakha_core.db.sealed import NOT_SEALED, SEALED


def test_every_binary_column_is_a_known_sealed_place_or_a_named_exception() -> None:
    """A new sealed table that is not listed would be skipped by a re-seal and lost when its
    key version is destroyed (report 25 section 5)."""
    binary = {
        (table.name, column.name)
        for table in Base.metadata.sorted_tables
        for column in table.columns
        if isinstance(column.type, LargeBinary)
    }
    listed = {(place.table, place.column) for place in SEALED}
    assert len(listed) == len(SEALED)  # nothing listed twice
    assert not listed & NOT_SEALED
    assert binary - listed - NOT_SEALED == set(), "add it to pa_sakha_core.db.sealed"
    assert (listed | NOT_SEALED) - binary == set(), "listed, but no such column any more"


def test_each_sealed_place_names_a_row_id_and_a_user_that_exist() -> None:
    for place in SEALED:
        columns = Base.metadata.tables[place.table].columns
        assert place.row_id in columns, place
        assert "user_id" in columns, place  # what the blob is bound to, and what RLS scopes
