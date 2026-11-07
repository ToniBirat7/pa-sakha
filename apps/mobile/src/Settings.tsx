import {
  keptTurns,
  readLine,
  reportLine,
  reportReadLine,
  rotationLine,
  type Schemas,
  securityEmpty,
  sharingIntro,
  TEAM_NOTE_MAX,
  teamIntro,
  teamNotWatched,
  teamRefused,
  teamSent,
  trustWhen,
} from '@pa-sakha/ts-core'
import { type PaletteName, paletteLabels } from '@pa-sakha/ui/tokens'
import { DateTimePickerAndroid } from '@react-native-community/datetimepicker'
import { useCallback, useEffect, useRef, useState } from 'react'
import { AppState, Pressable, ScrollView, Switch, Text, TextInput, View } from 'react-native'
import { Button, Card } from './components'
import type { Notifier } from './notifier'
import { devicePlatform } from './platform'
import { Readers } from './Readers'
import { ScreenHeader } from './ScreenHeader'
import { BARGE_KEY, LIVE_KEY, type Session, TALK_KEY } from './session'
import { useTheme } from './theme'

export type SettingsSession = Pick<
  Session,
  | 'settings'
  | 'saveSettings'
  | 'today'
  | 'calendarStatus'
  | 'connectCalendar'
  | 'disconnectCalendar'
  | 'securityLog'
  | 'debugSharing'
  | 'shareForDebugging'
  | 'stopDebugSharing'
  | 'withdrawReplyReport'
  | 'tellTheTeam'
  | 'legalUrl'
> & {
  shareDownload?: (path: string, name: string, mime: string) => Promise<void>
}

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
const LIST_PAGE = 20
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

/** What keeps reminders on time (report 41 steps 1 and 2): Android's alarms and reminders
 * access, and the phone's battery limits, which on Oppo phones stop apps in the background.
 * Read again whenever the person comes back from Android's settings. */
function OnTimeCard({ notifier, resync }: { notifier: Notifier; resync: () => Promise<void> }) {
  const { color, font } = useTheme()
  const read = notifier.onTime
  const [state, setState] = useState(() => read?.() ?? null)
  const exact = useRef(state?.exact)

  useEffect(() => {
    if (!read) return
    const sub = AppState.addEventListener('change', (app) => {
      if (app !== 'active') return
      const now = read()
      setState(now)
      // What was set while exact alarms were refused stays inexact until it is set again.
      if (now.exact && exact.current === false) void resync().catch(() => {})
      exact.current = now.exact
    })
    return () => sub.remove()
  }, [read, resync])

  if (!state) return null
  return (
    <Card title="Reminders on time">
      <Text style={{ color: color.text, fontSize: font.size.md }}>
        {state.exact
          ? 'Reminders ring on the minute.'
          : 'Reminders can ring up to an hour late. Allow alarms and reminders for Sakha so they ring on the minute.'}
      </Text>
      {!state.exact && notifier.askExact && (
        <Button label="Allow alarms and reminders" onPress={notifier.askExact} />
      )}
      <Text style={{ color: color.text, fontSize: font.size.md }}>
        {state.background
          ? 'Your phone lets Sakha run in the background.'
          : "Your phone may stop Sakha in the background, and a reminder then rings late or not at all. In Sakha's app settings, open Battery and allow background activity."}
      </Text>
      <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
        On an Oppo phone, also turn on Auto launch there, and lock Sakha in recent apps.
      </Text>
      {notifier.openSettings && (
        <Button
          variant="secondary"
          label="Open Sakha's app settings"
          onPress={() => void notifier.openSettings?.()}
        />
      )}
    </Card>
  )
}

