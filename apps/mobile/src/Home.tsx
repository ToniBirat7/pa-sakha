import { lookAgainIn } from '@pa-sakha/ts-core'
import { useCallback, useEffect, useState } from 'react'
import { AppState, ScrollView, StyleSheet, Switch, Text, View } from 'react-native'
import { Backdrop } from './Backdrop'
import { Chat, type ChatSession } from './Chat'
import { Connections, type ConnectionsSession } from './Connections'
import { Button } from './components'
import { Documents, type DocumentsSession } from './Documents'
import { Drawer, type NavDestination } from './Drawer'
import type { Incoming } from './incoming'
import { Memory, type MemorySession } from './Memory'
import type { Notifier } from './notifier'
import { Onboarding, type OnboardingSession } from './Onboarding'
import { devicePlatform } from './platform'
import { Readers } from './Readers'
import { Settings, type SettingsSession } from './Settings'
import type { Session, Status } from './session'
import { Today, type TodaySession } from './Today'
import { useTheme } from './theme'
import type { VoiceSession } from './voice/types'

export type SessionLike = TodaySession &
  ChatSession &
  MemorySession &
  DocumentsSession &
  ConnectionsSession &
  OnboardingSession &
  SettingsSession &
  VoiceSession &
  Pick<
    Session,
    | 'restore'
    | 'signIn'
    | 'confirmAdult'
    | 'signOut'
    | 'deleteAccount'
    | 'onSignedOut'
    | 'legalUrl'
    | 'sendKept'
  >

/** Text shared to Sakha or a tap on the quick settings tile (src/incoming.ts). */
export type Inbox = {
  take: () => Incoming | null
  listen: (onArrival: () => void) => () => void
}

const DELETED = 'Your account and everything Sakha knew about you are deleted.'

type Step = 'loading' | 'sign-in' | 'adult' | 'main'

export function viewFor(status: Status | null): Step {
  if (status === null) return 'loading'
  if (!status.signedIn) return 'sign-in'
  return status.adult ? 'main' : 'adult'
}

