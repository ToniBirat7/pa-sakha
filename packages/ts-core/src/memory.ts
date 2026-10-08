import type { Schemas } from './api'

// How "What Sakha knows" reads on every client.

export const dayLabel = (at: string) =>
  new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(at))

/** `daily_routine` reads as "Daily routine". */
export const domainTitle = (domain: string) =>
  domain.charAt(0).toUpperCase() + domain.slice(1).replaceAll('_', ' ')

const CHANGE: Record<string, string> = {
  add: 'Learned',
  reinforce: 'Heard again',
  supersede: 'Replaced by a newer value',
  confirm: 'Confirmed',
}

/** One line of a fact's history: "12 Sept 2026: Confirmed from you". */
export function historyLine(entry: Schemas['Why']['history'][number]): string {
  const who = entry.actor === 'user' ? 'from you' : 'by Sakha'
  return `${dayLabel(entry.at)}: ${CHANGE[entry.change] ?? entry.change} ${who}`
}

/** Under an action Sakha took or was refused: how it ended, when, and why (report 29, C9). */
export function auditLine(row: Pick<Schemas['AuditOut'], 'outcome' | 'at' | 'reason'>): string {
  const ended = `${row.outcome}, ${dayLabel(row.at)}`
  return row.reason ? `${ended}: ${row.reason}` : ended
}

/** Under a quoted source: where and when the words were said. */
export function sourceLine(source: Schemas['Why']['sources'][number]): string {
  return `You said this on ${dayLabel(source.occurred_at)} (${source.source})`
}

/** A health, money or other highly sensitive fact is never confirmed with one tap: the client
 * shows it in full first and sends `deliberate` from that second step (A-39, A-61). */
export const needsSecondStep = (fact: Pick<Schemas['FactView'], 'sensitivity' | 'domain'>) =>
  fact.sensitivity === 'high' || fact.domain === 'health' || fact.domain === 'money'