function SecurityLogCard({ session }: { session: SettingsSession }) {
  const { color, font, space } = useTheme()
  const [log, setLog] = useState<Schemas['SecurityOut'] | null>(null)
  const [error, setError] = useState('')
  const [visible, setVisible] = useState(LIST_PAGE)

  useEffect(() => {
    let current = true
    session.securityLog().then(
      (found) => {
        if (current) setLog(found)
      },
      (e: unknown) => {
        if (current) setError(message(e))
      },
    )
    return () => {
      current = false
    }
  }, [session])

  return (
    <Card title="Security log">
      {log?.rotations.length ? (
        <View style={{ gap: space.sm }}>
          {log.rotations.slice(0, visible).map((rotation) => (
            <View key={rotation.at} style={{ gap: space.xs }}>
              <Text style={{ color: color.text, fontSize: font.size.md }}>
                {rotationLine(rotation)}
              </Text>
              <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
                {trustWhen(rotation.at)}
              </Text>
            </View>
          ))}
          {log.rotations.length > visible ? (
            <Button
              variant="secondary"
              label="Show more security events"
              onPress={() => setVisible((count) => count + LIST_PAGE)}
            />
          ) : null}
        </View>
      ) : (
        <Text style={{ color: color.textMuted, fontSize: font.size.md }}>{securityEmpty}</Text>
      )}
      {error ? (
        <Text accessibilityRole="alert" style={{ color: color.danger, fontSize: font.size.md }}>
          {error}
        </Text>
      ) : null}
    </Card>
  )
}

function DebugSharingCard({ session }: { session: SettingsSession }) {
  const { color, font, space } = useTheme()
  const [sharing, setSharing] = useState<Schemas['SharingOut'] | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [visible, setVisible] = useState(LIST_PAGE)

  useEffect(() => {
    let current = true
    session.debugSharing().then(
      (found) => {
        if (current) setSharing(found)
      },
      (e: unknown) => {
        if (current) setError(message(e))
      },
    )
    return () => {
      current = false
    }
  }, [session])

  const change = async (enable: boolean) => {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      setSharing(await (enable ? session.shareForDebugging() : session.stopDebugSharing()))
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }

  const withdraw = async (messageId: string) => {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      await session.withdrawReplyReport(messageId)
      setSharing(await session.debugSharing())
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card title="Debug sharing">
      <Text style={{ color: color.text, fontSize: font.size.md, fontWeight: '600' }}>
        Help fix a problem
      </Text>
      {sharing ? (
        <Button
          variant="secondary"
          label={sharing.sharing_until ? 'Stop sharing and delete' : 'Share for 7 days'}
          disabled={busy}
          onPress={() => void change(!sharing.sharing_until)}
        />
      ) : null}
      {sharing?.sharing_until ? (
        <Text accessibilityRole="text" style={{ color: color.text, fontSize: font.size.md }}>
          Sharing until {trustWhen(sharing.sharing_until)}. {keptTurns(sharing.captures)}
        </Text>
      ) : (
        <Text style={{ color: color.textMuted, fontSize: font.size.md }}>{sharingIntro}</Text>
      )}
      {sharing?.reads.length ? (
        <View style={{ gap: space.sm }}>
          {sharing.reads.slice(0, visible).map((read) => (
            <View key={read.at} style={{ gap: space.xs }}>
              <Text style={{ color: color.text, fontSize: font.size.md }}>{readLine(read)}</Text>
              <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
                {trustWhen(read.at)}
              </Text>
            </View>
          ))}
          {sharing.reads.length > visible ? (
            <Button
              variant="secondary"
              label="Show more access records"
              onPress={() => setVisible((count) => count + LIST_PAGE)}
            />
          ) : null}
        </View>
      ) : null}
      {sharing?.reports.length ? (
        <View style={{ gap: space.sm }}>
          <Text accessibilityRole="header" style={{ color: color.text, fontSize: font.size.lg }}>
            Your reports
          </Text>
          {sharing.reports.map((report) => (
            <View key={report.id} style={{ gap: space.xs }}>
              <Text style={{ color: color.text, fontSize: font.size.md }}>
                {reportLine(report)}
              </Text>
              <Button
                label="Withdraw"
                accessibilityLabel={`Withdraw ${reportLine(report)}`}
                variant="secondary"
                disabled={busy}
                onPress={() => void withdraw(report.message_id)}
              />
            </View>
          ))}
        </View>
      ) : null}
      {sharing?.report_reads.length ? (
        <View style={{ gap: space.sm }}>
          <Text accessibilityRole="header" style={{ color: color.text, fontSize: font.size.lg }}>
            Report reads
          </Text>
          {sharing.report_reads.map((read) => (
            <Text
              key={`${read.report_id}-${read.at}`}
              style={{ color: color.text, fontSize: font.size.md }}
            >
              {reportReadLine(read)}
            </Text>
          ))}
        </View>
      ) : null}
      {error ? (
        <Text accessibilityRole="alert" style={{ color: color.danger, fontSize: font.size.md }}>
          {error}
        </Text>
      ) : null}
    </Card>
  )
}

