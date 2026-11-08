"""Sign-in by invitation (ADR 0039, migration 0066).

The founder makes a code for a person (`python -m pa_sakha_core.beta invite`); the sign-in page
turns it into a grant bound to the device's PKCE challenge; the token exchange turns the grant,
with the verifier, into an access token (an hour) and a refresh token (90 days, rotated on each
use). Only SHA-256 hashes are stored. A code is 60 random bits, so it is guessed no faster than
it expires; a token is 256.
"""

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid7

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.models import SignIn
from pa_sakha_core.db.session import user_session

CODE_DAYS = 7
ACCESS_HOURS = 1
REFRESH_DAYS = 90
# Crockford's base32: no I, L, O or U, so a code read aloud or retyped from a message survives.
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
CODE_CHARS = 12  # 60 bits
_READ_AS = str.maketrans({"O": "0", "I": "1", "L": "1"})


@dataclass(frozen=True)
class Session:
    id: UUID
    subject: str
    expires_at: datetime


@dataclass(frozen=True)
class Issued:
    access_token: str
    refresh_token: str
    session: Session


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def new_code() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(CODE_CHARS))
    return "-".join(raw[i : i + 4] for i in range(0, CODE_CHARS, 4))


def normalise_code(typed: str) -> str | None:
    """The code as made, from what a person typed: case, spaces and dashes do not matter, and
    O, I and L are read as the digits they are mistaken for. None when it cannot be a code."""
    raw = "".join(typed.upper().split()).replace("-", "").translate(_READ_AS)
    if len(raw) != CODE_CHARS or any(c not in ALPHABET for c in raw):
        return None
    return "-".join(raw[i : i + 4] for i in range(0, CODE_CHARS, 4))


