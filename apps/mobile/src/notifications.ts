import type { Schemas } from '@pa-sakha/ts-core'

// Ritual and reminder notifications (#39), scheduled on the phone from the person's own
// settings: no push service sees them. The times mirror the server (pa_sakha_core.rituals):
// the morning plan at `morning_at` daily; at `evening_at` the evening check-in, or the weekly
// review on `weekly_day`; none while rituals are off. The phone stays silent in quiet hours
// (the ritual still appears in the app). Reminders the person asked for ignore quiet hours,
// as on the server.

type Settings = Schemas['SettingsIn']

/** The server's defaults (routes/rituals.py SettingsIn) for fields a response leaves out. */
const DEFAULTS = {
  morning_at: '07:30:00',
  evening_at: '21:00:00',
  weekly_day: 6,
  rituals_on: true,
  quiet_start: '22:00:00',
  quiet_end: '07:00:00',
}

type Rules = typeof DEFAULTS

const rules = (settings: Settings): Rules => ({
  morning_at: settings.morning_at ?? DEFAULTS.morning_at,
  evening_at: settings.evening_at ?? DEFAULTS.evening_at,
  weekly_day: settings.weekly_day ?? DEFAULTS.weekly_day,
  rituals_on: settings.rituals_on ?? DEFAULTS.rituals_on,
  quiet_start: settings.quiet_start ?? DEFAULTS.quiet_start,
  quiet_end: settings.quiet_end ?? DEFAULTS.quiet_end,
})
type Item = Schemas['ItemOut']

export type Trigger =
  | { type: 'daily'; hour: number; minute: number }
  | { type: 'weekly'; weekday: number; hour: number; minute: number }
  | { type: 'date'; date: Date }

export type Planned = {
  id: string
  title: string
  body: string
  trigger: Trigger
  data: { kind: 'ritual' | 'reminder'; itemId?: string }
}

/** Reminders further out than this are scheduled on a later app open. */
const REMINDER_HORIZON_DAYS = 14

const RITUAL_TEXT = {
  morning: 'Time for your morning plan.',
  evening: 'Time for your evening check-in.',
  weekly: 'Time for your weekly review.',
} as const

function clock(value: string): { hour: number; minute: number } {
  const [hour = 0, minute = 0] = value.split(':').map(Number)
  return { hour, minute }
}

const minutes = (t: { hour: number; minute: number }) => t.hour * 60 + t.minute

/** Same rule as `may_nudge`: a window that crosses midnight (22:00 to 07:00) wraps. */
export function inQuiet(settings: Rules, at: { hour: number; minute: number }): boolean {
  const start = minutes(clock(settings.quiet_start))
  const end = minutes(clock(settings.quiet_end))
  const now = minutes(at)
  return start > end ? start <= now || now < end : start <= now && now < end
}

/** Python counts Monday as 0; Android (and Expo) count Sunday as 1. */
export const expoWeekday = (pythonWeekday: number) => ((pythonWeekday + 1) % 7) + 1

export function plan(given: Settings, items: Item[], now: Date = new Date()): Planned[] {
  const settings = rules(given)
  const planned: Planned[] = []

  const morning = clock(settings.morning_at)
  if (settings.rituals_on && !inQuiet(settings, morning)) {
    planned.push({
      id: 'ritual-morning',
      title: 'Sakha',
      body: RITUAL_TEXT.morning,
      trigger: { type: 'daily', ...morning },
      data: { kind: 'ritual' },
    })
  }
  const evening = clock(settings.evening_at)
  if (settings.rituals_on && !inQuiet(settings, evening)) {
    for (let day = 0; day < 7; day++) {
      const kind = day === settings.weekly_day ? 'weekly' : 'evening'
      planned.push({
        id: `ritual-${kind}-${day}`,
        title: 'Sakha',
        body: RITUAL_TEXT[kind],
        trigger: { type: 'weekly', weekday: expoWeekday(day), ...evening },
        data: { kind: 'ritual' },
      })
    }
  }

  const horizon = now.getTime() + REMINDER_HORIZON_DAYS * 86_400_000
  for (const item of items) {
    if (item.status !== 'open' || !item.remind_at) continue
    const at = new Date(item.remind_at)
    if (at.getTime() <= now.getTime() || at.getTime() > horizon) continue
    planned.push({
      id: `reminder-${item.id}`,
      title: 'Reminder',
      body: item.title,
      trigger: { type: 'date', date: at },
      data: { kind: 'reminder', itemId: item.id },
    })
  }
  return planned
}