/** ADR 0039: a note for the people who make Sakha, sealed and read by hand; Sakha never
 * sees it. */
function TellTheTeamCard({ session }: { session: SettingsSession }) {
  const { color, font, radius, space } = useTheme()
  const [words, setWords] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState('')
  const [error, setError] = useState('')

  const send = async () => {
    if (busy || !words.trim()) return
    setBusy(true)
    setDone('')
    setError('')
    try {
      const status = await session.tellTheTeam(words)
      if (status === 204) {
        setWords('')
        setDone(teamSent)
      } else {
        setError(teamRefused(status))
      }
    } catch {
      setError(teamRefused(0))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card title="Tell the team">
      <Text style={{ color: color.textMuted, fontSize: font.size.md }}>{teamIntro}</Text>
      <TextInput
        accessibilityLabel="Your note for the team"
        multiline
        maxLength={TEAM_NOTE_MAX}
        value={words}
        onChangeText={(text) => {
          setWords(text)
          setDone('')
        }}
        placeholder="What happened?"
        placeholderTextColor={color.textMuted}
        style={{
          minHeight: 96,
          textAlignVertical: 'top',
          color: color.text,
          fontSize: font.size.md,
          borderWidth: 1,
          borderColor: color.border,
          borderRadius: radius.md,
          padding: space.md,
        }}
      />
      <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>{teamNotWatched}</Text>
      <Button
        label="Send to the team"
        disabled={busy || !words.trim()}
        onPress={() => void send()}
      />
      {done ? (
        <Text
          accessibilityLiveRegion="polite"
          style={{ color: color.success, fontSize: font.size.md }}
        >
          {done}
        </Text>
      ) : null}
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
  onSignOut,
  onDeleteAccount,
  onBack,
}: {
  session: SettingsSession
  notifier?: Notifier | undefined
  onSignOut?: () => void
  onDeleteAccount?: () => Promise<void>
  onBack?: () => void
}) {
  const {
    choice: themeChoice,
    chooseTheme,
    palette,
    choosePalette,
    color,
    font,
    radius,
    space,
  } = useTheme()
  const [phoneZone] = useState(() => devicePlatform.timezone())
  const [loaded, setLoaded] = useState<Prefs | null>(null)
  const [changes, setChanges] = useState<Partial<Prefs>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [confirmDelete, setConfirmDelete] = useState('')
  const [openInLive, setOpenInLive] = useState(false)
  const [streamVoice, setStreamVoice] = useState(true)
  const [talk, setTalk] = useState(true)
  const [bargeIn, setBargeIn] = useState(false)
  const [exporting, setExporting] = useState<'json' | 'markdown' | null>(null)
  const prefs: Prefs = { timezone: phoneZone, ...DEFAULTS, ...loaded, ...changes }

  useEffect(() => {
    void devicePlatform.vault.get('open_in_live').then((val) => {
      setOpenInLive(val !== 'false')
    })
    void devicePlatform.vault.get(LIVE_KEY).then((val) => setStreamVoice(val !== 'off'))
    void devicePlatform.vault.get(TALK_KEY).then((val) => setTalk(val !== 'off'))
    void devicePlatform.vault.get(BARGE_KEY).then((val) => setBargeIn(val === 'on'))
  }, [])

  // Talking over Sakha stops it (A-96), while it is tried on this phone's echo canceller.
  const toggleBargeIn = async (val: boolean) => {
    setBargeIn(val)
    try {
      if (val) await devicePlatform.vault.set(BARGE_KEY, 'on')
      else await devicePlatform.vault.remove(BARGE_KEY)
    } catch {
      setBargeIn(!val)
      setError('That setting could not be saved on this phone. Try again.')
    }
  }

  // Talk through the Live front (A-99): on unless this phone turns it off.
  const toggleTalk = async (val: boolean) => {
    setTalk(val)
    try {
      if (val) await devicePlatform.vault.remove(TALK_KEY)
      else await devicePlatform.vault.set(TALK_KEY, 'off')
    } catch {
      setTalk(!val)
      setError('That setting could not be saved on this phone. Try again.')
    }
  }

  // The live voice socket while it is tried (docs/architecture/live-voice.md): off unless set.
  const toggleStreamVoice = async (val: boolean) => {
    setStreamVoice(val)
    try {
      if (val) await devicePlatform.vault.remove(LIVE_KEY)
      else await devicePlatform.vault.set(LIVE_KEY, 'off')
    } catch {
      setStreamVoice(!val)
      setError('That setting could not be saved on this phone. Try again.')
    }
  }

  const toggleOpenInLive = async (val: boolean) => {
    setOpenInLive(val)
    try {
      if (val) {
        await devicePlatform.vault.remove('open_in_live')
      } else {
        await devicePlatform.vault.set('open_in_live', 'false')
      }
    } catch {
      setOpenInLive(!val)
      setError('That setting could not be saved on this phone. Try again.')
    }
  }

  const takeData = async (format: 'json' | 'markdown') => {
    if (exporting || !session.shareDownload) return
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

  const resync = useCallback(async () => {
    if (notifier) await notifier.sync(loaded, (await session.today()).items)
  }, [notifier, loaded, session])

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
    <View style={{ flex: 1 }}>
      <ScreenHeader title="Settings" onBack={onBack} />
      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ padding: space.xl, gap: space.lg }}>
        {!loaded && !error ? (
          <Text style={{ color: color.textMuted }}>Loading settings</Text>
        ) : null}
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
        {onSignOut ? (
          <Card title="Account">
            <Text style={{ color: color.text, fontSize: font.size.md }}>Signed in</Text>
            <Button variant="secondary" label="Sign out" onPress={onSignOut} />
          </Card>
        ) : null}
        <Card title="Voice">
          <View
            style={{ flexDirection: 'row', alignItems: 'center', minHeight: 44, gap: space.md }}
          >
            <Switch
              accessibilityLabel="Open in Live"
              style={{ minHeight: 44 }}
              value={openInLive}
              onValueChange={(val) => void toggleOpenInLive(val)}
            />
            <View style={{ flex: 1 }}>
              <Text style={{ color: color.text, fontSize: font.size.md, fontWeight: '500' }}>
                Open in Live
              </Text>
              <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
                Start in Live voice mode whenever the app opens
              </Text>
            </View>
          </View>
          <View
            style={{ flexDirection: 'row', alignItems: 'center', minHeight: 44, gap: space.md }}
          >
            <Switch
              accessibilityLabel="Talk hands-free"
              style={{ minHeight: 44 }}
              value={talk}
              onValueChange={(val) => void toggleTalk(val)}
            />
            <View style={{ flex: 1 }}>
              <Text style={{ color: color.text, fontSize: font.size.md, fontWeight: '500' }}>
                Talk hands-free
              </Text>
              <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
                Live is a conversation: Sakha answers when you stop talking, with nothing to send.
                It uses Google's Gemini Live, which may use what you say to improve its products
              </Text>
            </View>
          </View>
          <View
            style={{ flexDirection: 'row', alignItems: 'center', minHeight: 44, gap: space.md }}
          >
            <Switch
              accessibilityLabel="Send voice as you speak"
              style={{ minHeight: 44 }}
              value={streamVoice}
              onValueChange={(val) => void toggleStreamVoice(val)}
            />
            <View style={{ flex: 1 }}>
              <Text style={{ color: color.text, fontSize: font.size.md, fontWeight: '500' }}>
                Send voice as you speak
              </Text>
              <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
                Sakha hears you while you talk instead of after, so it answers sooner; off, it hears
                each thing you say once you stop
              </Text>
            </View>
          </View>
          <View
            style={{ flexDirection: 'row', alignItems: 'center', minHeight: 44, gap: space.md }}
          >
            <Switch
              accessibilityLabel="Interrupt by talking"
              style={{ minHeight: 44 }}
              value={bargeIn}
              onValueChange={(val) => void toggleBargeIn(val)}
            />
            <View style={{ flex: 1 }}>
              <Text style={{ color: color.text, fontSize: font.size.md, fontWeight: '500' }}>
                Interrupt by talking
              </Text>
              <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
                A trial: start talking while Sakha speaks and it stops to listen
              </Text>
            </View>
          </View>
        </Card>
        <CalendarCard session={session} />
        <Card title="Rituals">
          <View
            style={{ flexDirection: 'row', alignItems: 'center', minHeight: 44, gap: space.md }}
          >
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
        {notifier && <OnTimeCard notifier={notifier} resync={resync} />}
        <Card title="Appearance">
          <Text style={{ color: color.textMuted, fontSize: font.size.sm, marginBottom: space.xs }}>
            Palette
          </Text>
          <View
            accessibilityRole="radiogroup"
            accessibilityLabel="Palette"
            style={{ gap: space.xs, marginBottom: space.md }}
          >
            {(Object.keys(paletteLabels) as PaletteName[]).map((pName) => {
              const label = paletteLabels[pName]
              const selected = palette === pName
              return (
                <Pressable
                  key={pName}
                  accessibilityRole="radio"
                  accessibilityLabel={label}
                  accessibilityState={{ checked: selected }}
                  onPress={() => choosePalette(pName)}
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
                    {label}
                  </Text>
                </Pressable>
              )
            })}
          </View>
          <Text style={{ color: color.textMuted, fontSize: font.size.sm, marginBottom: space.xs }}>
            Theme
          </Text>
          <View accessibilityRole="radiogroup" accessibilityLabel="Theme" style={{ gap: space.xs }}>
            {(['system', 'light', 'dark'] as const).map((choice) => {
              const label =
                choice === 'system' ? 'Match my device' : choice === 'light' ? 'Light' : 'Dark'
              const selected = themeChoice === choice
              return (
                <Pressable
                  key={choice}
                  accessibilityRole="radio"
                  accessibilityLabel={label}
                  accessibilityState={{ checked: selected }}
                  onPress={() => chooseTheme(choice)}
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
                    {label}
                  </Text>
                </Pressable>
              )
            })}
          </View>
        </Card>
        <Readers pageUrl={(name) => session.legalUrl(name)} />
        <SecurityLogCard session={session} />
        <TellTheTeamCard session={session} />
        <DebugSharingCard session={session} />
        {session.shareDownload ? (
          <Card title="Export">
            <Text style={{ color: color.text, fontSize: font.size.md }}>
              Download everything Sakha holds about you.
            </Text>
            <View style={{ flexDirection: 'row', gap: space.sm }}>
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
        ) : null}
        {onDeleteAccount ? (
          <Card title="Delete account">
            <Text style={{ color: color.text, fontSize: font.size.md }}>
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
                color: color.text,
                fontSize: font.size.md,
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
      </ScrollView>
    </View>
  )
}
