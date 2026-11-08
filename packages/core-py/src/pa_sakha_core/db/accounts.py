from dataclasses import dataclass
from uuid import UUID, uuid7

from sqlalchemy import Uuid, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import (
    Identity,
    IdentityDeletionOwed,
    ModelCall,
    UsageDailyGlobal,
    User,
)
from pa_sakha_core.db.session import scope, user_session


@dataclass(frozen=True)
class Account:
    user_id: UUID
    created: bool


async def create_account(sessions: async_sessionmaker[AsyncSession], keyring: Keyring) -> UUID:
    """Create a user and their first data key in one transaction."""
    user_id = uuid7()
    async with user_session(sessions, user_id) as session:
        session.add(User(id=user_id))
        await session.flush()
        await keyring.create(session, user_id)
    return user_id


async def find_identity(
    sessions: async_sessionmaker[AsyncSession], provider: str, subject: str
) -> UUID | None:
    """User id for an auth provider's subject, via the narrow `identity_user_id()` lookup."""
    async with sessions() as session, session.begin():
        return await _whose(session, provider, subject)


async def _whose(session: AsyncSession, provider: str, subject: str) -> UUID | None:
    return await session.scalar(select(func.identity_user_id(provider, subject, type_=Uuid)))


async def signed_in_user(
    sessions: async_sessionmaker[AsyncSession], provider: str, subject: str
) -> User | None:
    """The account behind a sign-in, read as its owner, or None when there is none (never
    signed in here, or deleted). One transaction on one connection: every signed-in request
    asks this, and two lookups took a second connection from the pool for each."""
    async with sessions() as session, session.begin():
        user_id = await _whose(session, provider, subject)
        if user_id is None:
            return None
        await scope(session, user_id)
        return await session.get(User, user_id)


async def account_for_identity(
    sessions: async_sessionmaker[AsyncSession], keyring: Keyring, provider: str, subject: str
) -> Account:
    """The account behind a sign-in, created on first sign-in (user, identity, data key).

    Concurrent first sign-ins race on the identity's primary key; the loser's transaction
    rolls back whole and it reads the winner's account.
    """
    for _ in range(2):
        if (user_id := await find_identity(sessions, provider, subject)) is not None:
            return Account(user_id, created=False)
        user_id = uuid7()
        try:
            async with user_session(sessions, user_id) as session:
                session.add(User(id=user_id))
                await session.flush()
                session.add(Identity(provider=provider, subject=subject, user_id=user_id))
                await session.flush()
                await keyring.create(session, user_id)
        except IntegrityError:
            continue
        return Account(user_id, created=True)
    raise RuntimeError(f"could not resolve {provider} identity after a concurrent sign-in")


# The version of the notice of who reads what (packages/ts-core/src/privacy.ts, READERS): a
# person accepts it with the 18+ confirmation, before anything of theirs is collected (Nepal's
# Privacy Act 2075 s.23, ADR 0039). A change to what it says, or to who reads, raises it, and
# everyone is asked again. ts-core's NOTICE_VERSION is the same number (a test holds it).
NOTICE_VERSION = 3


def passed_gate(user: User) -> bool:
    """18+ confirmed, not restricted, and the current notice accepted: what every product
    route needs (`adult_confirmed` to the apps)."""
    return (
        user.adult_confirmed_at is not None
        and user.restricted_at is None
        and user.notice_version == NOTICE_VERSION
    )


async def confirm_adult(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, *, notice_version: int | None = None
) -> None:
    """Record the 18+ confirmation once (ADR 0011); later calls keep the first timestamp and
    lift a minor-signal restriction (the person confirmed again). With `notice_version`, the
    notice the person was shown and accepted, with when."""
    notice = (
        {}
        if notice_version is None
        else {"notice_version": notice_version, "notice_accepted_at": func.now()}
    )
    async with user_session(sessions, user_id) as session:
        await session.execute(
            update(User)
            .where(User.id == user_id)
            .values(
                adult_confirmed_at=func.coalesce(User.adult_confirmed_at, func.now()),
                restricted_at=None,
                **notice,
            )
        )


async def delete_account(
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    user_id: UUID,
    *,
    owed: tuple[str, str] | None = None,
) -> None:
    """Keep the user's model spend as totals with no user in them (#71), shred the user's
    keys, then delete the user; foreign keys cascade to their rows. `owed` is the person's
    user id and session id at the sign-in provider: recorded in the same transaction as what
    is still to be deleted there, so a process that ends before that work is queued does not
    leave it undone for good (`owed_identity_deletions`)."""
    async with user_session(sessions, user_id) as session:
        await roll_up_spend(session, user_id)
        await keyring.shred(session, user_id)
        await session.execute(delete(User).where(User.id == user_id))
        if owed is not None:
            subject, session_id = owed
            await session.execute(
                pg_insert(IdentityDeletionOwed)
                .values(subject=subject, session_id=session_id)
                .on_conflict_do_nothing()
            )
    from pa_sakha_core.memory.retrieve import CACHE  # memory imports the db layer

    CACHE.drop(user_id)


async def owed_identity_deletions(
    sessions: async_sessionmaker[AsyncSession],
) -> list[tuple[str, str]]:
    """Provider user id and session id of each deleted account whose deletion at the sign-in
    provider is not queued yet, oldest first."""
    async with sessions() as session:
        rows = await session.execute(
            select(IdentityDeletionOwed.subject, IdentityDeletionOwed.session_id).order_by(
                IdentityDeletionOwed.created_at
            )
        )
        return [(subject, session_id) for subject, session_id in rows]


async def identity_deletion_queued(
    sessions: async_sessionmaker[AsyncSession], subject: str
) -> None:
    """The work is queued: it is no longer owed."""
    async with sessions.begin() as session:
        await session.execute(
            delete(IdentityDeletionOwed).where(IdentityDeletionOwed.subject == subject)
        )


async def roll_up_spend(session: AsyncSession, user_id: UUID) -> None:
    """Add the user's ledger to `usage_daily_global`, by UTC day, tier and endpoint."""
    day = func.date(func.timezone("UTC", ModelCall.at))
    totals = (
        select(
            day.label("day"),
            ModelCall.tier,
            ModelCall.endpoint,
            func.count().label("calls"),
            func.sum(ModelCall.input_tokens).label("input_tokens"),
            func.sum(ModelCall.output_tokens).label("output_tokens"),
            func.sum(ModelCall.cost_usd).label("cost_usd"),
        )
        .where(ModelCall.user_id == user_id)
        .group_by(day, ModelCall.tier, ModelCall.endpoint)
    )
    columns = ["day", "tier", "endpoint", "calls", "input_tokens", "output_tokens", "cost_usd"]
    insert = pg_insert(UsageDailyGlobal).from_select(columns, totals)
    added = {c: getattr(UsageDailyGlobal, c) + getattr(insert.excluded, c) for c in columns[3:]}
    await session.execute(
        insert.on_conflict_do_update(
            index_elements=[UsageDailyGlobal.day, UsageDailyGlobal.tier, UsageDailyGlobal.endpoint],
            set_=added,
        )
    )
