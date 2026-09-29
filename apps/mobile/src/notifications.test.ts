import type { Schemas } from '@pa-sakha/ts-core'
import { expoWeekday, inQuiet, plan } from './notifications'

const settings = (over: Partial<Schemas['SettingsIn']> = {}): Schemas['SettingsIn'] => ({
  timezone: 'Asia/Kathmandu',
  morning_at: '07:30:00',
  evening_at: '21:00:00',
  weekly_day: 6, // Sunday, as the server counts (Monday is 0)
  quiet_start: '22:00:00',
  quiet_end: '07:00:00',
  rituals_on: true,
  muted: [],
  nudge_budget: 3,
  ...over,
})

const item = (id: string, remind_at: string | null, status = 'open'): Schemas['ItemOut'] => ({
  id,
  title: `Item ${id}`,
  kind: 'task',
  status,
  person: null,
  due_at: null,
  all_day: false,
  remind_at,
  direction: null,
})

const now = new Date('2026-09-29T10:00:00Z')

describe('ritual notifications', () => {
  it('plans the morning daily and the evening on six days, the weekly review on the seventh', () => {
    const rituals = plan(settings(), [], now)
    expect(rituals[0]).toMatchObject({
      id: 'ritual-morning',
      trigger: { type: 'daily', hour: 7, minute: 30 },
    })
    const evenings = rituals.filter((p) => p.trigger.type === 'weekly')
    expect(evenings).toHaveLength(7)
    const weekly = evenings.filter((p) => p.body === 'Time for your weekly review.')
    expect(weekly).toHaveLength(1)
    expect(weekly[0]?.trigger).toEqual({ type: 'weekly', weekday: 1, hour: 21, minute: 0 })
  })

  it('maps the server weekday (Monday 0) to Android (Sunday 1)', () => {
    expect([0, 1, 2, 3, 4, 5, 6].map(expoWeekday)).toEqual([2, 3, 4, 5, 6, 7, 1])
  })

  it('falls back to the server defaults for fields the response leaves out', () => {
    const planned = plan({ timezone: 'Asia/Kathmandu' }, [], now)
    expect(planned[0]?.trigger).toEqual({ type: 'daily', hour: 7, minute: 30 })
    expect(planned).toHaveLength(8)
  })

  it('plans nothing for rituals that are off', () => {
    expect(plan(settings({ rituals_on: false }), [], now)).toEqual([])
  })

  it('keeps the phone silent for a ritual inside quiet hours, including across midnight', () => {
    const early = plan(settings({ morning_at: '06:30:00' }), [], now)
    expect(early.some((p) => p.id === 'ritual-morning')).toBe(false)
    const late = plan(settings({ evening_at: '23:15:00' }), [], now)
    expect(late.some((p) => p.id.startsWith('ritual-evening'))).toBe(false)
    const day = {
      ...(settings() as Required<Schemas['SettingsIn']>),
      quiet_start: '12:00:00',
      quiet_end: '14:00:00',
    }
    expect(inQuiet(day, { hour: 13, minute: 0 })).toBe(true)
    expect(inQuiet(day, { hour: 14, minute: 0 })).toBe(false)
  })
})

describe('reminder notifications', () => {
  it('schedules open reminders in the next two weeks, even in quiet hours', () => {
    const planned = plan(
      settings(),
      [
        item('a', '2026-09-29T23:30:00Z'),
        item('past', '2026-09-29T09:00:00Z'),
        item('far', '2026-10-20T09:00:00Z'),
        item('done', '2026-09-30T09:00:00Z', 'done'),
        item('none', null),
      ],
      now,
    ).filter((p) => p.data.kind === 'reminder')
    expect(planned).toEqual([
      {
        id: 'reminder-a',
        title: 'Reminder',
        body: 'Item a',
        trigger: { type: 'date', date: new Date('2026-09-29T23:30:00Z') },
        data: { kind: 'reminder', itemId: 'a' },
      },
    ])
  })
})
