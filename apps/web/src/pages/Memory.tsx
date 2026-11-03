import {
  auditLine,
  dayLabel,
  domainTitle,
  historyLine,
  needsSecondStep,
  parseCorePage,
  SUMMARY_EMPTY,
  seenLabel,
  sourceLine,
} from '@pa-sakha/ts-core'
import { Badge, Button, Card, FactRow } from '@pa-sakha/ui'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, errorText, must, type Schemas } from '../api'

type Fact = Schemas['FactView']
type Knowledge = Schemas['KnowledgeOut']
type Why = Schemas['Why']
type Audit = Schemas['AuditOut']
type PageOut = Schemas['PageOut']
type Seen = Schemas['CoverageLine']
type Episode = Schemas['EpisodeView']
type EpisodeChange = Schemas['EpisodeChange']

// How loud each state of the coverage map is.
const TONE: Record<Seen['state'], 'success' | 'accent' | 'neutral'> = {
  live: 'success',
  snapshot: 'accent',
  told: 'accent',
  not_seen: 'neutral',
}

// Days are read a page at a time, newest first; a reload reads as many as were shown.
const DAYS_PAGE = 100
const DAYS_MOST = 500 // the most the API gives in one page

async function daysAfter(last: Episode | undefined, limit: number): Promise<Episode[]> {
  const before = last ? { before_day: last.day, before_id: last.id } : {}
  return must(api.GET('/v1/memory/episodes', { params: { query: { limit, ...before } } }))
}

async function daysUpTo(count: number): Promise<{ days: Episode[]; more: boolean }> {
  const days: Episode[] = []
  while (days.length < count) {
    const limit = Math.min(DAYS_MOST, count - days.length)
    const page = await daysAfter(days.at(-1), limit)
    days.push(...page)
    if (page.length < limit) return { days, more: false }
  }
  return { days, more: true }
}

// An episode's date has no time or zone; format that calendar day in the viewer's zone.
const episodeDay = (day: string) => dayLabel(`${day}T12:00:00`)
const localToday = () => {
  const today = new Date()
  return `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`
}

function EpisodeRow({
  episode,
  onCorrect,
  onDelete,
}: {
  episode: Episode
  onCorrect: (change: EpisodeChange) => Promise<boolean>
  onDelete: () => void
}) {
  const [editing, setEditing] = useState(false)
  const [day, setDay] = useState(episode.day)
  const [people, setPeople] = useState(episode.people.join('\n'))
  const [places, setPlaces] = useState(episode.places.join('\n'))
  const [feeling, setFeeling] = useState(episode.feeling ?? '')
  const quote = episode.quote.trim().replace(/\s+/g, ' ')
  const quoteStart = quote.match(/^.{1,30}(?= |$)/)?.[0] ?? quote.split(' ')[0]
  const label = `the day of ${episodeDay(episode.day)}: ${quoteStart}`
  const names = (value: string) =>
    value
      .split('\n')
      .map((name) => name.trim())
      .filter(Boolean)
  const startEditing = () => {
    setDay(episode.day)
    setPeople(episode.people.join('\n'))
    setPlaces(episode.places.join('\n'))
    setFeeling(episode.feeling ?? '')
    setEditing(true)
  }

  return (
    <li className="ps-fact">
      <div className="ps-fact-text">
        <strong>{episodeDay(episode.day)}</strong>
        {episode.sensitivity === 'high' ? <Badge tone="warning">sensitive</Badge> : null}
        <blockquote className="app-quote">
          <p>{episode.quote}</p>
        </blockquote>
        {editing ? (
          <>
            <label className="app-field">
              <span className="app-label">Day</span>
              <input
                className="ps-input"
                type="date"
                max={localToday()}
                value={day}
                onChange={(e) => setDay(e.target.value)}
              />
            </label>
            <label className="app-field">
              <span className="app-label">People, one per line</span>
              <textarea
                className="ps-input"
                value={people}
                onChange={(e) => setPeople(e.target.value)}
              />
            </label>
            <label className="app-field">
              <span className="app-label">Places, one per line</span>
              <textarea
                className="ps-input"
                value={places}
                onChange={(e) => setPlaces(e.target.value)}
              />
            </label>
            <label className="app-field">
              <span className="app-label">Feeling</span>
              <input
                className="ps-input"
                value={feeling}
                maxLength={500}
                onChange={(e) => setFeeling(e.target.value)}
              />
            </label>
          </>
        ) : (
          <>
            {episode.people.length ? (
              <p className="ps-muted ps-small">People: {episode.people.join(', ')}</p>
            ) : null}
            {episode.places.length ? (
              <p className="ps-muted ps-small">Places: {episode.places.join(', ')}</p>
            ) : null}
            {episode.feeling ? (
              <p className="ps-muted ps-small">Feeling: {episode.feeling}</p>
            ) : null}
          </>
        )}
      </div>
      <div className="ps-item-actions">
        {editing ? (
          <>
            <Button
              onClick={async () => {
                if (
                  await onCorrect({ day, people: names(people), places: names(places), feeling })
                ) {
                  setEditing(false)
                }
              }}
            >
              Save
            </Button>
            <Button variant="ghost" onClick={() => setEditing(false)}>
              Cancel
            </Button>
          </>
        ) : (
          <>
            <Button variant="ghost" aria-label={`Correct ${label}`} onClick={startEditing}>
              Correct
            </Button>
            <Button variant="danger" aria-label={`Delete ${label}`} onClick={onDelete}>
              Delete
            </Button>
          </>
        )}
      </div>
    </li>
  )
}

