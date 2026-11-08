from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal, get_args
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    SmallInteger,
    Text,
    Time,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from pa_sakha_core import turn

# Provenance of a raw event (ADR 0006). Untrusted levels can inform, never instruct.
Trust = Literal["user_direct", "user_confirmed", "inferred", "connector", "external"]
TRUST_LEVELS: tuple[str, ...] = get_args(Trust)
Platform = Literal["android", "ios", "windows", "macos", "linux", "web"]
PLATFORMS: tuple[str, ...] = get_args(Platform)


class Base(DeclarativeBase):
    pass


def _once_per_client(table: str) -> Index:
    """A client-made id arrives once per user: the second arrival is a retry (ADR 0030)."""
    return Index(
        f"uq_{table}_user_id_client_id",
        "user_id",
        "client_id",
        unique=True,
        postgresql_where=text("client_id IS NOT NULL"),
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # 18+ confirmation (ADR 0011); nothing but sign-in works until it is set.
    adult_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set when the user's own words suggest they are under 18; product routes stop until they
    # confirm again that they are an adult (ADR 0011).
    restricted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The notice of who reads what, accepted with the 18+ confirmation (migration 0067).
    notice_version: Mapped[int | None] = mapped_column(SmallInteger)
    notice_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Random id that traces use instead of `id` (ADR 0020); gone when the user is deleted.
    telemetry_subject: Mapped[UUID] = mapped_column(
        unique=True, server_default=text("gen_random_uuid()")
    )
    # New on every change to the user's facts or entities (migration 0020); the retrieval
    # cache compares it instead of reading every fact.
    memory_version: Mapped[int] = mapped_column(BigInteger, server_default="0")


class Identity(Base):
    """An auth provider's subject for a user. Looked up at sign-in via `identity_user_id()`."""

    __tablename__ = "identities"

    provider: Mapped[str] = mapped_column(Text, primary_key=True)
    subject: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SignIn(Base):
    """One device signed in by invitation (migration 0066, ADR 0039): a code's hash, then a
    grant bound to a PKCE challenge, then token hashes. Never a code or a token itself."""

    __tablename__ = "sign_ins"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    subject: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    code_hash: Mapped[str | None] = mapped_column(Text, unique=True)
    code_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    grant_hash: Mapped[str | None] = mapped_column(Text, unique=True)
    grant_challenge: Mapped[str | None] = mapped_column(Text)
    grant_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    access_hash: Mapped[str | None] = mapped_column(Text, unique=True)
    access_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refresh_hash: Mapped[str | None] = mapped_column(Text, unique=True)
    refresh_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    signed_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The refresh token the last rotation spent, the salt its pair was derived under, and
    # when that pair was first used (migration 0075).
    previous_refresh_hash: Mapped[str | None] = mapped_column(Text, unique=True)
    rotation_salt: Mapped[str | None] = mapped_column(Text)
    rotation_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class IdentityDeletionOwed(Base):
    """The deletion of a deleted person's user at the sign-in provider, not queued yet
    (migration 0041): written with the account's deletion, removed once queued."""

    __tablename__ = "identity_deletions_owed"

    subject: Mapped[str] = mapped_column(Text, primary_key=True)
    session_id: Mapped[str] = mapped_column(Text)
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
    # When a newer version took over: nothing new is sealed under this one after that, and
    # what it sealed is waiting to be sealed again (migration 0033).
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When a check found nothing left under this version: it is kept 30 days from then and
    # destroyed (migration 0034, A-47).
    resealed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Event(Base):
    """Immutable raw log entry; `content` is sealed with the user's data key."""

    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint(
            "trust IN (" + ", ".join(f"'{t}'" for t in TRUST_LEVELS) + ")", name="trust_level"
        ),
        _once_per_client("events"),
        # For the consolidation roster's newest event per person (report 29, G2).
        Index("ix_events_user_id_occurred_at", "user_id", "occurred_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    source: Mapped[str] = mapped_column(Text)
    trust: Mapped[str] = mapped_column(Text)
    content: Mapped[bytes] = mapped_column(LargeBinary)
    # Made by the client before sending, so a retry finds the first arrival (ADR 0030).
    client_id: Mapped[UUID | None] = mapped_column()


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
    # A hash of the instructions the request ran under (`llm.registry.prompt_hash`).
    prompt: Mapped[str | None] = mapped_column(Text)


class ProviderAttempt(Base):
    """One request to one provider key (migration 0022): no user, no content."""

    __tablename__ = "provider_attempts"
    __table_args__ = (Index("ix_provider_attempts_at", "at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    endpoint: Mapped[str] = mapped_column(Text)
    slot: Mapped[int] = mapped_column(SmallInteger)
    status: Mapped[int] = mapped_column(SmallInteger)
    latency_ms: Mapped[int] = mapped_column(Integer)
    input_tokens: Mapped[int] = mapped_column(Integer, server_default="0")
    output_tokens: Mapped[int] = mapped_column(Integer, server_default="0")
    # The quota a 429 named (migration 0070): a name, never content; None for other answers.
    quota: Mapped[str | None] = mapped_column(Text)


class VoiceTiming(Base):
    """How long each stage of one spoken turn took on the device, from the end of speech
    (migration 0058, report 43 step 1): no user, no content, no device."""

    __tablename__ = "voice_timings"
    __table_args__ = (
        Index("ix_voice_timings_at", "at"),
        CheckConstraint("platform IN ('android', 'web')", name="ck_voice_timings_platform"),
        CheckConstraint("transport IN ('clip', 'socket')", name="ck_voice_timings_transport"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    platform: Mapped[str] = mapped_column(Text)
    # The clip routes, or the live socket (migration 0059).
    transport: Mapped[str] = mapped_column(Text, server_default="clip")
    heard_ms: Mapped[int | None] = mapped_column(Integer)
    written_ms: Mapped[int | None] = mapped_column(Integer)
    sounded_ms: Mapped[int | None] = mapped_column(Integer)
    total_ms: Mapped[int | None] = mapped_column(Integer)


class UserDailySpend(Base):
    __tablename__ = "user_daily_spend"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 8), server_default="0")
    tokens: Mapped[int] = mapped_column(BigInteger, server_default="0")  # input plus output


# Concierge pilot (#23, docs/legal/pilot-consent.md). Everything but the crisis count is
# user-scoped and goes with the user on /delete or at pilot end.
Ritual = Literal["morning", "evening"]
RITUALS: tuple[str, ...] = get_args(Ritual)


class PilotParticipant(Base):
    __tablename__ = "pilot_participants"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # Consent confirmations given so far, in order; 4 means all of them (pilot-consent.md).
    consent_step: Mapped[int] = mapped_column(Integer, server_default="0")
    country: Mapped[str | None] = mapped_column(Text)
    timezone: Mapped[str | None] = mapped_column(Text)
    paused: Mapped[bool] = mapped_column(Boolean, server_default="false")
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_disclosure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PilotRitual(Base):
    """A ritual prompt sent on the participant's local day, and whether they replied."""

    __tablename__ = "pilot_rituals"
    __table_args__ = (
        CheckConstraint("ritual IN (" + ", ".join(f"'{r}'" for r in RITUALS) + ")", name="ritual"),
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    local_day: Mapped[date] = mapped_column(Date, primary_key=True)
    ritual: Mapped[str] = mapped_column(Text, primary_key=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PilotAccessLog(Base):
    """Every time the founder reads a participant's conversation (pilot-only, disclosed)."""

    __tablename__ = "pilot_access_log"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reason: Mapped[str] = mapped_column(Text)


class PilotCrisisDaily(Base):
    """Crisis protocol activations per day; no user, no content (docs/legal/crisis-protocol.md)."""

    __tablename__ = "pilot_crisis_daily"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    activations: Mapped[int] = mapped_column(Integer, server_default="0")


# Curated memory (ADR 0006, ADR 0021). Every meaning-bearing field is in the sealed `content`
# blob; plaintext columns are operational only.
FactKind = Literal[
    "biographical", "stated_pref", "revealed_pref", "belief", "relationship", "routine",
    "boundary", "rule", "goal_context", "world",
]  # fmt: skip
FACT_KINDS: tuple[str, ...] = get_args(FactKind)
FactStatus = Literal["active", "pending", "conflict", "superseded"]
FACT_STATUSES: tuple[str, ...] = get_args(FactStatus)
Scope = Literal["global", "domain", "project"]
SCOPES: tuple[str, ...] = get_args(Scope)
EntityType = Literal["person", "place", "organization", "project", "thing"]
ENTITY_TYPES: tuple[str, ...] = get_args(EntityType)
Actor = Literal["user", "extractor", "consolidator", "system"]
ACTORS: tuple[str, ...] = get_args(Actor)


def _check(column: str, values: tuple[str, ...]) -> CheckConstraint:
    return CheckConstraint(
        f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")", name=column
    )


class Entity(Base):
    """A person, place, organization, project or thing; name and aliases are sealed."""

    __tablename__ = "entities"
    __table_args__ = (_check("type", ENTITY_TYPES),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(Text)
    content: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Stamped by a trigger from the memory version sequence on every change (migration 0024).
    changed_version: Mapped[int] = mapped_column(BigInteger, server_default="0")


class Fact(Base):
    __tablename__ = "facts"
    __table_args__ = (
        _check("kind", FACT_KINDS),
        _check("status", FACT_STATUSES),
        _check("scope", SCOPES),
        CheckConstraint(
            "trust IN (" + ", ".join(f"'{t}'" for t in TRUST_LEVELS) + ")", name="trust_level"
        ),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="confidence"),
        Index("ix_facts_user_id_status", "user_id", "status"),
        Index("ix_facts_user_id_changed_version", "user_id", "changed_version"),
        # For the consolidation roster's newest fact per person (report 29, G2).
        Index("ix_facts_user_id_updated_at", "user_id", "updated_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(Text)
    trust: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text, server_default="global")
    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 3))
    subject_entity_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("entities.id", ondelete="SET NULL"), index=True
    )
    object_entity_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("entities.id", ondelete="SET NULL"), index=True
    )
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    superseded_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("facts.id", ondelete="SET NULL"), index=True
    )
    evidence_event_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(Uuid()), server_default=text("'{}'")
    )
    version: Mapped[int] = mapped_column(Integer, server_default="1")
    use_count: Mapped[int] = mapped_column(Integer, server_default="0")
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # When Sakha stopped believing it; stamped by a trigger on supersede (migration 0018).
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Stamped by a trigger from the memory version sequence on every change retrieval would
    # see (migration 0024), so "changed since a segment was built" is one indexed read.
    changed_version: Mapped[int] = mapped_column(BigInteger, server_default="0")
    content: Mapped[bytes] = mapped_column(LargeBinary)


class IndexSegment(Base):
    """One user's facts, tokenized and sealed, as of one memory version (ADR 0026): what a
    process loads instead of decrypting every fact. Rebuildable; dropped by a trigger when a
    fact or an entity is deleted, so nothing a person deleted stays in it."""

    __tablename__ = "memory_index_segments"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[UUID] = mapped_column()  # the sealed content is bound to it
    version: Mapped[int] = mapped_column(BigInteger)
    format: Mapped[str] = mapped_column(Text)  # of the code that tokenized it
    facts: Mapped[int] = mapped_column(Integer)
    built_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    content: Mapped[bytes] = mapped_column(LargeBinary)


class FactVersion(Base):
    """Every change to a fact, with who made it and why; the snapshot is sealed."""

    __tablename__ = "fact_versions"
    __table_args__ = (_check("actor", ACTORS),)

    fact_id: Mapped[UUID] = mapped_column(
        ForeignKey("facts.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    actor: Mapped[str] = mapped_column(Text)
    change: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    content: Mapped[bytes] = mapped_column(LargeBinary)
    # The model registry version and a hash of the instructions in force when a model wrote
    # this version (`memory.store.written_by`); empty for a change made by hand.
    registry_version: Mapped[int | None] = mapped_column(Integer)
    prompt: Mapped[str | None] = mapped_column(Text)


# Operational items from brain dumps (#28): exact semantics, not memory. A reminder is an item
# with `remind_at`. Title, quote and notes are sealed in `content`. The life model (ADR 0024)
# adds the hierarchy above tasks: a vision or value at the top, goals, projects, milestones and
# routines under them, linked by `parent_id` (migration 0018 keeps a parent the same user's
# item and refuses cycles).
ItemKind = Literal[
    "task", "commitment", "note", "vision", "value", "goal", "project", "milestone", "routine"
]
ITEM_KINDS: tuple[str, ...] = get_args(ItemKind)
# What task lists, plans and counts show; the life kinds above them are read as a tree.
ACTIONABLE_KINDS: tuple[ItemKind, ...] = ("task", "commitment", "note")
ItemStatus = Literal["open", "done", "dropped"]
ITEM_STATUSES: tuple[str, ...] = get_args(ItemStatus)
Direction = Literal["i_owe", "they_owe"]
DIRECTIONS: tuple[str, ...] = get_args(Direction)
ExtractionStatus = Literal["done", "held", "paused", "skipped", "failed"]
EXTRACTION_STATUSES: tuple[str, ...] = get_args(ExtractionStatus)


class Item(Base):
    __tablename__ = "items"
    __table_args__ = (
        _check("kind", ITEM_KINDS),
        _check("status", ITEM_STATUSES),
        CheckConstraint(
            "direction IS NULL OR direction IN (" + ", ".join(f"'{d}'" for d in DIRECTIONS) + ")",
            name="direction",
        ),
        Index("ix_items_user_id_status", "user_id", "status"),
        # For the sweep that finds reminders due, across everyone.
        Index(
            "ix_items_remind_at",
            "remind_at",
            postgresql_where=text("status = 'open' AND remind_at IS NOT NULL"),
        ),
        CheckConstraint("progress IS NULL OR (progress >= 0 AND progress <= 100)", name="progress"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="open")
    parent_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("items.id", ondelete="SET NULL"), index=True
    )
    target_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recurrence: Mapped[str | None] = mapped_column(Text)  # an RFC 5545 RRULE
    progress: Mapped[int | None] = mapped_column(SmallInteger)  # percent
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    all_day: Mapped[bool] = mapped_column(server_default=text("false"))
    remind_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    direction: Mapped[str | None] = mapped_column(Text)
    person_entity_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("entities.id", ondelete="SET NULL"), index=True
    )
    source_event_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("events.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    content: Mapped[bytes] = mapped_column(LargeBinary)
    # The chat turn that wrote the row: the id of the message it answers (migration 0032).
    turn_id: Mapped[UUID | None] = mapped_column(default=turn.current)


class Extraction(Base):
    """One per captured event: what the warm path made of it. Counts only, no content."""

    __tablename__ = "extractions"
    __table_args__ = (
        _check("status", EXTRACTION_STATUSES),
        # For the sweep that replays what was held or failed, across everyone.
        Index(
            "ix_extractions_to_replay",
            "finished_at",
            postgresql_where=text("status IN ('held', 'failed')"),
        ),
    )

    event_id: Mapped[UUID] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)  # a fixed code such as "no_zdr_route"
    tasks: Mapped[int] = mapped_column(Integer, server_default="0")
    reminders: Mapped[int] = mapped_column(Integer, server_default="0")
    commitments: Mapped[int] = mapped_column(Integer, server_default="0")
    notes: Mapped[int] = mapped_column(Integer, server_default="0")
    facts: Mapped[int] = mapped_column(Integer, server_default="0")
    dropped: Mapped[int] = mapped_column(Integer, server_default="0")  # failed the quote check
    completed: Mapped[int] = mapped_column(Integer, server_default="0")  # open items it closed
    moved: Mapped[int] = mapped_column(Integer, server_default="0")  # open items it re-dated
    episodes: Mapped[int] = mapped_column(Integer, server_default="0")  # what happened, kept
    # Where the user spoke, so a replay resolves dates the same way; ids and zone are all it needs.
    timezone: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, server_default="1")
    failures: Mapped[int] = mapped_column(Integer, server_default="0")  # failed writes alone
    finished_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Episode(Base):
    """What happened on a day or what the person said they felt, in their own words from
    one capture (ADR 0034). Deleted with its capture; never scored, never inferred."""

    __tablename__ = "episodes"
    __table_args__ = (Index("ix_episodes_user_id_day", "user_id", "day"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    source_event_id: Mapped[UUID] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), index=True
    )
    day: Mapped[date] = mapped_column(Date)  # the local day it happened
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    content: Mapped[bytes] = mapped_column(LargeBinary)
    registry_version: Mapped[int | None] = mapped_column(Integer)
    prompt: Mapped[str | None] = mapped_column(Text)


# Agent safety (ADR 0010, #35). Arguments are sealed: the exact recipient and content are the
# user's data, shown on the approval card and in the audit log, and gone with their key.
# "approved" is claimed and not yet known to have run; "done" and "failed" are written with
# the audit row of the run, so an approval still "approved" minutes later has stalled.
ApprovalStatus = Literal["pending", "approved", "rejected", "expired", "done", "failed"]
APPROVAL_STATUSES: tuple[str, ...] = get_args(ApprovalStatus)
AuditOutcome = Literal["executed", "failed", "denied", "pending", "rejected"]
AUDIT_OUTCOMES: tuple[str, ...] = get_args(AuditOutcome)


class Approval(Base):
    __tablename__ = "approvals"
    __table_args__ = (_check("status", APPROVAL_STATUSES),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    tool: Mapped[str] = mapped_column(Text)
    schema_hash: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="pending")
    tainted: Mapped[bool] = mapped_column()
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    content: Mapped[bytes] = mapped_column(LargeBinary)
    # The chat turn that wrote the row: the id of the message it answers (migration 0032).
    turn_id: Mapped[UUID | None] = mapped_column(default=turn.current)


# What Sakha asks instead of guessing (ADR 0028, #117). The wording, the answers offered and
# the answer given are sealed; `tainted` says the turn had read someone else's words.
QuestionStatus = Literal["open", "answered", "skipped", "expired"]
QUESTION_STATUSES: tuple[str, ...] = get_args(QuestionStatus)


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (
        _check("status", QUESTION_STATUSES),
        Index("ix_questions_user_id_status", "user_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(Text, server_default="open")
    tainted: Mapped[bool] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    content: Mapped[bytes] = mapped_column(LargeBinary)
    # The chat turn that wrote the row: the id of the message it answers (migration 0032).
    turn_id: Mapped[UUID | None] = mapped_column(default=turn.current)
    # The life area a question raised by code is about (migration 0040); empty otherwise.
    area: Mapped[str | None] = mapped_column(Text)
    # Raised by a ritual (migration 0044): outside the three that may wait at once (A-39).
    ritual: Mapped[bool] = mapped_column(server_default=text("false"))


CardKind = Literal["question", "approval", "fact"]
CARD_KINDS: tuple[str, ...] = get_args(CardKind)


class Deferral(Base):
    """A card in the inbox the person put off with "Not now" (A-60, migration 0042): its
    kind and id, how many times, and until when. No words."""

    __tablename__ = "deferrals"
    __table_args__ = (_check("kind", CARD_KINDS),)

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(Text, primary_key=True)
    card_id: Mapped[UUID] = mapped_column(primary_key=True)
    times: Mapped[int] = mapped_column(SmallInteger)
    until: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AuditEntry(Base):
    """Append-only: the app role may insert and read, never change or remove a row."""

    __tablename__ = "audit_log"
    __table_args__ = (
        _check("outcome", AUDIT_OUTCOMES),
        Index("ix_audit_log_user_id_at", "user_id", "at"),  # the newest rows of one person
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    tool: Mapped[str] = mapped_column(Text)
    tier: Mapped[str] = mapped_column(Text)
    verdict: Mapped[str] = mapped_column(Text)
    approver: Mapped[str] = mapped_column(Text)  # "policy" or "user"
    model: Mapped[str | None] = mapped_column(Text)
    tainted: Mapped[bool] = mapped_column()
    outcome: Mapped[str] = mapped_column(Text)
    approval_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("approvals.id", ondelete="SET NULL"), index=True
    )
    content: Mapped[bytes] = mapped_column(LargeBinary)
    # The chat turn that wrote the row: the id of the message it answers (migration 0032).
    turn_id: Mapped[UUID | None] = mapped_column(default=turn.current)


# Conversation (#86): one thread per user; text, citations and approvals are sealed.
MessageRole = Literal["user", "assistant"]
MESSAGE_ROLES: tuple[str, ...] = get_args(MessageRole)


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        _check("role", MESSAGE_ROLES),
        Index("ix_messages_user_id_created_at", "user_id", "created_at"),
        # For the sweep that finishes unanswered turns (migration 0028).
        Index("ix_messages_said_at", "created_at", postgresql_where=text("role = 'user'")),
        # Talk's words still to be read into memory (migration 0063).
        Index("ix_messages_to_read", "user_id", postgresql_where=text("to_read")),
        # The replies that name a message (the turn service level, migration 0078).
        Index("ix_messages_turn_id", "turn_id", postgresql_where=text("turn_id IS NOT NULL")),
        _once_per_client("messages"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # "chat", or what a proactive message is: "ritual:morning", "reminder", ...
    kind: Mapped[str] = mapped_column(Text, server_default="chat")
    disclosed: Mapped[bool] = mapped_column(server_default=text("false"))  # carried the AI notice
    crisis: Mapped[bool] = mapped_column(server_default=text("false"))
    content: Mapped[bytes] = mapped_column(LargeBinary)
    # Of a spoken reply, the part the person heard before they talked over it or stopped it,
    # sealed apart from `content`, which stays as written (migration 0062).
    heard: Mapped[bytes | None] = mapped_column(LargeBinary)
    client_id: Mapped[UUID | None] = mapped_column()  # as on events
    # The process that took the message (`turn.process`), so one left by a dead process is
    # answered at once; None when the process had no id to give (migration 0048); `chat.LEFT`
    # once its turn failed and the process lived on (migration 0050).
    taken_by: Mapped[str | None] = mapped_column(Text, default=turn.process)
    # Words said in Talk not yet read into memory with the rest of their stretch
    # (`chat.keep_spoken`, migration 0063).
    to_read: Mapped[bool] = mapped_column(server_default=text("false"))
    # Of a reply, the person's message it answers (migration 0071): a task's reply can land
    # after they have said more, and the lookups count it only for that message.
    turn_id: Mapped[UUID | None] = mapped_column(default=turn.current)


# Work the brain does beside the conversation (report 52 section 4, migrations 0071 and 0072):
# a turn, the morning plan, a web search, a picture's reading, a dump's sorting.
TaskKind = Literal["turn", "plan", "search", "read", "sort"]
TASK_KINDS: tuple[str, ...] = get_args(TaskKind)
TaskStatus = Literal["queued", "running", "done", "held", "needs_approval", "failed"]
TASK_STATUSES: tuple[str, ...] = get_args(TaskStatus)
TaskSource = Literal["talk", "chat", "sakha"]  # sakha: work it starts itself (the plan)
TASK_SOURCES: tuple[str, ...] = get_args(TaskSource)


class Task(Base):
    """A turn Talk's front was told is under way: queued past the process's limit on turns at
    once and run by a workflow, or run on past Talk's cap. What it is about and what it said
    are sealed; `turn_id` is the person's message it answers and `reply_id` the message that
    carries its result."""

    __tablename__ = "tasks"
    __table_args__ = (
        _check("kind", TASK_KINDS),
        _check("status", TASK_STATUSES),
        _check("source", TASK_SOURCES),
        Index("ix_tasks_user_id_status", "user_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="queued")
    source: Mapped[str] = mapped_column(Text)
    tainted: Mapped[bool] = mapped_column()
    turn_id: Mapped[UUID | None] = mapped_column(default=turn.current)
    workflow_id: Mapped[str | None] = mapped_column(Text)
    reply_id: Mapped[UUID | None] = mapped_column()
    content: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# Task contexts (report 57 section 3.3): the record of a task as the planner understands it.
TaskContextStatus = Literal["drafting", "asking", "ready", "confirmed", "promoted", "dropped"]
TASK_CONTEXT_STATUSES: tuple[str, ...] = get_args(TaskContextStatus)


class TaskContext(Base):
    """The goal as understood, the assumptions, the ranked questions and the proposed steps,
    sealed; the status, the version each write carries, the capture and messages it reads
    and the question currently asked in the clear (`pa_sakha_core.task_contexts`)."""

    __tablename__ = "task_contexts"
    __table_args__ = (
        _check("status", TASK_CONTEXT_STATUSES),
        Index("ix_task_contexts_user_id_status", "user_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(Text, server_default="drafting")
    version: Mapped[int] = mapped_column(Integer, server_default="1")
    tainted: Mapped[bool] = mapped_column()
    capture_id: Mapped[UUID | None] = mapped_column()
    message_ids: Mapped[list[UUID]] = mapped_column(ARRAY(Uuid()), server_default=text("'{}'"))
    question_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("questions.id", ondelete="SET NULL"), index=True
    )
    turn_id: Mapped[UUID | None] = mapped_column(default=turn.current)
    content: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# Rituals and nudges (#29). Times are local to the user's time zone.
RitualKind = Literal["morning", "evening", "weekly"]
RITUAL_KINDS: tuple[str, ...] = get_args(RitualKind)
RitualStatus = Literal["sent", "accepted"]
RITUAL_STATUSES: tuple[str, ...] = get_args(RitualStatus)


class UserSettings(Base):
    __tablename__ = "user_settings"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    timezone: Mapped[str] = mapped_column(Text)
    morning_at: Mapped[time] = mapped_column(Time, server_default="07:30")
    evening_at: Mapped[time] = mapped_column(Time, server_default="21:00")
    weekly_day: Mapped[int] = mapped_column(Integer, server_default="6")  # Monday is 0
    rituals_on: Mapped[bool] = mapped_column(server_default=text("true"))
    quiet_start: Mapped[time] = mapped_column(Time, server_default="22:00")
    quiet_end: Mapped[time] = mapped_column(Time, server_default="07:00")
    nudge_budget: Mapped[int] = mapped_column(Integer, server_default="3")
    muted: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    onboarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DailyRitual(Base):
    __tablename__ = "rituals"
    __table_args__ = (
        _check("kind", RITUAL_KINDS),
        _check("status", RITUAL_STATUSES),
        UniqueConstraint("user_id", "kind", "local_day", name="uq_rituals_once_a_day"),
        Index("ix_rituals_local_day", "local_day"),  # for `made_rituals()`, across everyone
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(Text)
    local_day: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Text, server_default="sent")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # When the user engaged: a morning plan accepted, or a reply or an item acted on the same
    # day after an evening check-in or weekly review (#48, Weekly Ritual Users).
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    content: Mapped[bytes] = mapped_column(LargeBinary)


class Nudge(Base):
    """A proactive message. Reminders the user asked for are nudges too, but only unsolicited
    kinds count against the daily budget."""

    __tablename__ = "nudges"
    __table_args__ = (
        UniqueConstraint("item_id", "kind", "due_at", name="uq_nudges_once_per_due_time"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(Text)
    item_id: Mapped[UUID | None] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    local_day: Mapped[date] = mapped_column(Date)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    outcome: Mapped[str] = mapped_column(Text, server_default="sent")


class CrisisActivation(Base):
    """Crisis protocol activations per day, surface and layer, for SB 243 reporting.
    No user, no content: aggregate counts only (report 07 section 2.5)."""

    __tablename__ = "crisis_activations_daily"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    surface: Mapped[str] = mapped_column(Text, primary_key=True)  # chat, dump, onboarding
    layer: Mapped[str] = mapped_column(Text, primary_key=True)  # rules or model
    count: Mapped[int] = mapped_column(Integer, server_default="0")


# Compiled memory pages (#31, ADR 0006): a rebuildable view of active facts. The path and
# markdown are sealed (a path can name a person); `cites` holds the fact ids a page was built
# from, so a trigger drops the page the moment one of them is deleted, changed or retired.
# vision.md and goal pages are compiled from the goal hierarchy (ADR 0024) and cite item ids;
# any change to a life item drops them (migration 0019).
PageKind = Literal["core", "style", "routines", "entity", "index", "vision", "goal", "area"]
PAGE_KINDS: tuple[str, ...] = get_args(PageKind)
# The life areas with a page of their own (migration 0073): health and money never (A-39).
PAGE_AREAS: tuple[str, ...] = (
    "work", "learning", "home", "relationships", "community", "interests", "other"
)  # fmt: skip


class Page(Base):
    __tablename__ = "pages"
    __table_args__ = (
        _check("kind", PAGE_KINDS),
        _check("area", PAGE_AREAS),
        UniqueConstraint(
            "user_id",
            "kind",
            "anchor",
            "goal_id",
            "area",
            name="uq_pages_one_per_anchor",
            postgresql_nulls_not_distinct=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(Text)
    anchor: Mapped[UUID | None] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), index=True
    )
    goal_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), index=True
    )
    area: Mapped[str | None] = mapped_column(Text)
    cites: Mapped[list[UUID]] = mapped_column(ARRAY(Uuid()), server_default=text("'{}'"))
    version: Mapped[int] = mapped_column(Integer, server_default="1")
    compiled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    content: Mapped[bytes] = mapped_column(LargeBinary)


class ConsolidationRun(Base):
    """One nightly consolidation per user and local day: counts only, never content."""

    __tablename__ = "consolidation_runs"
    __table_args__ = (UniqueConstraint("user_id", "local_day", name="uq_consolidation_once_a_day"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    local_day: Mapped[date] = mapped_column(Date)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pages_changed: Mapped[int] = mapped_column(Integer, server_default="0")
    pages_removed: Mapped[int] = mapped_column(Integer, server_default="0")
    lines_changed: Mapped[int] = mapped_column(Integer, server_default="0")  # profile churn
    facts_expired: Mapped[int] = mapped_column(Integer, server_default="0")
    conflicts: Mapped[int] = mapped_column(Integer, server_default="0")
    orphans: Mapped[int] = mapped_column(Integer, server_default="0")


# Consented debug capture (#70, ADR 0020 and research 11 section 6.4). Traces never carry
# content; a user can instead share their model turns for a bounded window. Captures are
# sealed with the user's key and expire; every break-glass read is recorded for the user.
class DebugConsent(Base):
    __tablename__ = "debug_consents"
    __table_args__ = (Index("ix_debug_consents_user_id", "user_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DebugCapture(Base):
    __tablename__ = "debug_captures"
    __table_args__ = (Index("ix_debug_captures_user_id", "user_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    consent_id: Mapped[UUID] = mapped_column(
        ForeignKey("debug_consents.id", ondelete="CASCADE"), index=True
    )
    tier: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    content: Mapped[bytes] = mapped_column(LargeBinary)


class DebugRead(Base):
    """A break-glass read of one capture or reported reply; shown to the user."""

    __tablename__ = "debug_reads"
    __table_args__ = (
        Index("ix_debug_reads_user_id", "user_id"),
        _check("kind", ("capture", "report")),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    capture_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("debug_captures.id", ondelete="SET NULL"), index=True
    )
    report_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("reply_reports.id", ondelete="SET NULL"), index=True
    )
    kind: Mapped[str] = mapped_column(Text, server_default="capture")
    operator: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


ReportReason = Literal["offensive", "wrong", "unsafe", "other"]
REPORT_REASONS: tuple[str, ...] = get_args(ReportReason)


class ReplyReport(Base):
    """One person's report and sealed note for one Sakha chat reply."""

    __tablename__ = "reply_reports"
    __table_args__ = (_check("reason", REPORT_REASONS),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    message_id: Mapped[UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), unique=True, index=True
    )
    reason: Mapped[str] = mapped_column(Text)
    content: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TeamNote(Base):
    """A note a person sends the team from Settings (ADR 0039), sealed with their key; the
    founder opens it with `python -m pa_sakha_core.beta feedback`, which marks it read."""

    __tablename__ = "team_notes"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    content: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# Connectors (#33, ADR 0012). A connection is the token vault for one provider: the refresh
# token, sync token and push-channel token are sealed with the user's key. Calendar events
# keep their times in the clear for today's queries; titles and places are sealed.
class CalendarHandoff(Base):
    __tablename__ = "calendar_handoffs"
    __table_args__ = (Index("ix_calendar_handoffs_expires_at", "expires_at"),)

    code_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PendingCalendarConnection(Base):
    __tablename__ = "pending_calendar_connections"
    __table_args__ = (Index("ix_pending_calendar_connections_expires_at", "expires_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    code_hash: Mapped[str] = mapped_column(Text, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    content: Mapped[bytes] = mapped_column(LargeBinary)


class LinkTry(Base):
    """One link a person asked Sakha to fetch, kept only while it counts against their
    limit (`pa_sakha_api.tries`): no address, no content."""

    __tablename__ = "link_tries"
    __table_args__ = (Index("ix_link_tries_user_id_tried_at", "user_id", "tried_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    tried_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class VoiceTry(Base):
    """One clip heard or sentence said for a person, kept only while it counts against their
    hour (`pa_sakha_core.voice_tries`): no words, no audio."""

    __tablename__ = "voice_tries"
    __table_args__ = (
        CheckConstraint("kind IN ('hear', 'say')", name="ck_voice_tries_kind"),
        Index("ix_voice_tries_user_id_kind_tried_at", "user_id", "kind", "tried_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(Text)
    tried_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SpeechTicket(Base):
    """One sentence handed over to be streamed (`pa_sakha_api.tickets`): kept sealed until its
    stream is opened once or it expires."""

    __tablename__ = "speech_tickets"
    __table_args__ = (Index("ix_speech_tickets_expires_at", "expires_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    code_hash: Mapped[str] = mapped_column(Text, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    content: Mapped[bytes] = mapped_column(LargeBinary)


ConnectionStatus = Literal["active", "broken"]
CONNECTION_STATUSES: tuple[str, ...] = get_args(ConnectionStatus)


class Connection(Base):
    __tablename__ = "connections"
    __table_args__ = (
        _check("status", CONNECTION_STATUSES),
        CheckConstraint("provider IN ('google_calendar')", name="provider"),
        UniqueConstraint("user_id", "provider", name="uq_connections_one_per_provider"),
        UniqueConstraint("channel_id", name="uq_connections_channel_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    provider: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="active")
    channel_id: Mapped[str | None] = mapped_column(Text)
    channel_resource_id: Mapped[str | None] = mapped_column(Text)
    channel_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    content: Mapped[bytes] = mapped_column(LargeBinary)


class CalendarEvent(Base):
    __tablename__ = "calendar_events"
    __table_args__ = (
        UniqueConstraint("connection_id", "external_id", name="uq_calendar_events_external"),
        Index("ix_calendar_events_user_id_start_at", "user_id", "start_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    connection_id: Mapped[UUID] = mapped_column(ForeignKey("connections.id", ondelete="CASCADE"))
    external_id: Mapped[str] = mapped_column(Text)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    all_day: Mapped[bool] = mapped_column(server_default=text("false"))
    content: Mapped[bytes] = mapped_column(LargeBinary)


class UsageDailyGlobal(Base):
    """Model spend with no user in it (#71): what deleted accounts and retired ledger rows
    leave behind, so gross margin history survives deletion."""

    __tablename__ = "usage_daily_global"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    tier: Mapped[str] = mapped_column(Text, primary_key=True)
    endpoint: Mapped[str] = mapped_column(Text, primary_key=True)
    calls: Mapped[int] = mapped_column(Integer, server_default="0")
    input_tokens: Mapped[int] = mapped_column(BigInteger, server_default="0")
    output_tokens: Mapped[int] = mapped_column(BigInteger, server_default="0")
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(14, 8), server_default="0")


# Documents (#118, ADR 0025): the sealed bytes live in the blob store (pa_sakha_core.documents).
AttachmentTrust = Literal["user_direct", "external"]
AttachmentStatus = Literal["extracted", "no_text", "failed"]


class Attachment(Base):
    __tablename__ = "attachments"
    __table_args__ = (
        CheckConstraint("trust IN ('user_direct', 'external')", name="attachment_trust"),
        CheckConstraint("status IN ('extracted', 'no_text', 'failed')", name="status"),
        Index("ix_attachments_user_id_created_at", "user_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    event_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("events.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    mime: Mapped[str] = mapped_column(Text)
    size: Mapped[int] = mapped_column(Integer)
    pages: Mapped[int] = mapped_column(Integer, server_default="0")
    trust: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    hidden_chars: Mapped[int] = mapped_column(Integer, server_default="0")
    blob_sha256: Mapped[str] = mapped_column(Text)
    content: Mapped[bytes] = mapped_column(LargeBinary)  # sealed: the file name


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    attachment_id: Mapped[UUID] = mapped_column(
        ForeignKey("attachments.id", ondelete="CASCADE"), index=True
    )
    page: Mapped[int] = mapped_column(Integer)
    content: Mapped[bytes] = mapped_column(LargeBinary)
