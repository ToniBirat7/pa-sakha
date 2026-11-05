import {
  actionName,
  auditLine,
  dayLabel,
  domainTitle,
  factLabel,
  historyLine,
  needsSecondStep,
  pageTitle,
  parseCorePage,
  type Schemas,
  SUMMARY_EMPTY,
  seenLabel,
  sourceLine,
} from '@pa-sakha/ts-core'
import { DateTimePickerAndroid } from '@react-native-community/datetimepicker'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Pressable, RefreshControl, ScrollView, Text, TextInput, View } from 'react-native'
import { Button, Card, FactRow } from './components'
import { ScreenHeader } from './ScreenHeader'
import type { Session } from './session'
import { useTheme } from './theme'

export type MemorySession = Pick<
  Session,
  | 'knowledge'
  | 'factsIn'
  | 'searchKnowledge'
  | 'episodes'
  | 'correctEpisode'
  | 'deleteEpisode'
  | 'why'
  | 'correct'
  | 'confirm'
  | 'deleteFact'
  | 'audit'
  | 'pages'
  | 'coverage'
  | 'shareDownload'
>

const message = (e: unknown) => (e instanceof Error ? e.message : String(e))
const DAYS_PAGE = 100
const DAYS_MOST = 500
type Episode = Schemas['EpisodeView']

// A day has no time zone. Noon keeps its calendar date when formatted locally.
const episodeDay = (day: string) => dayLabel(`${day}T12:00:00`)
const before = (last: Episode | undefined) => (last ? { day: last.day, id: last.id } : undefined)
const localDay = (date: Date) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
const names = (value: string) =>
  value
    .split('\n')
    .map((name) => name.trim())
    .filter(Boolean)

function EpisodeRow({
  episode,
  onCorrect,
  onDelete,
}: {
  episode: Episode
  onCorrect: (change: Schemas['EpisodeChange']) => Promise<boolean>
  onDelete: () => void
}) {
  const { color, font, radius, space } = useTheme()
  const [editing, setEditing] = useState(false)
  const [day, setDay] = useState(episode.day)
  const [people, setPeople] = useState(episode.people.join('\n'))
  const [places, setPlaces] = useState(episode.places.join('\n'))
  const [feeling, setFeeling] = useState(episode.feeling ?? '')
  const quote = episode.quote.trim().replace(/\s+/g, ' ')
  const quoteStart = quote.match(/^.{1,30}(?= |$)/)?.[0] ?? quote.split(' ')[0]
  const label = `the day of ${episodeDay(episode.day)}: ${quoteStart}`
  const body = { color: color.text, fontSize: font.size.md }
  const muted = { color: color.textMuted, fontSize: font.size.sm }
  const input = {
    ...body,
    borderColor: color.border,
    borderWidth: 1,
    borderRadius: radius.md,
    padding: space.md,
    minHeight: 44,
  }
  const startEditing = () => {
    setDay(episode.day)
    setPeople(episode.people.join('\n'))
    setPlaces(episode.places.join('\n'))
    setFeeling(episode.feeling ?? '')
    setEditing(true)
  }
  const pickDay = () => {
    const [year = 2000, month = 1, date = 1] = day.split('-').map(Number)
    DateTimePickerAndroid.open({
      mode: 'date',
      value: new Date(year, month - 1, date, 12),
      maximumDate: new Date(),
      onValueChange: (_event, value) => setDay(localDay(value)),
    })
  }

  return (
    <View
      style={{
        borderTopColor: color.border,
        borderTopWidth: 1,
        paddingVertical: space.md,
        gap: space.sm,
      }}
    >
      <Text style={{ ...body, fontWeight: '600' }}>
        {episodeDay(episode.day)}
        {episode.sensitivity === 'high' ? (
          <Text style={{ color: color.warning, fontWeight: '400' }}> sensitive</Text>
        ) : null}
      </Text>
      <Text style={body}>{episode.quote}</Text>
      {editing ? (
        <>
          <Button
            variant="secondary"
            label={`Day: ${episodeDay(day)}`}
            accessibilityLabel={`Day for ${label}`}
            onPress={pickDay}
          />
          <TextInput
            accessibilityLabel={`People for ${label}, one per line`}
            multiline
            value={people}
            onChangeText={setPeople}
            placeholder="People, one per line"
            placeholderTextColor={color.textMuted}
            style={input}
          />
          <TextInput
            accessibilityLabel={`Places for ${label}, one per line`}
            multiline
            value={places}
            onChangeText={setPlaces}
            placeholder="Places, one per line"
            placeholderTextColor={color.textMuted}
            style={input}
          />
          <TextInput
            accessibilityLabel={`Feeling for ${label}`}
            value={feeling}
            onChangeText={setFeeling}
            maxLength={500}
            placeholder="Feeling"
            placeholderTextColor={color.textMuted}
            style={input}
          />
        </>
      ) : (
        <>
          {episode.people.length ? (
            <Text style={muted}>People: {episode.people.join(', ')}</Text>
          ) : null}
          {episode.places.length ? (
            <Text style={muted}>Places: {episode.places.join(', ')}</Text>
          ) : null}
          {episode.feeling ? <Text style={muted}>Feeling: {episode.feeling}</Text> : null}
        </>
      )}
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
        {editing ? (
          <>
            <Button
              label="Save"
              accessibilityLabel={`Save ${label}`}
              disabled={day > localDay(new Date())}
              onPress={() => {
                void onCorrect({ day, people: names(people), places: names(places), feeling }).then(
                  (saved) => {
                    if (saved) setEditing(false)
                  },
                )
              }}
            />
            <Button
              variant="quiet"
              label="Cancel"
              accessibilityLabel={`Cancel ${label}`}
              onPress={() => setEditing(false)}
            />
          </>
        ) : (
          <>
            <Button
              variant="secondary"
              label="Correct"
              accessibilityLabel={`Correct ${label}`}
              onPress={startEditing}
            />
            <Button
              variant="quiet"
              label="Delete"
              accessibilityLabel={`Delete ${label}`}
              onPress={onDelete}
            />
          </>
        )}
      </View>
    </View>
  )
}

