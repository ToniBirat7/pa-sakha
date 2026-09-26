from datetime import date, datetime
from decimal import Decimal
from typing import Literal, get_args
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    Text,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Provenance of a raw event (ADR 0006). Untrusted levels can inform, never instruct.
Trust = Literal["user_direct", "user_confirmed", "inferred", "connector", "external"]
TRUST_LEVELS: tuple[str, ...] = get_args(Trust)
Platform = Literal["android", "ios", "windows", "macos", "linux", "web"]
PLATFORMS: tuple[str, ...] = get_args(Platform)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # 18+ confirmation (ADR 0011); nothing but sign-in works until it is set.
    adult_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Random id that traces use instead of `id` (ADR 0020); gone when the user is deleted.
    telemetry_subject: Mapped[UUID] = mapped_column(
        unique=True, server_default=text("gen_random_uuid()")
    )


class Identity(Base):
    """An auth provider's subject for a user. Looked up at sign-in via `identity_user_id()`."""

    __tablename__ = "identities"

    provider: Mapped[str] = mapped_column(Text, primary_key=True)
    subject: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Device(Base):
    __tablename__ = "devices"
    __table_args__ = (
        CheckConstraint(
            "platform IN (" + ", ".join(f"'{p}'" for p in PLATFORMS) + ")", name="platform"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    platform: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserKey(Base):
    """A wrapped per-user data key. Deleting a user's rows crypto-shreds their content."""

    __tablename__ = "user_keys"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(primary_key=True)
    wrapped_dek: Mapped[bytes] = mapped_column(LargeBinary)
    wrapper_key_id: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Event(Base):
    """Immutable raw log entry; `content` is sealed with the user's data key."""

    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint(
            "trust IN (" + ", ".join(f"'{t}'" for t in TRUST_LEVELS) + ")", name="trust_level"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    source: Mapped[str] = mapped_column(Text)
    trust: Mapped[str] = mapped_column(Text)
    content: Mapped[bytes] = mapped_column(LargeBinary)


class ModelCall(Base):
    """One billed model request. No content, only what budgets and analytics need."""

    __tablename__ = "model_calls"
    __table_args__ = (Index("ix_model_calls_user_id_at", "user_id", "at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    tier: Mapped[str] = mapped_column(Text)
    endpoint: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(Text)
    input_tokens: Mapped[int] = mapped_column(Integer)
    cache_read_tokens: Mapped[int] = mapped_column(Integer)
    cache_write_tokens: Mapped[int] = mapped_column(Integer)
    output_tokens: Mapped[int] = mapped_column(Integer)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 8))
    registry_version: Mapped[int] = mapped_column(Integer)
    fallback: Mapped[bool] = mapped_column(Boolean)
    zdr: Mapped[bool] = mapped_column(Boolean)


class UserDailySpend(Base):
    __tablename__ = "user_daily_spend"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 8), server_default="0")
