"""How much of the server's voice one person may use in an hour: the clips heard and the
sentences said. The beta refuses no spend (`settings.caps_on`), so without this one signed-in
token could spend the free keys every tester shares (hardening backlog N41). Counted in
`voice_tries`, so every API process sees one count; a row holds no words and no audio."""

from datetime import timedelta
from typing import Literal
from uuid import UUID, uuid7

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.db.models import VoiceTry

type Kind = Literal["hear", "say"]

WINDOW = timedelta(hours=1)
# A clip every twelve seconds for the hour, and four sentences a clip said back.
LIMITS: dict[Kind, int] = {"hear": 300, "say": 1200}


async def allow(db: AsyncSession, user_id: UUID, kind: Kind) -> bool:
    """Whether one more fits in the hour, counted if it does (inside `user_session`). Two at
    once wait for each other, so both cannot take the last place."""
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended('voice_tries:' || :k || :u, 0))"),
        {"k": kind, "u": str(user_id)},
    )
    mine = (VoiceTry.user_id == user_id) & (VoiceTry.kind == kind)
    await db.execute(delete(VoiceTry).where(mine, VoiceTry.tried_at <= func.now() - WINDOW))
    tried = await db.scalar(select(func.count()).select_from(VoiceTry).where(mine)) or 0
    if tried >= LIMITS[kind]:
        return False
    db.add(VoiceTry(id=uuid7(), user_id=user_id, kind=kind))
    return True
