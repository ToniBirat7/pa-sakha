from datetime import datetime
from uuid import UUID, uuid7

from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.crypto import field_aad, key_version_of, open_sealed, seal
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Event, Trust
from pa_sakha_core.safety import visible


async def append_event(
    session: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    *,
    source: str,
    trust: Trust,
    text: str,
    occurred_at: datetime | None = None,
    client_id: UUID | None = None,
    event_id: UUID | None = None,
) -> UUID:
    """Append an immutable raw event with its text sealed under the user's current key.
    `occurred_at` is when it happened, if not now (an import, a replayed history). Characters
    nobody can see are left out: the user vouches for what they saw, not for what was hidden
    in something they pasted. `event_id` is given when the event is another row's text read
    again, a chat message's, so that what the turn wrote is found from the event."""
    text, _ = visible(text)
    event_id = event_id or uuid7()
    version, dek = await keyring.current(session, user_id)
    content = seal(
        dek, version, text.encode(), aad=field_aad(user_id, "events", "content", event_id)
    )
    event = Event(
        id=event_id,
        user_id=user_id,
        source=source,
        trust=trust,
        content=content,
        client_id=client_id,
    )
    if occurred_at is not None:
        event.occurred_at = occurred_at
    session.add(event)
    await session.flush()
    return event_id


async def read_event_text(session: AsyncSession, keyring: Keyring, event_id: UUID) -> str | None:
    """Decrypted event text, or None if the event is absent or not visible to this user."""
    event = await session.get(Event, event_id)
    if event is None:
        return None
    dek = await keyring.get(session, event.user_id, key_version_of(event.content))
    aad = field_aad(event.user_id, "events", "content", event.id)
    return open_sealed(dek, event.content, aad=aad).decode()
