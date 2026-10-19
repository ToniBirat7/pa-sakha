"""Sending a bad writer's facts back and dropping its episodes (ADR 0030).

Every fact version records the registry version and the hash of the instructions a model
wrote it under. When those turn out to be bad, the facts that writer added are sent back:
a live fact it added becomes one to confirm again ("pending"), and when it had replaced an
older value, that value is active again and the new one waits beside it as a conflict, so
the person sees both and keeps one (A-62). No fact is deleted; every change goes into the
fact's history, and a fact the person confirmed or corrected after it was written is theirs
and is left alone. A fact the writer only reinforced is left too: another writer added it.
An episode the writer added is removed unless the person corrected it. Its capture stays.

`python -m pa_sakha_core.memory.revert --prompt <hash>` (or `--registry-version <n>`, or
both) reports what it would do; `--apply` does it, for one person with `--user` or for
everyone the writer reached.
"""

import argparse
import asyncio
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import exists, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Episode, Fact, FactVersion
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.gate import FactContent
from pa_sakha_core.memory.store import Sealer, history, one_writer

Sessions = async_sessionmaker[AsyncSession]


@dataclass(frozen=True)
class Writer:
    registry_version: int | None = None
    prompt: str | None = None

    def __post_init__(self) -> None:
        if self.registry_version is None and self.prompt is None:
            raise ValueError("name a registry version, a prompt hash, or both")


@dataclass(frozen=True)
class Reverted:
    sent_back: int  # live facts the writer added, now waiting for the person again
    restored: int  # older values they had replaced, active again
    kept: int  # facts the person confirmed or corrected since
    episodes: int  # derived episodes removed or counted for removal


async def roster(sessions: Sessions, writer: Writer) -> list[UUID]:
    """Everyone with a fact version or episode by this writer: ids only."""
    async with sessions() as db:
        rows = await db.scalars(
            text("SELECT user_id FROM revert_roster(:registry_version, :prompt)"),
            {"registry_version": writer.registry_version, "prompt": writer.prompt},
        )
        return list(rows)


async def revert(
    sessions: Sessions, keyring: Keyring | None, user_id: UUID, writer: Writer
) -> Reverted:
    """What the writer added for one person, sent back; with no keyring, only counted (a
    count opens no content, so it needs no keys)."""
    sent_back = restored = kept = episodes = 0
    async with user_session(sessions, user_id) as db:
        await one_writer(db, user_id)
        sealer = Sealer(db, keyring, user_id) if keyring else None
        added = select(FactVersion.fact_id, FactVersion.version).where(
            FactVersion.user_id == user_id, FactVersion.change == "add"
        )
        if writer.registry_version is not None:
            added = added.where(FactVersion.registry_version == writer.registry_version)
        if writer.prompt is not None:
            added = added.where(FactVersion.prompt == writer.prompt)
        for fact_id, version in (await db.execute(added.order_by(FactVersion.fact_id))).tuples():
            fact = await db.get(Fact, fact_id)
            if fact is None or fact.status != "active":
                continue  # waiting for the person already, or no longer live
            theirs = await db.scalar(
                select(
                    exists().where(
                        FactVersion.fact_id == fact_id,
                        FactVersion.version > version,
                        FactVersion.actor == "user",
                    )
                )
            )
            if theirs:
                kept += 1
                continue
            replaced = list(
                await db.scalars(
                    select(Fact).where(Fact.superseded_by == fact.id, Fact.status == "superseded")
                )
            )
            sent_back += 1
            restored += len(replaced)
            if sealer:
                for old in replaced:
                    old.status, old.superseded_by, old.valid_to = "active", None, None
                    old.version += 1
                    content = await sealer.open(FactContent, "facts", old.id, old.content)
                    await history(
                        sealer, db, old, content, "system", "revert",
                        "what replaced it was written by a model that was reverted",
                    )  # fmt: skip
                fact.status = "conflict" if replaced else "pending"
                fact.version += 1
                content = await sealer.open(FactContent, "facts", fact.id, fact.content)
                await history(
                    sealer, db, fact, content, "system", "revert",
                    "written by a model that was reverted; waiting for you to confirm",
                )  # fmt: skip
        added_episodes = select(Episode).where(Episode.user_id == user_id)
        if writer.registry_version is not None:
            added_episodes = added_episodes.where(
                Episode.registry_version == writer.registry_version
            )
        if writer.prompt is not None:
            added_episodes = added_episodes.where(Episode.prompt == writer.prompt)
        for episode in await db.scalars(added_episodes):
            episodes += 1
            if keyring:
                await db.delete(episode)
    return Reverted(sent_back, restored, kept, episodes)


async def _cli(writer: Writer, user_id: UUID | None, apply: bool) -> None:
    from pa_sakha_core.db.session import create_app_engine, create_sessionmaker
    from pa_sakha_core.keys import create_key_wrapper
    from pa_sakha_core.settings import Settings

    settings = Settings()
    engine = create_app_engine(settings)
    try:
        sessions = create_sessionmaker(engine)
        keyring = Keyring(create_key_wrapper(settings)) if apply else None
        people = [user_id] if user_id else await roster(sessions, writer)
        totals = [0, 0, 0, 0]
        for person in people:
            done = await revert(sessions, keyring, person, writer)
            counts = (done.sent_back, done.restored, done.kept, done.episodes)
            totals = [a + b for a, b in zip(totals, counts, strict=True)]
    finally:
        await engine.dispose()
    how = "sent back" if apply else "would send back"
    episode_action = "deleted" if apply else "would be deleted"
    print(
        f"{len(people)} people; {how} {totals[0]} facts, restoring {totals[1]} older values; "
        f"{totals[2]} kept, confirmed or corrected by the person since; "
        f"and {totals[3]} episodes {episode_action}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_core.memory.revert")
    parser.add_argument("--registry-version", type=int)
    parser.add_argument("--prompt", help="the prompt hash recorded on fact versions")
    parser.add_argument(
        "--user", type=UUID, help="one person; everyone the writer reached if left out"
    )
    parser.add_argument(
        "--apply", action="store_true", help="change memory; without it, only count"
    )
    args = parser.parse_args()
    try:
        writer = Writer(args.registry_version, args.prompt)
    except ValueError as exc:
        parser.error(str(exc))
    asyncio.run(_cli(writer, args.user, args.apply))


if __name__ == "__main__":
    main()