export function Memory() {
  const [known, setKnown] = useState<Knowledge | null>(null)
  const [audit, setAudit] = useState<Audit[]>([])
  const [pages, setPages] = useState<PageOut[]>([])
  const [seen, setSeen] = useState<Seen[]>([])
  const [episodes, setEpisodes] = useState<Episode[]>([])
  const [why, setWhy] = useState<Why | null>(null)
  const [openFactId, setOpenFactId] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [loadingDomain, setLoadingDomain] = useState<string | null>(null)
  const [moreDays, setMoreDays] = useState(false)
  const [loadingDays, setLoadingDays] = useState(false)
  const daysShown = useRef(DAYS_PAGE)

  const corePage = pages.find((p) => p.path === 'core.md')
  const summaryLines = useMemo(() => parseCorePage(corePage), [corePage])
  const hasSummaryFacts = summaryLines.some((l) => Boolean(l.factId))

  const factById = useMemo(() => {
    const map = new Map<string, Fact>()
    if (!known) return map
    for (const f of known.to_confirm) map.set(f.id, f)
    for (const g of known.groups) {
      for (const f of g.facts) map.set(f.id, f)
    }
    return map
  }, [known])

  const load = useCallback(async () => {
    try {
      const [memory, did, compiled, map, days] = await Promise.all([
        must(api.GET('/v1/memory')),
        must(api.GET('/v1/audit')),
        must(api.GET('/v1/memory/pages')),
        must(api.GET('/v1/memory/coverage')),
        daysUpTo(daysShown.current),
      ])
      setSeen(map)
      setKnown(memory)
      setAudit(did)
      setPages(compiled)
      setEpisodes(days.days)
      setMoreDays(days.more)
    } catch (e) {
      setError(errorText(e))
    }
  }, [])

  const showEarlierDays = async () => {
    setError('')
    setLoadingDays(true)
    try {
      const page = await daysAfter(episodes.at(-1), DAYS_PAGE)
      daysShown.current = episodes.length + DAYS_PAGE
      setEpisodes((current) => [
        ...current,
        ...page.filter((e) => !current.some((c) => c.id === e.id)),
      ])
      setMoreDays(page.length === DAYS_PAGE)
    } catch (e) {
      setError(errorText(e))
    } finally {
      setLoadingDays(false)
    }
  }

  useEffect(() => {
    void load()
  }, [load])

  const run = async (work: () => Promise<unknown>, done: string) => {
    setError('')
    try {
      await work()
      setNotice(done)
      await load()
      return true
    } catch (e) {
      setError(errorText(e))
      return false
    }
  }

  const showAll = async (domain: string, offset: number, total: number) => {
    setError('')
    setLoadingDomain(domain)
    try {
      const rest: Fact[] = []
      while (offset + rest.length < total) {
        const batch = await must(
          api.GET('/v1/memory/facts', {
            params: { query: { domain, offset: offset + rest.length, limit: 500 } },
          }),
        )
        if (!batch.length) break
        rest.push(...batch)
      }
      setKnown((current) =>
        current && current === known
          ? {
              ...current,
              groups: current.groups.map((group) =>
                group.domain === domain ? { ...group, facts: [...group.facts, ...rest] } : group,
              ),
            }
          : current,
      )
    } catch (e) {
      setError(errorText(e))
    } finally {
      setLoadingDomain(null)
    }
  }

  const row = (fact: Fact) => {
    const params = { path: { fact_id: fact.id } }
    return (
      <FactRow
        key={fact.id}
        subject={fact.subject}
        predicate={fact.predicate}
        value={fact.value}
        status={fact.status}
        sensitive={fact.sensitivity === 'high'}
        onWhy={() =>
          void must(api.GET('/v1/memory/facts/{fact_id}/why', { params }))
            .then(setWhy)
            .catch((e: unknown) => setError(errorText(e)))
        }
        onCorrect={(value) =>
          void run(
            () => must(api.PATCH('/v1/memory/facts/{fact_id}', { params, body: { value } })),
            'Corrected.',
          )
        }
        onDelete={() =>
          void run(() => {
            if (why?.fact.id === fact.id) setWhy(null)
            if (openFactId === fact.id) setOpenFactId(null)
            return must(api.DELETE('/v1/memory/facts/{fact_id}', { params }))
          }, 'Deleted. Sakha no longer knows that.')
        }
        {...(fact.status === 'pending' || fact.status === 'conflict'
          ? {
              secondStep: needsSecondStep(fact),
              replaces: fact.replaces ?? null,
              // Sent only from the step that showed the fact in full, or for a plain fact.
              onConfirm: () =>
                void run(
                  () =>
                    must(
                      api.POST('/v1/memory/facts/{fact_id}/confirm', {
                        params,
                        body: { deliberate: needsSecondStep(fact) },
                      }),
                    ),
                  'Confirmed.',
                ),
              onKeepOld: () =>
                void run(
                  () => must(api.DELETE('/v1/memory/facts/{fact_id}', { params })),
                  `Kept ${fact.replaces ?? 'what Sakha had'}.`,
                ),
            }
          : {})}
      />
    )
  }

  return (
    <>
      <h1 className="app-title">What Sakha knows</h1>
      <p className="ps-muted">
        Everything Sakha remembers about you. Correct it, delete it, or see where it came from.
      </p>
      {error ? (
        <p role="alert" className="app-error">
          {error}
        </p>
      ) : null}
      {notice ? <p role="status">{notice}</p> : null}
      {known === null && !error ? <p className="ps-muted">Loading</p> : null}
      <Card title="What Sakha knows about you" label="What Sakha knows about you">
        {!hasSummaryFacts ? (
          <p className="ps-muted">{SUMMARY_EMPTY}</p>
        ) : (
          <ul className="ps-list ps-summary-list">
            {summaryLines.map((line) => {
              if (line.heading) {
                return (
                  <li key={line.key} className="ps-summary-heading">
                    <strong>{line.heading}</strong>
                  </li>
                )
              }
              if (!line.factId) return null
              const factId = line.factId
              const isOpen = openFactId === factId
              const fact = factById.get(factId) ?? {
                id: factId,
                attribution: 'you',
                confidence: 1,
                domain: 'general',
                kind: 'biographical',
                object: null,
                predicate: line.text.split(':')[0]?.trim() ?? '',
                recorded_at: new Date().toISOString(),
                sensitivity: 'low',
                sources: [],
                status: 'active',
                subject: 'you',
                trust: 'user_direct',
                valid_from: null,
                valid_to: null,
                value: line.text.split(':').slice(1).join(':').trim(),
              }
              return (
                <li key={line.key} className="ps-summary-item">
                  {isOpen ? (
                    <div>
                      <Button
                        variant="ghost"
                        className="ps-summary-line"
                        aria-expanded="true"
                        aria-label={`Close ${line.text}`}
                        onClick={() => setOpenFactId(null)}
                      >
                        {line.text}
                      </Button>
                      <ul className="ps-list">{row(fact)}</ul>
                    </div>
                  ) : (
                    <Button
                      variant="ghost"
                      className="ps-summary-line"
                      aria-expanded="false"
                      aria-label={line.text}
                      onClick={() => setOpenFactId(factId)}
                    >
                      {line.text}
                    </Button>
                  )}
                </li>
              )
            })}
          </ul>
        )}
      </Card>
      {why ? (
        <Card
          title="Why Sakha knows this"
          tone="accent"
          label="Why Sakha knows this"
          actions={
            <Button variant="secondary" onClick={() => setWhy(null)}>
              Close
            </Button>
          }
        >
          <p>
            <strong>
              {why.fact.subject}, {why.fact.predicate}: {why.fact.value}
            </strong>
          </p>
          {why.sources.map((s) => (
            <blockquote key={s.event_id} className="app-quote">
              <p>{s.text}</p>
              <p className="ps-muted ps-small">{sourceLine(s)}</p>
            </blockquote>
          ))}
          {why.sources.length ? null : (
            <p className="ps-muted ps-small">You told Sakha this directly.</p>
          )}
          {why.history.map((h) => (
            <p key={h.version} className="ps-muted ps-small">
              {historyLine(h)}
            </p>
          ))}
        </Card>
      ) : null}
      {known?.to_confirm.length ? (
        <Card title="Is this right?" tone="warning" label="To confirm">
          <ul className="ps-list">{known.to_confirm.map(row)}</ul>
        </Card>
      ) : null}
      {known?.groups.map((group) => (
        <Card
          key={group.domain}
          title={domainTitle(group.domain)}
          label={domainTitle(group.domain)}
        >
          <ul className="ps-list">{group.facts.map(row)}</ul>
          {group.total > group.facts.length ? (
            <Button
              variant="secondary"
              disabled={loadingDomain !== null}
              onClick={() => void showAll(group.domain, group.facts.length, group.total)}
            >
              {loadingDomain === group.domain ? 'Loading' : `Show all ${group.total}`}
            </Button>
          ) : null}
        </Card>
      ))}
      {known && !known.groups.length && !known.to_confirm.length && !episodes.length ? (
        <p className="ps-muted">Sakha doesn't know anything about you yet.</p>
      ) : null}
      {seen.length ? (
        <Card title="What Sakha can see" label="What Sakha can see">
          <p className="ps-muted">
            Sakha works only from what is listed here. Where it says "not seen", Sakha asks you
            instead of guessing.
          </p>
          <ul className="ps-list app-seen">
            {seen.map((line) => (
              <li key={line.area} className="ps-item">
                <span className="ps-item-text">
                  <strong>{line.area}</strong>
                  <Badge tone={TONE[line.state]}>{seenLabel(line.state)}</Badge>
                  <br />
                  {line.says}
                  {line.as_of ? (
                    <span className="ps-muted ps-small"> Latest: {dayLabel(line.as_of)}.</span>
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
      {known === null ? null : (
        <>
          <Card title="Days you told Sakha about" label="Days you told Sakha about">
            {episodes.length ? (
              <ul className="ps-list">
                {episodes.map((episode) => {
                  const params = { path: { episode_id: episode.id } }
                  return (
                    <EpisodeRow
                      key={episode.id}
                      episode={episode}
                      onCorrect={(change) =>
                        run(
                          () =>
                            must(
                              api.PATCH('/v1/memory/episodes/{episode_id}', {
                                params,
                                body: change,
                              }),
                            ),
                          'Corrected.',
                        )
                      }
                      onDelete={() =>
                        void run(
                          () => must(api.DELETE('/v1/memory/episodes/{episode_id}', { params })),
                          'Deleted. Sakha no longer keeps that day.',
                        )
                      }
                    />
                  )
                })}
              </ul>
            ) : (
              <p className="ps-muted">No days kept yet.</p>
            )}
            {moreDays ? (
              <Button
                variant="secondary"
                disabled={loadingDays}
                onClick={() => void showEarlierDays()}
              >
                {loadingDays ? 'Loading' : 'Show earlier days'}
              </Button>
            ) : null}
          </Card>
          <Card title="What Sakha did" label="What Sakha did">
            {audit.length ? (
              <ul className="ps-list">
                {audit.map((a) => (
                  <li key={`${a.at}-${a.tool}`} className="ps-item">
                    <span>{a.tool.replaceAll('_', ' ')}</span>
                    <span className="ps-muted ps-small">{auditLine(a)}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="ps-muted">No actions yet.</p>
            )}
          </Card>
          <Card title="Your pages" label="Your pages">
            <p className="ps-muted">
              What Sakha knows, written up as pages it reads before it answers. They are rebuilt
              from the facts above, so a correction or delete shows here at once.
            </p>
            {pages.map((page) => (
              <details key={page.path} className="app-page">
                <summary>{page.path}</summary>
                <pre>{page.markdown}</pre>
              </details>
            ))}
          </Card>
          <Card title="Take your data" label="Export">
            <p>Download everything Sakha holds about you.</p>
            <div className="ps-card-actions">
              <a
                className="ps-button ps-button-secondary app-link-button"
                href="/v1/export"
                download
              >
                JSON
              </a>
              <a
                className="ps-button ps-button-secondary app-link-button"
                href="/v1/export?format=markdown"
                download="sakha-export.md"
              >
                Markdown
              </a>
            </div>
          </Card>
        </>
      )}
    </>
  )
}
