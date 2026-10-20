import {
  auditLine,
  dayLabel,
  domainTitle,
  historyLine,
  needsSecondStep,
  type Schemas,
  seenLabel,
  sourceLine,
} from '@pa-sakha/ts-core'
import { useCallback, useEffect, useState } from 'react'
import { Pressable, RefreshControl, ScrollView, Text, TextInput, View } from 'react-native'
import { Button, Card, FactRow } from './components'
import type { Session } from './session'
import { useTheme } from './theme'

export type MemorySession = Pick<
  Session,
  | 'knowledge'
  | 'factsIn'
  | 'why'
  | 'correct'
  | 'confirm'
  | 'deleteFact'
  | 'audit'
  | 'pages'
  | 'coverage'
>

const message = (e: unknown) => (e instanceof Error ? e.message : String(e))

/** What Sakha knows: every fact, where it came from, and one tap to confirm, correct or
 * delete it. */
export function Memory({
  session,
  onDeleteAccount,
}: {
  session: MemorySession
  onDeleteAccount?: () => Promise<void>
}) {
  const { color, font, radius, space } = useTheme()
  const [confirmDelete, setConfirmDelete] = useState('')
  const [known, setKnown] = useState<Schemas['KnowledgeOut'] | null>(null)
  const [why, setWhy] = useState<Schemas['Why'] | null>(null)
  const [audit, setAudit] = useState<Schemas['AuditOut'][]>([])
  const [pages, setPages] = useState<Schemas['PageOut'][]>([])
  const [seen, setSeen] = useState<Schemas['CoverageLine'][]>([])
  const [open, setOpen] = useState<string | null>(null)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const [loadingDomain, setLoadingDomain] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      const [memory, did, compiled, map] = await Promise.all([
        session.knowledge(),
        session.audit(),
        session.pages(),
        session.coverage(),
      ])
      setSeen(map)
      setKnown(memory)
      setAudit(did)
      setPages(compiled)
      setError('')
    } catch (e) {
      setError(message(e))
    }
  }, [session])

  useEffect(() => {
    void load()
  }, [load])

  const run = async (work: () => Promise<void>, done: string) => {
    setError('')
    setNotice('')
    try {
      await work()
      setNotice(done)
      await load()
    } catch (e) {
      setError(message(e))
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
  const empty = known !== null && !known.to_confirm.length && !known.groups.length

  return (
    <ScrollView
      style={{ flex: 1, backgroundColor: color.bg }}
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
        style={{ color: color.text, fontSize: font.size.xl, fontWeight: '700' }}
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
      {empty ? <Text style={muted}>Nothing yet. Sakha learns from what you tell it.</Text> : null}
      {why ? (
        <Card
          accent
          title="Why Sakha knows this"
          actions={<Button variant="secondary" label="Close" onPress={() => setWhy(null)} />}
        >
          <Text style={{ ...body, fontWeight: '600' }}>
            {why.fact.subject}, {why.fact.predicate}: {why.fact.value}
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
          <Card title="What Sakha did">
            {audit.length ? (
              audit.map((a) => (
                <View key={`${a.at}-${a.tool}`}>
                  <Text style={body}>{a.tool.replaceAll('_', ' ')}</Text>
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
                  accessibilityState={{ expanded: open === page.path }}
                  onPress={() => setOpen(open === page.path ? null : page.path)}
                  style={{ minHeight: 44, justifyContent: 'center' }}
                >
                  <Text style={{ color: color.accent, fontSize: font.size.md, fontWeight: '600' }}>
                    {page.path}
                  </Text>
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
          {onDeleteAccount ? (
            <Card title="Delete account">
              <Text style={body}>
                This deletes everything Sakha holds about you, at once and for good.
              </Text>
              <TextInput
                accessibilityLabel="Type delete to confirm"
                placeholder="Type delete to confirm"
                placeholderTextColor={color.textMuted}
                autoCapitalize="none"
                autoCorrect={false}
                value={confirmDelete}
                onChangeText={setConfirmDelete}
                style={{
                  ...body,
                  borderColor: color.border,
                  borderWidth: 1,
                  borderRadius: radius.md,
                  padding: space.md,
                  minHeight: 48,
                }}
              />
              <Button
                label="Delete my account"
                variant="secondary"
                disabled={confirmDelete.trim().toLowerCase() !== 'delete'}
                onPress={() => void onDeleteAccount().catch((e: unknown) => setError(message(e)))}
              />
            </Card>
          ) : null}
        </>
      )}
    </ScrollView>
  )
}
