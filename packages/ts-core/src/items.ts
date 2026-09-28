import type { Schemas } from './api'

// How an open item reads on every client: its kind, who it involves, and when it is due.

type Item = Schemas['ItemOut']

const KIND: Record<string, string> = { task: 'Task', commitment: 'Promise', note: 'Note' }

export const kindLabel = (kind: string): string => KIND[kind] ?? kind

export function dueLabel(item: Item): string | undefined {
  if (!item.due_at) return undefined
  const options: Intl.DateTimeFormatOptions = item.all_day
    ? { dateStyle: 'medium' }
    : { dateStyle: 'medium', timeStyle: 'short' }
  return new Intl.DateTimeFormat(undefined, options).format(new Date(item.due_at))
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