/** What Sakha knows: every fact, where it came from, and one tap to confirm, correct or
 * delete it. */
export function Memory({
  session,
  onBack,
  query = '',
  onClearQuery,
}: {
  session: MemorySession
  onBack?: () => void
  /** Words searched for from the drawer: the matching facts are shown first. */
  query?: string
  onClearQuery?: () => void
}) {
  const { color, font, space } = useTheme()
  const [known, setKnown] = useState<Schemas['KnowledgeOut'] | null>(null)
  const [why, setWhy] = useState<Schemas['Why'] | null>(null)
  const [audit, setAudit] = useState<Schemas['AuditOut'][]>([])
  const [pages, setPages] = useState<Schemas['PageOut'][]>([])
  const [seen, setSeen] = useState<Schemas['CoverageLine'][]>([])
  const [episodes, setEpisodes] = useState<Episode[]>([])
  const [moreDays, setMoreDays] = useState(false)
  const [loadingDays, setLoadingDays] = useState(false)
  const daysShown = useRef(DAYS_PAGE)
  const [open, setOpen] = useState<string | null>(null)
  const [openFactId, setOpenFactId] = useState<string | null>(null)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const [loadingDomain, setLoadingDomain] = useState<string | null>(null)
  const [exporting, setExporting] = useState<'json' | 'markdown' | null>(null)
  const [found, setFound] = useState<Schemas['FactView'][] | null>(null)
  const asked = query.trim()
  const search = useCallback(async () => {
    if (!asked) {
      setFound(null)
      return
    }
    try {
      setFound(await session.searchKnowledge(asked))
    } catch (e) {
      setError(message(e))
    }
  }, [session, asked])
  useEffect(() => {
    void search()
  }, [search])

  const corePage = pages.find((p) => p.path === 'core.md')
  const summaryLines = useMemo(() => parseCorePage(corePage), [corePage])
  const hasSummaryFacts = summaryLines.some((l) => Boolean(l.factId))

  const factById = useMemo(() => {
    const map = new Map<string, Schemas['FactView']>()
    if (!known) return map
    for (const f of known.to_confirm) map.set(f.id, f)
    for (const g of known.groups) {
      for (const f of g.facts) map.set(f.id, f)
    }
    return map
  }, [known])

  const takeData = async (format: 'json' | 'markdown') => {
    if (exporting) return
    setExporting(format)
    setError('')
    try {
      await session.shareDownload(
        format === 'json' ? '/v1/export' : '/v1/export?format=markdown',
        format === 'json' ? 'sakha-export.json' : 'sakha-export.md',
        format === 'json' ? 'application/json' : 'text/markdown',
      )
    } catch (e) {
      setError(message(e))
    } finally {
      setExporting(null)
    }
  }

  const daysUpTo = useCallback(async () => {
    const days: Episode[] = []
    while (days.length < daysShown.current) {
      const limit = Math.min(DAYS_MOST, daysShown.current - days.length)
      const page = await session.episodes(limit, before(days.at(-1)))
      days.push(...page)
      if (page.length < limit) return { days, more: false }
    }
    return { days, more: true }
  }, [session])

  const load = useCallback(async () => {
    try {
      const [memory, did, compiled, map, days] = await Promise.all([
        session.knowledge(),
        session.audit(),
        session.pages(),
        session.coverage(),
        daysUpTo(),
      ])
      setSeen(map)
      setKnown(memory)
      setAudit(did)
      setPages(compiled)
      setEpisodes(days.days)
      setMoreDays(days.more)
      setError('')
      void search() // a fact changed or gone changes what the search shows
    } catch (e) {
      setError(message(e))
    }
  }, [session, daysUpTo, search])

  const showEarlierDays = async () => {
    setError('')
    setLoadingDays(true)
    try {
      const page = await session.episodes(DAYS_PAGE, before(episodes.at(-1)))
      daysShown.current = episodes.length + DAYS_PAGE
      setEpisodes((current) => [
        ...current,
        ...page.filter((day) => !current.some((shown) => shown.id === day.id)),
      ])
      setMoreDays(page.length === DAYS_PAGE)
    } catch (e) {
      setError(message(e))
    } finally {
      setLoadingDays(false)
    }
  }

  useEffect(() => {
    void load()
  }, [load])

  const run = async (work: () => Promise<void>, done: string): Promise<boolean> => {
    setError('')
    setNotice('')
    try {
      await work()
      setNotice(done)
      await load()
      return true
    } catch (e) {
      setError(message(e))
      return false
    }
  }

  const showAll = async (domain: string, offset: number, total: number) => {
    setError('')
    setLoadingDomain(domain)
    try {
      const rest: Schemas['FactView'][] = []
      while (offset + rest.length < total) {
        const batch = await session.factsIn(domain, offset + rest.length)
        if (!batch.length) break
        rest.push(...batch)
      }
      // A reload while the pages came in shows its own first page, not these.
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
      setError(message(e))
    } finally {
      setLoadingDomain(null)
    }
  }

  const row = (fact: Schemas['FactView']) => (
    <FactRow
      key={fact.id}
      fact={fact}
      onWhy={() =>
        void session
          .why(fact.id)
          .then(setWhy)
          .catch((e: unknown) => setError(message(e)))
      }
      onCorrect={(value) => void run(() => session.correct(fact.id, value), 'Corrected.')}
      onDelete={() =>
        void run(async () => {
          if (why?.fact.id === fact.id) setWhy(null)
          if (openFactId === fact.id) setOpenFactId(null)
          await session.deleteFact(fact.id)
        }, 'Deleted. Sakha no longer knows that.')
      }
      {...(fact.status === 'pending' || fact.status === 'conflict'
        ? {
            // `deliberate` only after the step that showed the fact in full (A-61).
            onConfirm: () =>
              void run(() => session.confirm(fact.id, needsSecondStep(fact)), 'Confirmed.'),
            onKeepOld: () =>
              void run(
                () => session.deleteFact(fact.id),
                `Kept ${fact.replaces ?? 'what Sakha had'}.`,
              ),
          }
        : {})}
    />
  )

  const muted = { color: color.textMuted, fontSize: font.size.sm }
  const body = { color: color.text, fontSize: font.size.md }
  const empty =
    known !== null && !known.to_confirm.length && !known.groups.length && !episodes.length

  return (
    <View style={{ flex: 1 }}>
      <ScreenHeader title="Knowledge" onBack={onBack} />
      <ScrollView
        style={{ flex: 1 }}
        contentContainerStyle={{ padding: space.xl, gap: space.lg }}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => {
              setRefreshing(true)
              void load().finally(() => setRefreshing(false))
            }}
          />
        }
      >
        <Text
          accessibilityRole="header"
          style={{ color: color.text, fontSize: font.size.lg, fontWeight: '700' }}
        >
          What Sakha knows
        </Text>
        <Text style={muted}>
          Everything Sakha remembers about you. Correct it, delete it, or see where it came from.
        </Text>
        {error ? (
          <Text accessibilityRole="alert" style={{ color: color.danger, fontSize: font.size.md }}>
            {error}
          </Text>
        ) : null}
        {notice ? (
          <Text accessibilityLiveRegion="polite" style={body}>
            {notice}
          </Text>
        ) : null}
        {known === null && !error ? <Text style={muted}>Loading</Text> : null}
        <Card title="What Sakha knows about you">
          {!hasSummaryFacts ? (
            <Text style={muted}>{SUMMARY_EMPTY}</Text>
          ) : (
            summaryLines.map((line) => {
              if (line.heading) {
                return (
                  <Text
                    key={line.key}
                    style={{
                      color: color.textMuted,
                      fontSize: font.size.sm,
                      fontWeight: '700',
                      marginTop: space.xs,
                      paddingTop: space.xs,
                    }}
                  >
                    {line.heading}
                  </Text>
                )
              }
              if (!line.factId) return null
              const factId = line.factId
              const isOpen = openFactId === factId
              // Only a fact that is loaded gets actions: its sensitivity and domain decide
              // whether forgetting it takes a second step (A-61), so none is ever guessed.
              const fact = factById.get(factId)
              if (!fact) {
                return (
                  <View
                    key={line.key}
                    style={{
                      minHeight: 44,
                      justifyContent: 'center',
                      paddingVertical: space.xs,
                      borderTopColor: color.border,
                      borderTopWidth: 1,
                    }}
                  >
                    <Text style={{ color: color.text, fontSize: font.size.md }}>{line.text}</Text>
                  </View>
                )
              }
              return (
                <View key={line.key}>
                  {isOpen ? (
                    <View>
                      <Pressable
                        accessibilityRole="button"
                        accessibilityLabel={`Close ${line.text}`}
                        onPress={() => setOpenFactId(null)}
                        style={{
                          minHeight: 44,
                          justifyContent: 'center',
                          paddingVertical: space.xs,
                          borderTopColor: color.border,
                          borderTopWidth: 1,
                        }}
                      >
                        <Text
                          style={{ color: color.accent, fontSize: font.size.sm, fontWeight: '600' }}
                        >
                          {line.text}
                        </Text>
                      </Pressable>
                      {row(fact)}
                    </View>
                  ) : (
                    <Pressable
                      accessibilityRole="button"
                      accessibilityLabel={line.text}
                      onPress={() => setOpenFactId(factId)}
                      style={{
                        minHeight: 44,
                        justifyContent: 'center',
                        paddingVertical: space.xs,
                        borderTopColor: color.border,
                        borderTopWidth: 1,
                      }}
                    >
                      <Text style={{ color: color.text, fontSize: font.size.md }}>{line.text}</Text>
                    </Pressable>
                  )}
                </View>
              )
            })
          )}
        </Card>
        {empty ? <Text style={muted}>Nothing yet. Sakha learns from what you tell it.</Text> : null}
        {why ? (
          <Card
            accent
            title="Why Sakha knows this"
            actions={<Button variant="secondary" label="Close" onPress={() => setWhy(null)} />}
          >
            <Text style={{ ...body, fontWeight: '600' }}>
              {factLabel(why.fact.subject, why.fact.predicate)}: {why.fact.value}
            </Text>
            {why.sources.map((s) => (
              <View
                key={s.event_id}
                style={{ borderLeftColor: color.accent, borderLeftWidth: 3, paddingLeft: space.md }}
              >
                <Text style={body}>{s.text}</Text>
                <Text style={muted}>{sourceLine(s)}</Text>
              </View>
            ))}
            {why.sources.length ? null : <Text style={muted}>You told Sakha this directly.</Text>}
            {why.history.map((h) => (
              <Text key={h.version} style={muted}>
                {historyLine(h)}
              </Text>
            ))}
          </Card>
        ) : null}
        {seen.length ? (
          <Card title="What Sakha can see">
            <Text style={muted}>
              Sakha works only from what is listed here. Where it says "not seen", Sakha asks you
              instead of guessing.
            </Text>
            {seen.map((line) => (
              <View key={line.area}>
                <Text style={{ ...body, fontWeight: '600' }}>
                  {line.area}: {seenLabel(line.state)}
                </Text>
                <Text style={body}>{line.says}</Text>
                {line.as_of ? <Text style={muted}>Latest: {dayLabel(line.as_of)}.</Text> : null}
              </View>
            ))}
          </Card>
        ) : null}
        {asked && found ? (
          <Card
            accent
            title={`Search: “${asked}”`}
            actions={
              onClearQuery ? (
                <Button variant="secondary" label="Clear search" onPress={onClearQuery} />
              ) : null
            }
          >
            {found.length ? (
              found.map(row)
            ) : (
              <Text style={muted}>Nothing Sakha knows matches “{asked}”.</Text>
            )}
          </Card>
        ) : null}
        {known?.to_confirm.length ? (
          <Card title="Is this right?">{known.to_confirm.map(row)}</Card>
        ) : null}
        {known?.groups.map((group) => (
          <Card key={group.domain} title={domainTitle(group.domain)}>
            {group.facts.map(row)}
            {group.total > group.facts.length ? (
              <Button
                variant="secondary"
                label={loadingDomain === group.domain ? 'Loading' : `Show all ${group.total}`}
                disabled={loadingDomain !== null}
                onPress={() => void showAll(group.domain, group.facts.length, group.total)}
              />
            ) : null}
          </Card>
        ))}
        {known === null ? null : (
          <>
            <Card title="Days Sakha kept">
              {episodes.length ? (
                episodes.map((episode) => (
                  <EpisodeRow
                    key={episode.id}
                    episode={episode}
                    onCorrect={(change) =>
                      run(() => session.correctEpisode(episode.id, change), 'Corrected.')
                    }
                    onDelete={() =>
                      void run(
                        () => session.deleteEpisode(episode.id),
                        'Deleted. Sakha no longer keeps that day.',
                      )
                    }
                  />
                ))
              ) : (
                <Text style={muted}>No days kept yet.</Text>
              )}
              {moreDays ? (
                <Button
                  variant="secondary"
                  label={loadingDays ? 'Loading' : 'Show earlier days'}
                  disabled={loadingDays}
                  onPress={() => void showEarlierDays()}
                />
              ) : null}
            </Card>
            <Card title="What Sakha did">
              {audit.length ? (
                audit.map((a) => (
                  <View key={`${a.at}-${a.tool}`}>
                    <Text style={body}>{actionName(a.tool)}</Text>
                    <Text style={muted}>{auditLine(a)}</Text>
                  </View>
                ))
              ) : (
                <Text style={muted}>No actions yet.</Text>
              )}
            </Card>
            <Card title="Your pages">
              <Text style={muted}>
                What Sakha knows, written up as pages it reads before it answers. They are rebuilt
                from the facts above, so a correction or delete shows here at once.
              </Text>
              {pages.map((page) => (
                <View key={page.path}>
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel={pageTitle(page)}
                    accessibilityState={{ expanded: open === page.path }}
                    onPress={() => setOpen(open === page.path ? null : page.path)}
                    style={{ minHeight: 44, justifyContent: 'center' }}
                  >
                    <Text
                      style={{ color: color.accent, fontSize: font.size.md, fontWeight: '600' }}
                    >
                      {pageTitle(page)}
                    </Text>
                    <Text style={muted}>{page.path}</Text>
                  </Pressable>
                  {open === page.path ? (
                    <Text
                      selectable
                      style={{ ...body, fontFamily: 'monospace', fontSize: font.size.sm }}
                    >
                      {page.markdown}
                    </Text>
                  ) : null}
                </View>
              ))}
            </Card>
            <Card title="Take your data">
              <Text style={body}>Download everything Sakha holds about you.</Text>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
                <Button
                  variant="secondary"
                  label={exporting === 'json' ? 'Downloading JSON' : 'JSON'}
                  disabled={exporting !== null}
                  onPress={() => void takeData('json')}
                />
                <Button
                  variant="secondary"
                  label={exporting === 'markdown' ? 'Downloading Markdown' : 'Markdown'}
                  disabled={exporting !== null}
                  onPress={() => void takeData('markdown')}
                />
              </View>
            </Card>
          </>
        )}
      </ScrollView>
    </View>
  )
}
