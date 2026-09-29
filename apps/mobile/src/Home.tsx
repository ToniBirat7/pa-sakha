import { useCallback, useEffect, useState } from 'react'
import { Pressable, StyleSheet, Switch, Text, View } from 'react-native'
import { Button } from './components'
import { Memory, type MemorySession } from './Memory'
import type { Notifier } from './notifier'
import type { Session, Status } from './session'
import { Today, type TodaySession } from './Today'
import { useTheme } from './theme'

export type SessionLike = TodaySession &
  MemorySession &
  Pick<Session, 'restore' | 'signIn' | 'confirmAdult' | 'signOut'>

type Step = 'loading' | 'sign-in' | 'adult' | 'today'

export function viewFor(status: Status | null): Step {
  if (status === null) return 'loading'
  if (!status.signedIn) return 'sign-in'
  return status.adult ? 'today' : 'adult'
}

/** Sign in once, confirm 18+, then Today. */
export function Home({ session, notifier }: { session: SessionLike; notifier?: Notifier }) {
  const { color, space, font } = useTheme()
  const [status, setStatus] = useState<Status | null>(null)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  const [adult, setAdult] = useState(false)
  const [tab, setTab] = useState<'today' | 'memory'>('today')

  const run = useCallback(async (work: () => Promise<Status>) => {
    setBusy(true)
    setNote('')
    try {
      setStatus(await work())
    } catch (e) {
      setNote(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }, [])

  useEffect(() => {
    void run(() => session.restore())
  }, [run, session])

  const view = viewFor(status)
  if (view === 'today') {
    const tabs = [
      { key: 'today', label: 'Today' },
      { key: 'memory', label: 'Memory' },
    ] as const
    return (
      <View style={{ flex: 1, backgroundColor: color.bg }}>
        {tab === 'today' ? (
          <Today
            session={session}
            notifier={notifier}
            onSignOut={() =>
              void run(async () => {
                await notifier?.clear()
                return session.signOut()
              })
            }
          />
        ) : (
          <Memory session={session} />
        )}
        <View
          accessibilityRole="tablist"
          style={{ flexDirection: 'row', borderTopColor: color.border, borderTopWidth: 1 }}
        >
          {tabs.map((t) => (
            <Pressable
              key={t.key}
              accessibilityRole="tab"
              accessibilityState={{ selected: tab === t.key }}
              onPress={() => setTab(t.key)}
              style={{ flex: 1, alignItems: 'center', paddingVertical: space.md, minHeight: 48 }}
            >
              <Text
                style={{
                  color: tab === t.key ? color.accent : color.textMuted,
                  fontSize: font.size.md,
                  fontWeight: tab === t.key ? '700' : '400',
                }}
              >
                {t.label}
              </Text>
            </Pressable>
          ))}
        </View>
      </View>
    )
  }

  const styles = StyleSheet.create({
    screen: { flex: 1, backgroundColor: color.bg, padding: space.xl, gap: space.lg },
    title: { color: color.text, fontSize: font.size.xl, fontWeight: '700' },
    body: { color: color.text, fontSize: font.size.md },
    muted: { color: color.textMuted, fontSize: font.size.sm },
    row: { flexDirection: 'row', alignItems: 'center', gap: space.md },
  })

  return (
    <View style={styles.screen}>
      <Text accessibilityRole="header" style={styles.title}>
        Sakha
      </Text>
      {view === 'loading' ? <Text style={styles.muted}>Opening</Text> : null}
      {view === 'sign-in' ? (
        <>
          <Text style={styles.body}>
            Sign in once. After that, anything on your mind is one tap away.
          </Text>
          <Button
            label={busy ? 'Waiting for the browser' : 'Sign in'}
            disabled={busy}
            onPress={() => void run(() => session.signIn())}
          />
        </>
      ) : null}
      {view === 'adult' ? (
        <>
          <View style={styles.row}>
            <Switch accessibilityLabel="I am 18 or older" value={adult} onValueChange={setAdult} />
            <Text style={styles.body}>I am 18 or older</Text>
          </View>
          <Button
            label="Continue"
            disabled={!adult || busy}
            onPress={() => void run(() => session.confirmAdult())}
          />
        </>
      ) : null}
      {note ? (
        <Text accessibilityLiveRegion="polite" style={styles.body}>
          {note}
        </Text>
      ) : null}
    </View>
  )
}
