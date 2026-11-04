import type { Schemas } from './api'

// How an open item reads on every client: its kind, who it involves, and when it is due.

type Item = Schemas['ItemOut']

const KIND: Record<string, string> = { task: 'Task', commitment: 'Promise', note: 'Note' }

export const kindLabel = (kind: string): string => KIND[kind] ?? kind

// Made once, not for every item on every render (slow to build on Hermes).
const DATE = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' })
const DATE_TIME = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
const TIME = new Intl.DateTimeFormat(undefined, { timeStyle: 'short' })

export function dueLabel(item: Item): string | undefined {
  if (!item.due_at) return undefined
  return (item.all_day ? DATE : DATE_TIME).format(new Date(item.due_at))
}

export function itemMeta(item: Item): string {
  const person = item.person
    ? item.direction === 'they_owe'
      ? `${item.person} owes you`
      : item.person
    : undefined
  return [kindLabel(item.kind), person, dueLabel(item)].filter(Boolean).join(' · ')
}

/** "Later" means 9:00 tomorrow, in the device's own time. */
export function tomorrowMorning(now: Date = new Date()): string {
  const at = new Date(now)
  at.setDate(at.getDate() + 1)
  at.setHours(9, 0, 0, 0)
  return at.toISOString()
}

const clock = (at: string) => TIME.format(new Date(at))

/** "All day", or the start and end times in the device's own clock. */
export function eventSpan(event: Schemas['CalendarEventOut']): string {
  return event.all_day ? 'All day' : `${clock(event.start)} - ${clock(event.end)}`
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

/** What "Delete what I said" took with it. */
export function deletedSummary(gone: Schemas['DeletedOut']): string {
  return `Deleted what you said, with ${plural(gone.items, 'item', 'items')} and ${plural(gone.facts, 'memory', 'memories')} from it.`
}
