import type { Schemas } from '@pa-sakha/ts-core'
import { useCallback, useEffect, useRef, useState } from 'react'
import { AppState, Pressable, ScrollView, Text, View } from 'react-native'
import { Button, Card } from './components'
import type { Session } from './session'
import { useTheme } from './theme'

export type ConnectionsSession = Pick<
  Session,
  'calendarStatus' | 'connectCalendar' | 'disconnectCalendar'
>

const message = (e: unknown) => (e instanceof Error ? e.message : String(e))
const when = (at: string) =>
  new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(
    new Date(at),
  )

export function Connections({
  session,
  onBack,
}: {
  session: ConnectionsSession
  onBack: () => void
}) {
  const { color, font, radius, space } = useTheme()
  const [calendar, setCalendar] = useState<Schemas['ConnectorOut'] | null>(null)
  const [loaded, setLoaded] = useState(false)
  const [busy, setBusy] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const [error, setError] = useState('')
  const request = useRef(0)

  const load = useCallback(async () => {
    const current = ++request.current
    try {
      const found = await session.calendarStatus()
      if (current !== request.current) return
      setCalendar(found)
      setError('')
    } catch (e) {
      if (current === request.current) setError(message(e))
    } finally {
      if (current === request.current) setLoaded(true)
    }
  }, [session])

  useEffect(() => {
    void load()
    const sub = AppState.addEventListener('change', (state) => {
      if (state === 'active') void load()
    })
    return () => {
      request.current++
      sub.remove()
    }
  }, [load])

  const connect = async () => {
    setBusy(true)
    setError('')
    try {
      await session.connectCalendar()
      await load()
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }

  const disconnect = async () => {
    if (!confirm) {
      setConfirm(true)
      return
    }
    setConfirm(false)
    setBusy(true)
    setError('')
    request.current++
    try {
      await session.disconnectCalendar()
      setCalendar((found) =>
        found ? { ...found, status: 'not_connected', synced_at: null } : null,
      )
      await load()
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <View style={{ flex: 1, backgroundColor: color.bg }}>
      <View
        style={{
          flexDirection: 'row',
          alignItems: 'center',
          paddingHorizontal: space.lg,
          paddingTop: space.md,
          paddingBottom: space.sm,
          borderBottomWidth: 1,
          borderBottomColor: color.border,
          gap: space.md,
        }}
      >
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Back to chat"
          onPress={onBack}
          style={{
            width: 36,
            height: 36,
            borderRadius: radius.md,
            alignItems: 'center',
            justifyContent: 'center',
            backgroundColor: color.surfaceMuted,
          }}
        >
          <Text style={{ color: color.text, fontSize: font.size.lg, fontWeight: '700' }}>←</Text>
        </Pressable>
        <Text style={{ color: color.text, fontSize: font.size.xl, fontWeight: '700' }}>
          Connections
        </Text>
      </View>
      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ padding: space.xl, gap: space.lg }}>
        <Card title="Google Calendar">
          <Text style={{ color: color.text, fontSize: font.size.md }}>
            Google Calendar{' '}
            {calendar?.status === 'connected'
              ? 'connected'
              : calendar?.status === 'broken'
                ? 'needs reconnecting'
                : loaded
                  ? 'not connected'
                  : 'loading'}
          </Text>
          <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
            {calendar?.synced_at
              ? `Last updated ${when(calendar.synced_at)}.`
              : 'Sakha reads your events to plan around them. It never changes your calendar.'}
          </Text>
          {calendar?.status === 'connected' ? (
            <Button
              variant="secondary"
              label={confirm ? 'Tap again to disconnect' : 'Disconnect Google Calendar'}
              disabled={busy}
              onPress={() => void disconnect()}
            />
          ) : loaded ? (
            <Button
              variant="secondary"
              label={
                calendar?.status === 'broken'
                  ? 'Reconnect Google Calendar'
                  : 'Connect Google Calendar'
              }
              disabled={busy}
              onPress={() => void connect()}
            />
          ) : null}
          {error ? (
            <Text accessibilityRole="alert" style={{ color: color.danger, fontSize: font.size.md }}>
              {error}
            </Text>
          ) : null}
        </Card>
      </ScrollView>
    </View>
  )
}
