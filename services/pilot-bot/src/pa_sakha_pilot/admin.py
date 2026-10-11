"""The founder's pilot tools: `python -m pa_sakha_pilot.admin read|report|purge`.

`read` decrypts one participant's conversation; every use is logged in `pilot_access_log`, and
it stops working after the pilot ends (the disclosed, pilot-only exception to ADR 0009).
"""

import argparse
import asyncio
from datetime import UTC, datetime

from sqlalchemy import select

from pa_sakha_core.blobs import create_blob_store
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.erasures import erase
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import PilotCrisisDaily
from pa_sakha_core.db.session import create_app_engine, create_sessionmaker, user_session
from pa_sakha_core.documents import BlobStore
from pa_sakha_core.keys import create_key_wrapper
from pa_sakha_core.settings import Settings
from pa_sakha_pilot import store
from pa_sakha_pilot.settings import PilotSettings

LABELS = {store.USER: "user", store.HELD: "user, held", store.BOT: "sakha"}


class PilotEndedError(RuntimeError):
    pass


async def read(
    sessions: store.Sessions, keyring: Keyring, pilot: PilotSettings, telegram_id: int, reason: str
) -> list[str]:
    today = datetime.now(UTC).date()
    if pilot.ends_on is not None and today > pilot.ends_on:
        raise PilotEndedError(f"the pilot ended on {pilot.ends_on}; conversations are not readable")
    user_id = await find_identity(sessions, store.PROVIDER, str(telegram_id))
    if user_id is None:
        return []
    async with user_session(sessions, user_id) as session:
        await store.log_access(session, user_id, reason)
        rows = await store.transcript(session, keyring, user_id)
    return [
        f"{at:%Y-%m-%d %H:%M} [{LABELS.get(source, source)}] {said}" for at, source, said in rows
    ]


async def report(sessions: store.Sessions) -> list[str]:
    lines = ["week  ritual   sent  replied"]
    for week, ritual, sent, replied in await store.retention(sessions):
        lines.append(f"{week:>4}  {ritual:<7} {sent:>5}  {replied:>7}")
    async with sessions() as session, session.begin():
        crisis = await session.scalars(select(PilotCrisisDaily).order_by(PilotCrisisDaily.day))
        lines += [f"crisis screen {c.day}: {c.activations}" for c in crisis]
    return lines


async def purge(sessions: store.Sessions, keyring: Keyring, blobs: BlobStore) -> int:
    """End of pilot: crypto-shred and delete every participant (pilot-consent.md)."""
    entries = await store.roster(sessions)
    for entry in entries:
        await erase(sessions, keyring, blobs, entry.user_id)
    return len(entries)


async def main(args: argparse.Namespace) -> None:
    settings = Settings()
    engine = create_app_engine(settings)
    sessions = create_sessionmaker(engine)
    keyring = Keyring(create_key_wrapper(settings))
    try:
        match args.command:
            case "read":
                lines = await read(
                    sessions, keyring, PilotSettings(), args.telegram_id, args.reason
                )
                print("\n".join(lines) or "no such participant")
            case "report":
                print("\n".join(await report(sessions)))
            case "purge":
                if not args.yes:
                    raise SystemExit("purge deletes every participant; rerun with --yes")
                blobs = create_blob_store(settings)
                print(f"deleted {await purge(sessions, keyring, blobs)} participants")
            case _:
                raise SystemExit(f"unknown command {args.command}")
    finally:
        await engine.dispose()


def parse(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_pilot.admin")
    commands = parser.add_subparsers(dest="command", required=True)
    reader = commands.add_parser("read", help="decrypt one conversation (logged)")
    reader.add_argument("telegram_id", type=int)
    reader.add_argument("--reason", required=True, help="why, for the access log")
    commands.add_parser("report", help="ritual retention by week, crisis counts by day")
    purger = commands.add_parser("purge", help="delete every participant at pilot end")
    purger.add_argument("--yes", action="store_true")
    return parser.parse_args(argv)


if __name__ == "__main__":
    asyncio.run(main(parse()))
