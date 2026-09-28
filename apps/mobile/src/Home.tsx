import { useCallback, useEffect, useState } from 'react'
import { Pressable, StyleSheet, Switch, Text, TextInput, View } from 'react-native'
import type { Session, Status } from './session'
import { useTheme } from './theme'

export type SessionLike = Pick<
  Session,
  'restore' | 'signIn' | 'confirmAdult' | 'capture' | 'signOut'
>

type View_ = 'loading' | 'sign-in' | 'adult' | 'capture'

export function viewFor(status: Status | null): View_ {
  if (status === null) return 'loading'
  if (!status.signedIn) return 'sign-in'
  return status.adult ? 'capture' : 'adult'
}

function Button({
  label,
  onPress,
  disabled = false,
  quiet = false,
}: {
  label: string
  onPress: () => void
  disabled?: boolean
  quiet?: boolean
}) {
  const { color, radius, space, font } = useTheme()
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled }}
      disabled={disabled}
      onPress={onPress}
      style={{
        backgroundColor: quiet ? 'transparent' : color.accent,
        borderRadius: radius.md,
        paddingVertical: space.md,
        paddingHorizontal: space.lg,
        opacity: disabled ? 0.5 : 1,
        alignItems: 'center',
      }}
    >
      <Text
        style={{
          color: quiet ? color.accent : color.accentText,
          fontSize: font.size.md,
          fontWeight: '600',
        }}
      >
        {label}
      </Text>
    </Pressable>
  )
}

/** Sign in once, confirm 18+, then capture: say anything, Sakha sorts it. */
export function Home({ session }: { session: SessionLike }) {
  const { color, space, font, radius } = useTheme()
  const [status, setStatus] = useState<Status | null>(null)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  const [adult, setAdult] = useState(false)
  const [text, setText] = useState('')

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

  const send = async () => {
    const value = text.trim()
    if (!value || busy) return
    setBusy(true)
    setNote('')
    try {
      const dump = await session.capture(value)
      setText('')
      setNote(dump.message)
    } catch (e) {
      // The words stay in the box so they can be sent again.
      setNote(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  const view = viewFor(status)
  const styles = StyleSheet.create({
    screen: { flex: 1, backgroundColor: color.bg, padding: space.xl, gap: space.lg },
    title: { color: color.text, fontSize: font.size.xl, fontWeight: '700' },
    body: { color: color.text, fontSize: font.size.md },
    muted: { color: color.textMuted, fontSize: font.size.sm },
    input: {
      minHeight: 120,
      borderWidth: 1,
      borderColor: color.border,
      borderRadius: radius.md,
      backgroundColor: color.surface,
      color: color.text,
      padding: space.md,
      fontSize: font.size.md,
      textAlignVertical: 'top',
    },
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
      {view === 'capture' ? (
        <>
          <TextInput
            accessibilityLabel="Capture"
            multiline
            placeholder="Dump anything: tasks, promises, ideas..."
            placeholderTextColor={color.textMuted}
            style={styles.input}
            value={text}
            onChangeText={setText}
          />
          <Button
            label={busy ? 'Saving' : 'Send'}
            disabled={busy || !text.trim()}
            onPress={() => void send()}
          />
          <Button quiet label="Sign out" onPress={() => void run(() => session.signOut())} />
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
