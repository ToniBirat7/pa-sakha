import type { Schemas } from '@pa-sakha/ts-core'
import { DateTimePickerAndroid } from '@react-native-community/datetimepicker'
import { useCallback, useEffect, useRef, useState } from 'react'
import { AppState, Pressable, ScrollView, Switch, Text, View } from 'react-native'
import { Button, Card } from './components'
import type { Notifier } from './notifier'
import { devicePlatform } from './platform'
import type { Session } from './session'
import { useTheme } from './theme'

export type SettingsSession = Pick<
  Session,
  | 'settings'
  | 'saveSettings'
  | 'today'
  | 'calendarStatus'
  | 'connectCalendar'
  | 'disconnectCalendar'
>

type Prefs = Schemas['SettingsIn']
type TimeKey = 'morning_at' | 'evening_at' | 'quiet_start' | 'quiet_end'

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const DEFAULTS = {
  morning_at: '07:30:00',
  evening_at: '21:00:00',
  weekly_day: 6,
  rituals_on: true,
  quiet_start: '22:00:00',
  quiet_end: '07:00:00',
  nudge_budget: 3,
}
const pad = (n: number) => String(n).padStart(2, '0')
const message = (e: unknown) => (e instanceof Error ? e.message : String(e))
const when = (at: string) =>
  new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(
    new Date(at),
  )

function CalendarCard({ session }: { session: SettingsSession }) {
  const { color, font } = useTheme()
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
    <Card title="Calendar">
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
            calendar?.status === 'broken' ? 'Reconnect Google Calendar' : 'Connect Google Calendar'
          }
          disabled={busy}
          onPress={() => void connect()}
        />
      ) : null}
      <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
        When Google is done, come back to Sakha.
      </Text>
      {error ? (
        <Text accessibilityRole="alert" style={{ color: color.danger, fontSize: font.size.md }}>
          {error}
        </Text>
      ) : null}
    </Card>
  )
}

function TimeField({
  label,
  value,
  disabled,
  onChange,
}: {
  label: string
  value: string
  disabled: boolean
  onChange: (value: string) => void
}) {
  const { color, font, space } = useTheme()
  const shown = value.slice(0, 5)
  const open = () => {
    const [hour = 0, minute = 0] = value.split(':').map(Number)
    DateTimePickerAndroid.open({
      mode: 'time',
      is24Hour: true,
      value: new Date(2026, 0, 1, hour, minute),
      onValueChange: (_event, date) => {
        onChange(`${pad(date.getHours())}:${pad(date.getMinutes())}`)
      },
    })
  }
  return (
    <View style={{ gap: space.xs }}>
      <Text style={{ color: color.text, fontSize: font.size.md }}>{label}</Text>
      <Button
        variant="secondary"
        label={shown}
        accessibilityLabel={`${label} ${shown}`}
        disabled={disabled}
        onPress={open}
      />
    </View>
  )
}

