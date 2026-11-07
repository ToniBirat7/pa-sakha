"""Every place a user's sealed content lives (report 25 section 1.4).

A job that seals content again under a new key version has to visit all of them; one it does
not know stays under the old key and becomes unreadable when that key is destroyed. So the
list lives here, and a test fails when a binary column is in neither it nor `NOT_SEALED`.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Sealed:
    """One sealed column. Its blobs are bound to the user, `<table>.<column>` and the value of
    `row_id` in the same row (`crypto.field_aad`)."""

    table: str
    row_id: str = "id"
    column: str = "content"


SEALED = (
    Sealed("approvals"),
    Sealed("attachments"),  # the file's name; its bytes are in the blob store, see BLOB
    Sealed("audit_log"),
    Sealed("calendar_events"),
    Sealed("connections"),
    Sealed("debug_captures"),
    Sealed("document_chunks"),
    Sealed("entities"),
    Sealed("episodes"),
    Sealed("events"),
    Sealed("facts"),
    # Every version of a fact is bound to the fact's id, not to its own row.
    Sealed("fact_versions", row_id="fact_id"),
    Sealed("items"),
    # The primary key is the user; the blob is bound to the segment's own id.
    Sealed("memory_index_segments"),
    Sealed("messages"),
    Sealed("messages", column="heard"),  # how much of a spoken reply was heard
    Sealed("pages"),
    Sealed("pending_calendar_connections"),
    Sealed("questions"),
    Sealed("reply_reports"),
    Sealed("rituals"),
    Sealed("speech_tickets"),
    Sealed("task_contexts"),
    Sealed("tasks"),
    Sealed("team_notes"),
)

# An uploaded file's bytes, outside Postgres: bound to this label and the attachment's id.
BLOB = "attachments.blob"

# Binary columns that hold no sealed content: a data key wrapped by the root key.
NOT_SEALED = frozenset({("user_keys", "wrapped_dek")})
