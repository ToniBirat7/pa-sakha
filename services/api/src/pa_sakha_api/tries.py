"""How many links one person may ask Sakha to fetch in a while: a link that fails costs a fetch
too, so tries are counted, not what was kept. Counted in `link_tries`, so every API task sees
the same count (hardening backlog B3: it was each process's memory)."""

from datetime import timedelta
from uuid import UUID, uuid7

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.db.models import LinkTry


class LinkTries:
    def __init__(self, limit: int, window_s: float) -> None:
        self.limit, self.window = limit, timedelta(seconds=window_s)

    async def allow(self, db: AsyncSession, user_id: UUID) -> bool:
        """Whether one more try fits, counted if it does (inside `user_session`). Two tries at
        once wait for each other, so both cannot take the last place."""
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended('link_tries:' || :u, 0))"),
            {"u": str(user_id)},
        )
        mine = LinkTry.user_id == user_id
        await db.execute(delete(LinkTry).where(mine, LinkTry.tried_at <= func.now() - self.window))
        tried = await db.scalar(select(func.count()).select_from(LinkTry).where(mine)) or 0
        if tried >= self.limit:
            return False
        db.add(LinkTry(id=uuid7(), user_id=user_id))
        return True
