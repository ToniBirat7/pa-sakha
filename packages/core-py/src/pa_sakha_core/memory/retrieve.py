"""Memory retrieval in the application over the user's decrypted facts (ADR 0021).

Score = lexical match (IDF-weighted, Devanagari and Latin) + entity match (names and aliases in
the query) + a little confidence and recency. Only active facts inside their validity window
are candidates. High-sensitivity facts surface only when the query matches their own words,
so a work-planning question never pulls up a health note (cross-domain leakage, report 03
section 8.6).
"""

import math
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Fact
from pa_sakha_core.memory.gate import FactContent
from pa_sakha_core.memory.store import Sealer, load_entities, load_facts
from pa_sakha_core.memory.text import normalize, tokens

ENTITY_BONUS = 2.0
RECENCY_DAYS = 180.0


@dataclass(frozen=True)
class Hit:
    fact_id: UUID
    kind: str
    content: FactContent
    confidence: float
    score: float


async def retrieve(
    session: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    query: str,
    *,
    now: datetime | None = None,
    limit: int = 10,
    include_sensitive: bool = False,
    mark_used: bool = True,
) -> list[Hit]:
    now = now or datetime.now(UTC)
    sealer = Sealer(session, keyring, user_id)
    names = {e.id: [c.name, *c.aliases] for e, c in await load_entities(sealer, session)}
    facts = [
        f
        for f in await load_facts(sealer, session, ("active",))
        if f.row.valid_to is None or f.row.valid_to > now
    ]
    if not facts:
        return []
    query_tokens = set(tokens(query))
    padded_query = f" {normalize(query)} "
    mentioned = {
        entity_id
        for entity_id, entity_names in names.items()
        if any(f" {normalize(n)} " in padded_query for n in entity_names)
    }

    def own_words(content: FactContent) -> set[str]:
        return set(tokens(f"{content.predicate} {content.value} {content.domain}"))

    docs: list[set[str]] = []
    for f in facts:
        linked = [
            n
            for eid in (f.row.subject_entity_id, f.row.object_entity_id)
            if eid
            for n in names.get(eid, [])
        ]
        docs.append(own_words(f.content) | set(tokens(" ".join([f.content.subject, *linked]))))
    frequency: dict[str, int] = {}
    for doc in docs:
        for token in doc:
            frequency[token] = frequency.get(token, 0) + 1

    hits: list[Hit] = []
    for f, doc in zip(facts, docs, strict=True):
        lexical = sum(math.log(1 + len(docs) / frequency[t]) for t in query_tokens & doc)
        linked = {f.row.subject_entity_id, f.row.object_entity_id} & mentioned
        entity = ENTITY_BONUS if linked else 0.0
        if lexical == 0 and entity == 0:
            continue
        if f.content.sensitivity == "high" and not include_sensitive:
            if not query_tokens & own_words(f.content):
                continue  # asked about the person or topic, not about this sensitive detail
        age_days = max((now - f.row.recorded_at).total_seconds() / 86_400, 0.0)
        recency = math.exp(-age_days / RECENCY_DAYS)
        confidence = float(f.row.confidence)
        score = lexical + entity + 0.5 * confidence + 0.5 * recency
        hits.append(Hit(f.row.id, f.row.kind, f.content, confidence, score))
    hits.sort(key=lambda h: h.score, reverse=True)
    hits = hits[:limit]
    if mark_used and hits:
        await session.execute(
            update(Fact)
            .where(Fact.id.in_([h.fact_id for h in hits]))
            .values(use_count=Fact.use_count + 1, last_used_at=now)
        )
    return hits
