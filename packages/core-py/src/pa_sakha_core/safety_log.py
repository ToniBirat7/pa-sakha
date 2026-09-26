"""What the safety screens record: aggregate crisis counts and minor-signal restrictions."""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.db.models import CrisisActivation, User

Surface = Literal["chat", "dump", "onboarding"]
Layer = Literal["rules", "model"]
MINOR_REPLY = (
    "Sakha is only for adults (18 and over), so I've paused your account. If that's a mistake, "
    "confirm you're an adult in the app to carry on."
)


async def record_crisis(db: AsyncSession, surface: Surface, layer: Layer) -> None:
    """One protocol activation, counted per UTC day with no user attached (SB 243)."""
    upsert = pg_insert(CrisisActivation).values(
        day=datetime.now(UTC).date(), surface=surface, layer=layer, count=1
    )
    await db.execute(
        upsert.on_conflict_do_update(
            index_elements=[CrisisActivation.day, CrisisActivation.surface, CrisisActivation.layer],
            set_={"count": CrisisActivation.count + 1},
        )
    )


async def restrict_minor(db: AsyncSession, user_id: UUID) -> None:
    """Product routes stop until the person confirms again that they are an adult."""
    await db.execute(
        update(User)
        .where(User.id == user_id, User.restricted_at.is_(None))
        .values(restricted_at=datetime.now(UTC))
    )
