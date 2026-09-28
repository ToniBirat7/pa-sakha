import { domainTitle, historyLine, type Schemas, sourceLine } from '@pa-sakha/ts-core'
import { useCallback, useEffect, useState } from 'react'
import { RefreshControl, ScrollView, Text, View } from 'react-native'
import { Button, Card, FactRow } from './components'
import type { Session } from './session'
import { useTheme } from './theme'

export type MemorySession = Pick<
  Session,
  'knowledge' | 'why' | 'correct' | 'confirm' | 'deleteFact'
>

const message = (e: unknown) => (e instanceof Error ? e.message : String(e))

/** What Sakha knows: every fact, where it came from, and one tap to confirm, correct or
 * delete it. */
export function Memory({ session }: { session: MemorySession }) {
  const { color, font, space } = useTheme()
  const [known, setKnown] = useState<Schemas['KnowledgeOut'] | null>(null)
  const [why, setWhy] = useState<Schemas['Why'] | null>(null)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [refreshing, setRefreshing] = useState(false)

  const load = useCallback(async () => {
    try {
      setKnown(await session.knowledge())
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
      {...(fact.status === 'pending'
        ? { onConfirm: () => void run(() => session.confirm(fact.id), 'Confirmed.') }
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
      {known?.to_confirm.length ? (
        <Card title="Is this right?">{known.to_confirm.map(row)}</Card>
      ) : null}
      {known?.groups.map((group) => (
        <Card key={group.domain} title={domainTitle(group.domain)}>
          {group.facts.map(row)}
        </Card>
      ))}
    </ScrollView>
  )
}