/** The chat is home (Report 39, A29). */
export function Home({
  session,
  notifier,
  inbox,
  onDarkRoom,
  initialScreen = 'chat',
}: {
  session: SessionLike
  notifier?: Notifier
  inbox?: Inbox
  onDarkRoom?: (dark: boolean) => void
  initialScreen?: NavDestination
}) {
  const { color, space, font } = useTheme()
  const [status, setStatus] = useState<Status | null>(null)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  const [adult, setAdult] = useState(false)
  const [notice, setNotice] = useState(false)
  const [screen, setScreen] = useState<NavDestination>(initialScreen)
  const [knowledgeQuery, setKnowledgeQuery] = useState('')
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [onboarded, setOnboarded] = useState<boolean | null>(null)
  const [arrivals, setArrivals] = useState(0)
  const [incoming, setIncoming] = useState<Incoming | null>(null)
  const [initialLive, setInitialLive] = useState(false)
  // Opened by the app's start, Live waits for a tap; asked for (the assistant gesture), it listens.
  const [liveAsked, setLiveAsked] = useState(false)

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

  // Voice mode is how the app opens, not how every return to the chat looks.
  useEffect(() => {
    if (screen !== 'chat') setInitialLive(false)
  }, [screen])

  // Voice mode when the app opens, unless the person turned it off in Settings (A-93); it
  // waits for a tap before it listens (report 39 section 3.4).
  useEffect(() => {
    if (view === 'main') {
      devicePlatform.vault
        .get('open_in_live')
        .then((val) => {
          if (val !== 'false') {
            setLiveAsked(false)
            setInitialLive(true)
          }
        })
        .catch(() => {})
    }
  }, [view])

  // Once signed in as an adult: has the onboarding interview been done?
  useEffect(() => {
    if (view !== 'main') {
      setOnboarded(null)
      return
    }
    session
      .interview()
      .then((interview) => setOnboarded(interview.done))
      .catch(() => {
        setScreen('chat')
        setOnboarded(true)
      })
  }, [view, session])

  // The API refused stored sign-in while a screen was open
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

  // What was written while Sakha was out of reach is sent from whatever screen is open: on
  // launch, whenever the app comes back in front, and now and then while any of it waits,
  // never giving up while the app is open.
  useEffect(() => {
    if (view !== 'main') return
    let looks = 0
    let timer: ReturnType<typeof setTimeout> | undefined
    let stopped = false
    const send = () => {
      clearTimeout(timer)
      session
        .sendKept()
        .then((waiting) => {
          if (stopped || waiting === 0) {
            looks = 0
            return
          }
          timer = setTimeout(send, lookAgainIn(looks))
          looks += 1
        })
        .catch(() => {})
    }
    send()
    const sub = AppState.addEventListener('change', (state) => {
      if (state === 'active') send()
    })
    return () => {
      stopped = true
      clearTimeout(timer)
      sub.remove()
    }
  }, [view, session])

  const ready = view === 'main' && onboarded === true
  useEffect(() => {
    onDarkRoom?.(false)
  }, [onDarkRoom])

  // A share, a tile tap, a shortcut, or the assistant gesture waits until the app can take it.
  // biome-ignore lint/correctness/useExhaustiveDependencies: each arrival is a reason to look
  useEffect(() => {
    if (!ready) return
    const next = inbox?.take()
    if (next) {
      if ('listen' in next) {
        setLiveAsked(true)
        setInitialLive(true)
        setScreen('chat')
      } else {
        setIncoming(next)
        setScreen('today')
      }
    }
  }, [ready, inbox, arrivals])

  if (view === 'main' && onboarded === false) {
    return (
      <Onboarding
        session={session}
        onDone={() => {
          setScreen('today')
          setOnboarded(true)
        }}
      />
    )
  }

  if (view === 'main' && onboarded) {
    return (
      <View style={{ flex: 1, backgroundColor: color.bg }}>
        <Backdrop />
        {screen === 'chat' ? (
          <Chat
            session={session}
            initialLive={initialLive}
            liveWaitsForTap={!liveAsked}
            onOpenMenu={() => setDrawerOpen(true)}
            onOpenToday={() => setScreen('today')}
          />
        ) : screen === 'today' ? (
          <Today
            session={session}
            notifier={notifier}
            incoming={incoming}
            onIncomingTaken={() => setIncoming(null)}
            onOpen={(dest) => setScreen(dest === 'knowledge' ? 'knowledge' : 'chat')}
            onBack={() => setScreen('chat')}
            onSignOut={() =>
              void run(async () => {
                await notifier?.clear()
                return session.signOut()
              })
            }
          />
        ) : screen === 'knowledge' ? (
          <Memory
            session={session}
            onBack={() => setScreen('chat')}
            query={knowledgeQuery}
            onClearQuery={() => setKnowledgeQuery('')}
          />
        ) : screen === 'documents' ? (
          <Documents session={session} onBack={() => setScreen('chat')} />
        ) : screen === 'connections' ? (
          <Connections session={session} onBack={() => setScreen('chat')} />
        ) : (
          <Settings
            session={session}
            notifier={notifier}
            onBack={() => setScreen('chat')}
            onSignOut={() =>
              void run(async () => {
                await notifier?.clear()
                return session.signOut()
              })
            }
            onDeleteAccount={async () => {
              const gone = await session.deleteAccount()
              await notifier?.clear()
              setScreen('chat')
              setStatus(gone)
              setNote(DELETED)
            }}
          />
        )}

        {/* 3.5 The Drawer */}
        <Drawer
          visible={drawerOpen}
          current={screen}
          onClose={() => setDrawerOpen(false)}
          onSelect={(destination, query) => {
            setKnowledgeQuery(destination === 'knowledge' ? (query ?? '') : '')
            setScreen(destination)
          }}
        />
      </View>
    )
  }

  const styles = StyleSheet.create({
    screen: {
      flex: 1,
      backgroundColor: color.bg,
      padding: space.xl,
      justifyContent: 'space-between',
    },
    center: {
      flexGrow: 1,
      justifyContent: 'center',
      alignItems: 'center',
      gap: space.md,
      paddingHorizontal: space.lg,
    },
    title: {
      color: color.text,
      fontSize: font.size.display,
      fontWeight: '700',
      textAlign: 'center',
    },
    body: {
      color: color.text,
      fontSize: font.size.md,
      lineHeight: font.size.md * font.lineHeight,
      textAlign: 'center',
    },
    muted: { color: color.textMuted, fontSize: font.size.sm, textAlign: 'center' },
    row: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: space.md,
      justifyContent: 'center',
    },
    agree: { color: color.text, fontSize: font.size.lg, fontWeight: '500', flexShrink: 1 },
    bottom: {
      gap: space.md,
      paddingBottom: space.lg,
    },
  })

  // 3.7 Sign in: welcome screen in ChatGPT's shape (name and tagline at centre, sign-in button bottom)
  return (
    <View style={styles.screen}>
      <ScrollView
        style={{ flex: 1 }}
        contentContainerStyle={styles.center}
        keyboardShouldPersistTaps="handled"
      >
        <Text accessibilityRole="header" style={styles.title}>
          Sakha
        </Text>
        {view === 'loading' ? <Text style={styles.muted}>Opening</Text> : null}
        {view === 'sign-in' ? (
          <Text style={styles.body}>
            Sign in once. After that, anything on your mind is one tap away.
          </Text>
        ) : null}
        {view === 'adult' ? (
          <>
            {/* Told before anything is collected, and accepted with the 18+ (ADR 0039). */}
            <View style={{ alignSelf: 'stretch' }}>
              <Readers pageUrl={(name) => session.legalUrl(name)} />
            </View>
            <View style={styles.row}>
              <Switch
                accessibilityLabel="I am 18 or older"
                value={adult}
                onValueChange={setAdult}
              />
              <Text style={styles.agree}>I am 18 or older</Text>
            </View>
            <View style={styles.row}>
              <Switch
                accessibilityLabel="I have read who reads what I tell Sakha, and I agree"
                value={notice}
                onValueChange={setNotice}
              />
              <Text style={styles.agree}>I have read who reads what I tell Sakha, and I agree</Text>
            </View>
          </>
        ) : null}
      </ScrollView>

      <View style={styles.bottom}>
        {view === 'sign-in' ? (
          <Button
            label={busy ? 'Waiting for the browser' : 'Sign in'}
            disabled={busy}
            onPress={() => void run(() => session.signIn())}
          />
        ) : null}
        {view === 'adult' ? (
          <Button
            label="Continue"
            disabled={!adult || !notice || busy}
            onPress={() => void run(() => session.confirmAdult())}
          />
        ) : null}
        {note ? (
          <Text accessibilityLiveRegion="polite" style={styles.body}>
            {note}
          </Text>
        ) : null}
      </View>
    </View>
  )
}
