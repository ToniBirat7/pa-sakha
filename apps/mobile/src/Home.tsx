import { colors, radius } from '@pa-sakha/ui/tokens'
import { useCallback, useEffect, useState } from 'react'
import { Pressable, StyleSheet, Switch, Text, View } from 'react-native'
import { Chat, type ChatSession } from './Chat'
import { Button } from './components'
import type { Incoming } from './incoming'
import { Memory, type MemorySession } from './Memory'
import type { Notifier } from './notifier'
import { Onboarding, type OnboardingSession } from './Onboarding'
import { Settings, type SettingsSession } from './Settings'
import type { Session, Status } from './session'
import { Today, type TodaySession } from './Today'
import { useTheme } from './theme'
import { VoiceHome, type VoiceSession } from './voice/VoiceHome'

export type SessionLike = TodaySession &
  ChatSession &
  MemorySession &
  OnboardingSession &
  SettingsSession &
  VoiceSession &
  Pick<Session, 'restore' | 'signIn' | 'confirmAdult' | 'signOut' | 'deleteAccount' | 'onSignedOut'>

/** Text shared to Sakha or a tap on the quick settings tile (src/incoming.ts). */
export type Inbox = {
  take: () => Incoming | null
  listen: (onArrival: () => void) => () => void
}

const DELETED = 'Your account and everything Sakha knew about you are deleted.'

type Step = 'loading' | 'sign-in' | 'adult' | 'today'

type Tab = 'today' | 'talk' | 'chat' | 'knowledge' | 'settings'

export function viewFor(status: Status | null): Step {
  if (status === null) return 'loading'
  if (!status.signedIn) return 'sign-in'
  return status.adult ? 'today' : 'adult'
}

