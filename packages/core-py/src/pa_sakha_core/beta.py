"""The closed beta by invitation (ADR 0039).

    python -m pa_sakha_core.beta invite                  a new person: their account and a code
    python -m pa_sakha_core.beta invite --account <id>   another device for an account that exists
    python -m pa_sakha_core.beta signed-in <id>          an account's devices: when signed in, ended
    python -m pa_sakha_core.beta revoke <id>             sign every device of the account out

A code is printed once and works once, for seven days; send it to the person yourself. The
API must run with PA_SAKHA_AUTH_MODE=invite for the code to mean anything.
"""

import argparse
import asyncio
from uuid import UUID, uuid7

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db import sign_ins
from pa_sakha_core.db.accounts import account_for_identity
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Identity, SignIn
from pa_sakha_core.db.session import user_session

# The label every identity carries, whichever sign-in made it (pa_sakha_api.auth.PROVIDER).
PROVIDER = "workos"


class NoSuchAccountError(LookupError):
    pass


async def invite_new(
    sessions: async_sessionmaker[AsyncSession], keyring: Keyring
) -> tuple[UUID, str]:
    """A new account, empty until its person signs in, and a code for their first device."""
    subject = f"invite:{uuid7().hex}"
    account = await account_for_identity(sessions, keyring, PROVIDER, subject)
    return account.user_id, await sign_ins.invite(sessions, account.user_id, subject)


async def invite_existing(sessions: async_sessionmaker[AsyncSession], user_id: UUID) -> str:
    async with user_session(sessions, user_id) as session:
        subject = await session.scalar(
            select(Identity.subject).where(
                Identity.user_id == user_id, Identity.provider == PROVIDER
            )
        )
    if subject is None:
        raise NoSuchAccountError(f"no account {user_id}")
    return await sign_ins.invite(sessions, user_id, subject)


async def revoke_all(sessions: async_sessionmaker[AsyncSession], user_id: UUID) -> int:
    async with user_session(sessions, user_id) as session:
        ended = await session.execute(
            update(SignIn)
            .where(SignIn.user_id == user_id, SignIn.revoked_at.is_(None))
            .values(revoked_at=func.now())
            .returning(SignIn.id)
        )
        return len(ended.all())


async def _cli(args: argparse.Namespace) -> None:
    from pa_sakha_core.db.session import create_app_engine, create_sessionmaker
    from pa_sakha_core.keys import create_key_wrapper
    from pa_sakha_core.settings import Settings

    settings = Settings()
    engine = create_app_engine(settings)
    try:
        sessions = create_sessionmaker(engine)
        if args.command == "invite" and args.account is None:
            user_id, code = await invite_new(sessions, Keyring(create_key_wrapper(settings)))
            print(f"account {user_id}\ncode    {code}  (once, for seven days)")
        elif args.command == "invite":
            code = await invite_existing(sessions, args.account)
            print(f"account {args.account}\ncode    {code}  (once, for seven days)")
        elif args.command == "signed-in":
            for row in await sign_ins.of_user(sessions, args.account):
                state = (
                    "ended" if row.revoked_at else "signed in" if row.signed_in_at else "code sent"
                )
                print(row.id, row.created_at.isoformat(timespec="minutes"), state)
        else:
            print("devices signed out:", await revoke_all(sessions, args.account))
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_core.beta")
    commands = parser.add_subparsers(dest="command", required=True)
    invite = commands.add_parser("invite", help="a one-time code for a new person or a device")
    invite.add_argument("--account", type=UUID, help="an account that exists (your own)")
    for name, what in (("signed-in", "an account's devices"), ("revoke", "sign an account out")):
        commands.add_parser(name, help=what).add_argument("account", type=UUID)
    asyncio.run(_cli(parser.parse_args()))


if __name__ == "__main__":
    main()