def challenge_of(verifier: str) -> str:
    """RFC 7636 S256."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


async def invite(sessions: async_sessionmaker[AsyncSession], user_id: UUID, subject: str) -> str:
    """A one-time code that signs one device in to this account; returned once, kept hashed."""
    code = new_code()
    async with user_session(sessions, user_id) as session:
        session.add(
            SignIn(
                id=uuid7(),
                user_id=user_id,
                subject=subject,
                code_hash=_hash(code),
                code_expires_at=func.now() + text(f"interval '{CODE_DAYS} days'"),
            )
        )
    return code


async def grant(
    sessions: async_sessionmaker[AsyncSession], typed_code: str, challenge: str
) -> str | None:
    """A grant for this challenge if the code is unused and unexpired, else None. The code
    stays usable until a grant from it is redeemed, so a person who goes back can try again."""
    code = normalise_code(typed_code)
    if code is None:
        return None
    grant_code = secrets.token_urlsafe(32)
    async with sessions() as session, session.begin():
        granted = await session.scalar(
            text("SELECT sign_in_grant(:code, :grant, :challenge)"),
            {"code": _hash(code), "grant": _hash(grant_code), "challenge": challenge},
        )
    return grant_code if granted else None


async def redeem(
    sessions: async_sessionmaker[AsyncSession], grant_code: str, verifier: str
) -> Issued | None:
    """Tokens for a grant whose challenge the verifier answers; a grant is redeemed once."""
    async with sessions() as session, session.begin():
        found = (
            await session.execute(
                text("SELECT id, user_id, challenge FROM sign_in_by_grant(:grant)"),
                {"grant": _hash(grant_code)},
            )
        ).first()
    if found is None or not secrets.compare_digest(challenge_of(verifier), found.challenge):
        return None
    access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    async with user_session(sessions, found.user_id) as session:
        row = (
            await session.execute(
                update(SignIn)
                .where(SignIn.id == found.id, SignIn.access_hash.is_(None))
                .values(
                    code_hash=None,
                    code_expires_at=None,
                    grant_hash=None,
                    grant_challenge=None,
                    grant_expires_at=None,
                    access_hash=_hash(access),
                    access_expires_at=func.now() + text(f"interval '{ACCESS_HOURS} hours'"),
                    refresh_hash=_hash(refresh),
                    refresh_expires_at=func.now() + text(f"interval '{REFRESH_DAYS} days'"),
                    signed_in_at=func.now(),
                )
                .returning(SignIn.subject, SignIn.access_expires_at)
            )
        ).first()
    if row is None:
        return None  # redeemed by a request that came in at the same moment
    return Issued(access, refresh, Session(found.id, row.subject, row.access_expires_at))


async def session_of(
    sessions: async_sessionmaker[AsyncSession], access_token: str
) -> Session | None:
    async with sessions() as session, session.begin():
        found = (
            await session.execute(
                text("SELECT id, subject, expires_at FROM sign_in_by_access(:access)"),
                {"access": _hash(access_token)},
            )
        ).first()
    return None if found is None else Session(found.id, found.subject, found.expires_at)


def _derived(salt: str, spent: str) -> tuple[str, str]:
    """The access and refresh token a rotation of `spent` gives under this salt: the same pair
    each time, so a spent token sent again gets the answer it was given (migration 0075). The
    salt is random per rotation and kept only in the database, so the spent token alone does
    not give the pair."""
    key = bytes.fromhex(salt)

    def token(label: str) -> str:
        mac = hmac.new(key, f"{label}:{spent}".encode(), hashlib.sha256).digest()
        return base64.urlsafe_b64encode(mac).rstrip(b"=").decode("ascii")

    return token("access"), token("refresh")


async def rotate(sessions: async_sessionmaker[AsyncSession], refresh_token: str) -> Issued | None:
    """New tokens for a refresh token, which is then spent. A spent token sent again gets the
    same pair until that pair has been in use for a minute (`sign_in_by_spent_refresh`): the
    web app's parallel requests each refresh with the token they hold, and a phone whose answer
    was lost sends it again. After that it finds nothing."""
    old = _hash(refresh_token)
    async with sessions() as session, session.begin():
        found = (
            await session.execute(
                text("SELECT id, user_id FROM sign_in_by_refresh(:refresh)"), {"refresh": old}
            )
        ).first()
    if found is not None:
        salt = secrets.token_hex(32)
        access, refresh = _derived(salt, refresh_token)
        async with user_session(sessions, found.user_id) as session:
            row = (
                await session.execute(
                    update(SignIn)
                    .where(SignIn.id == found.id, SignIn.refresh_hash == old)
                    .values(
                        access_hash=_hash(access),
                        access_expires_at=func.now() + text(f"interval '{ACCESS_HOURS} hours'"),
                        refresh_hash=_hash(refresh),
                        refresh_expires_at=func.now() + text(f"interval '{REFRESH_DAYS} days'"),
                        previous_refresh_hash=old,
                        rotation_salt=salt,
                        rotation_seen_at=None,
                    )
                    .returning(SignIn.subject, SignIn.access_expires_at)
                )
            ).first()
        if row is not None:
            return Issued(access, refresh, Session(found.id, row.subject, row.access_expires_at))
        # Another request rotated the same token a moment ago: it is now the spent one.
    return await _again(sessions, refresh_token)


async def _again(sessions: async_sessionmaker[AsyncSession], refresh_token: str) -> Issued | None:
    """The pair a spent refresh token was given, while it is still honoured; its access token
    gets a fresh hour, since a phone may send the spent token long after the rotation."""
    old = _hash(refresh_token)
    async with sessions() as session, session.begin():
        found = (
            await session.execute(
                text("SELECT id, user_id, salt FROM sign_in_by_spent_refresh(:refresh)"),
                {"refresh": old},
            )
        ).first()
    if found is None:
        return None
    access, refresh = _derived(found.salt, refresh_token)
    async with user_session(sessions, found.user_id) as session:
        row = (
            await session.execute(
                update(SignIn)
                .where(
                    SignIn.id == found.id,
                    SignIn.previous_refresh_hash == old,
                    SignIn.access_hash == _hash(access),
                )
                .values(access_expires_at=func.now() + text(f"interval '{ACCESS_HOURS} hours'"))
                .returning(SignIn.subject, SignIn.access_expires_at)
            )
        ).first()
    if row is None:
        return None
    return Issued(access, refresh, Session(found.id, row.subject, row.access_expires_at))


async def still_signed_in(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, sign_in_id: UUID
) -> bool:
    """Whether a device's sign-in is neither revoked nor past its refresh token's days."""
    async with user_session(sessions, user_id) as session:
        return bool(
            await session.scalar(
                select(func.count())
                .select_from(SignIn)
                .where(
                    SignIn.id == sign_in_id,
                    SignIn.user_id == user_id,
                    SignIn.revoked_at.is_(None),
                    SignIn.refresh_expires_at > func.now(),
                )
            )
        )


async def revoke(sessions: async_sessionmaker[AsyncSession], sign_in_id: UUID) -> None:
    async with sessions() as session, session.begin():
        await session.execute(text("SELECT sign_in_revoke(:id)"), {"id": sign_in_id})


async def of_user(sessions: async_sessionmaker[AsyncSession], user_id: UUID) -> list[SignIn]:
    async with user_session(sessions, user_id) as session:
        return list(
            (
                await session.scalars(
                    select(SignIn).where(SignIn.user_id == user_id).order_by(SignIn.created_at)
                )
            ).all()
        )