/** Sign in once, confirm 18+, then Today. */
export function Home({
  session,
  notifier,
  inbox,
  onDarkRoom,
}: {
  session: SessionLike
  notifier?: Notifier
  inbox?: Inbox
  onDarkRoom?: (dark: boolean) => void
}) {
  const { color, space, font } = useTheme()
  const [status, setStatus] = useState<Status | null>(null)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  const [adult, setAdult] = useState(false)
  const [tab, setTab] = useState<Tab>('talk')
  const [onboarded, setOnboarded] = useState<boolean | null>(null)
  const [arrivals, setArrivals] = useState(0)
  const [incoming, setIncoming] = useState<Incoming | null>(null)
  const [byTap, setByTap] = useState(false)
  const [talkRun, setTalkRun] = useState(0)

  const openTalk = useCallback(() => {
    setByTap(true)
    setTalkRun((n) => n + 1)
    setTab('talk')
  }, [])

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

  // Once signed in as an adult: has the onboarding interview been done (on any device)?
  useEffect(() => {
    if (view !== 'today') {
      setOnboarded(null)
      return
    }
    session
      .interview()
      .then((interview) => setOnboarded(interview.done))
      // Sakha could not be asked (no connection): Today opens, so what is typed can be kept.
      // Someone who has not done the interview is asked at the next start instead.
      .catch(() => {
        setTab('today')
        setOnboarded(true)
      })
  }, [view, session])

  // The API refused the stored sign-in while a screen was open: back to signing in, where
  // the tabs used to stay up over an error line (report 29, C2).
  useEffect(() => {
    session.onSignedOut = () => {
      setStatus({ signedIn: false, adult: false })
      setNote('Signed out. Sign in again.')
    }
    return () => {
      session.onSignedOut = null
    }
  }, [session])

  useEffect(() => inbox?.listen(() => setArrivals((n) => n + 1)), [inbox])

  // A share, a tile tap, a shortcut, or the assistant gesture waits until the app can take it.
  const ready = view === 'today' && onboarded === true
  useEffect(() => {
    onDarkRoom?.(ready && tab === 'talk')
  }, [ready, tab, onDarkRoom])

  // biome-ignore lint/correctness/useExhaustiveDependencies: each arrival is a reason to look
  useEffect(() => {
    if (!ready) return
    const next = inbox?.take()
    if (next) {
      if ('listen' in next) {
        openTalk()
      } else {
        setIncoming(next)
        setTab('today')
      }
    }
  }, [ready, inbox, arrivals, openTalk])

  if (view === 'today' && onboarded === false) {
    return (
      <Onboarding
        session={session}
        onDone={() => {
          setTab('today')
          setOnboarded(true)
        }}
      />
    )
  }

  if (view === 'today' && onboarded) {
    const isNight = tab === 'talk'
    const destinations = [
      { key: 'today', label: 'Today' },
      { key: 'talk', label: 'Talk' },
      { key: 'chat', label: 'Chat' },
      { key: 'knowledge', label: 'Knowledge' },
    ] as const

    return (
      <View style={{ flex: 1, backgroundColor: isNight ? colors.dark.bg : color.bg }}>
        <View
          style={{
            flexDirection: 'row',
            alignItems: 'center',
            justifyContent: 'space-between',
            paddingHorizontal: space.lg,
            paddingTop: space.md,
            paddingBottom: space.sm,
            backgroundColor: isNight ? colors.dark.bg : color.bg,
            borderBottomWidth: 1,
            borderBottomColor: isNight ? colors.dark.border : color.border,
          }}
        >
          <Text
            style={{
              color: isNight ? colors.dark.text : color.text,
              fontSize: font.size.xl,
              fontWeight: '700',
            }}
          >
            Sakha
          </Text>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Settings"
            onPress={() => setTab('settings')}
            style={{
              width: 36,
              height: 36,
              borderRadius: 18,
              alignItems: 'center',
              justifyContent: 'center',
              backgroundColor: isNight ? colors.dark.surfaceMuted : color.surfaceMuted,
            }}
          >
            <Text
              style={{
                color: isNight ? colors.dark.text : color.text,
                fontSize: font.size.sm,
                fontWeight: '600',
              }}
            >
              ⚙
            </Text>
          </Pressable>
        </View>

        <View style={{ flex: 1 }}>
          {tab === 'talk' ? (
            <VoiceHome
              key={String(talkRun)}
              session={session}
              listenAtOnce={byTap}
              onOpen={(nextTab) => {
                if (nextTab === 'talk') openTalk()
                else setTab(nextTab)
              }}
            />
          ) : tab === 'today' ? (
            <Today
              session={session}
              notifier={notifier}
              incoming={incoming}
              onIncomingTaken={() => setIncoming(null)}
              onOpen={(nextTab) => setTab(nextTab)}
              onSignOut={() =>
                void run(async () => {
                  await notifier?.clear()
                  return session.signOut()
                })
              }
            />
          ) : tab === 'chat' ? (
            <Chat session={session} />
          ) : tab === 'knowledge' ? (
            <Memory
              session={session}
              onDeleteAccount={async () => {
                const gone = await session.deleteAccount()
                await notifier?.clear()
                setTab('today')
                setStatus(gone)
                setNote(DELETED)
              }}
            />
          ) : (
            <Settings session={session} notifier={notifier} />
          )}
        </View>

        <View
          accessibilityRole="tablist"
          style={{
            flexDirection: 'row',
            alignItems: 'center',
            borderTopColor: isNight ? colors.dark.border : color.border,
            borderTopWidth: 1,
            backgroundColor: isNight ? colors.dark.bg : color.bg,
            paddingBottom: space.xs,
          }}
        >
          {destinations.map((d) => {
            const selected = tab === d.key
            const isTalk = d.key === 'talk'
            return (
              <Pressable
                key={d.key}
                accessibilityRole="tab"
                accessibilityLabel={d.label}
                accessibilityState={{ selected }}
                onPress={() => (isTalk ? openTalk() : setTab(d.key))}
                style={{
                  flex: 1,
                  alignItems: 'center',
                  justifyContent: 'center',
                  paddingVertical: space.sm,
                  minHeight: 48,
                }}
              >
                {isTalk ? (
                  <View
                    style={{
                      width: 56,
                      height: 32,
                      borderRadius: radius.pill,
                      backgroundColor: colors.dark.accentFill,
                      alignItems: 'center',
                      justifyContent: 'center',
                    }}
                  >
                    <Text
                      style={{
                        color: colors.dark.accentText,
                        fontSize: font.size.sm,
                        fontWeight: '700',
                      }}
                    >
                      Talk
                    </Text>
                  </View>
                ) : (
                  <Text
                    style={{
                      color: selected
                        ? isNight
                          ? colors.dark.accent
                          : color.accent
                        : isNight
                          ? colors.dark.textMuted
                          : color.textMuted,
                      fontSize: font.size.md,
                      fontWeight: selected ? '700' : '400',
                    }}
                  >
                    {d.label}
                  </Text>
                )}
              </Pressable>
            )
          })}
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