export function Settings({
  session,
  notifier,
}: {
  session: SettingsSession
  notifier?: Notifier | undefined
}) {
  const { color, font, radius, space } = useTheme()
  const [phoneZone] = useState(() => devicePlatform.timezone())
  const [loaded, setLoaded] = useState<Prefs | null>(null)
  const [changes, setChanges] = useState<Partial<Prefs>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const prefs: Prefs = { timezone: phoneZone, ...DEFAULTS, ...loaded, ...changes }

  useEffect(() => {
    let current = true
    session
      .settings()
      .then((settings) => {
        if (!current) return
        if (settings) setLoaded(settings)
        else setError('Settings are not available yet.')
      })
      .catch((e: unknown) => {
        if (current) setError(message(e))
      })
    return () => {
      current = false
    }
  }, [session])

  const set = (change: Partial<Prefs>) => {
    setChanges((now) => ({ ...now, ...change }))
    setError('')
    setNotice('')
  }

  const save = async () => {
    if (!loaded || busy) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const saved = await session.saveSettings(prefs)
      setLoaded(saved)
      setChanges({})
      try {
        if (notifier) await notifier.sync(saved, (await session.today()).items)
        setNotice('Saved.')
      } catch {
        setNotice('Saved. Phone reminders could not be updated.')
      }
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <ScrollView
      style={{ flex: 1, backgroundColor: color.bg }}
      contentContainerStyle={{ padding: space.xl, gap: space.lg }}
    >
      <Text accessibilityRole="header" style={{ color: color.text, fontSize: font.size.xl }}>
        Settings
      </Text>
      {!loaded && !error ? <Text style={{ color: color.textMuted }}>Loading settings</Text> : null}
      {error ? (
        <Text accessibilityRole="alert" style={{ color: color.danger, fontSize: font.size.md }}>
          {error}
        </Text>
      ) : null}
      {notice ? (
        <Text
          accessibilityLiveRegion="polite"
          style={{ color: color.success, fontSize: font.size.md }}
        >
          {notice}
        </Text>
      ) : null}
      <CalendarCard session={session} />
      <Card title="Rituals">
        <View style={{ flexDirection: 'row', alignItems: 'center', minHeight: 44, gap: space.md }}>
          <Switch
            accessibilityLabel="Rituals on"
            style={{ minHeight: 44 }}
            value={prefs.rituals_on}
            disabled={busy}
            onValueChange={(rituals_on) => set({ rituals_on })}
          />
          <Text style={{ flex: 1, color: color.text, fontSize: font.size.md }}>
            Morning plan, evening check-in and weekly review
          </Text>
        </View>
        {(
          [
            ['morning_at', 'Morning plan'],
            ['evening_at', 'Evening check-in'],
            ['quiet_start', 'Quiet from'],
            ['quiet_end', 'Quiet until'],
          ] as const satisfies readonly (readonly [TimeKey, string])[]
        ).map(([key, label]) => (
          <TimeField
            key={key}
            label={label}
            value={prefs[key] ?? DEFAULTS[key]}
            disabled={busy}
            onChange={(value) => set({ [key]: value })}
          />
        ))}
        <Text style={{ color: color.text, fontSize: font.size.md }}>Weekly review</Text>
        <View
          accessibilityRole="radiogroup"
          accessibilityLabel="Weekly review day"
          style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.xs }}
        >
          {DAYS.map((day, index) => {
            const selected = (prefs.weekly_day ?? DEFAULTS.weekly_day) === index
            return (
              <Pressable
                key={day}
                accessibilityRole="radio"
                accessibilityLabel={day}
                accessibilityState={{ checked: selected, disabled: busy }}
                disabled={busy}
                onPress={() => set({ weekly_day: index })}
                style={{
                  minHeight: 44,
                  justifyContent: 'center',
                  paddingHorizontal: space.md,
                  borderRadius: radius.pill,
                  borderWidth: 1,
                  borderColor: selected ? color.accent : color.border,
                  backgroundColor: selected ? color.accentSoft : 'transparent',
                }}
              >
                <Text
                  style={{ color: selected ? color.accent : color.text, fontSize: font.size.md }}
                >
                  {day}
                </Text>
              </Pressable>
            )
          })}
        </View>
        <Text style={{ color: color.text, fontSize: font.size.md }}>Nudges a day</Text>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.md }}>
          <Button
            variant="secondary"
            label="Fewer"
            accessibilityLabel="Fewer nudges"
            disabled={busy || (prefs.nudge_budget ?? 3) <= 0}
            onPress={() => set({ nudge_budget: (prefs.nudge_budget ?? 3) - 1 })}
          />
          <Text
            accessibilityLabel={`${prefs.nudge_budget} nudges a day`}
            style={{ color: color.text, fontSize: font.size.md }}
          >
            {prefs.nudge_budget}
          </Text>
          <Button
            variant="secondary"
            label="More"
            accessibilityLabel="More nudges"
            disabled={busy || (prefs.nudge_budget ?? 3) >= 10}
            onPress={() => set({ nudge_budget: (prefs.nudge_budget ?? 3) + 1 })}
          />
        </View>
        <Text style={{ color: color.text, fontSize: font.size.md }}>Time zone</Text>
        <Text style={{ color: color.textMuted, fontSize: font.size.md }}>{prefs.timezone}</Text>
        <Button
          variant="secondary"
          label="Use phone time zone"
          disabled={busy}
          onPress={() => set({ timezone: devicePlatform.timezone() })}
        />
        <Button label="Save" disabled={!loaded || busy} onPress={() => void save()} />
      </Card>
    </ScrollView>
  )
}
