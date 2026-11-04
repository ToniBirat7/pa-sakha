import type { Schemas } from './api'

// How "What Sakha knows" reads on every client.

const DAY = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }) // made once

export const dayLabel = (at: string) => DAY.format(new Date(at))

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
  const outcome = row.outcome.charAt(0).toUpperCase() + row.outcome.slice(1)
  const ended = `${outcome}, ${dayLabel(row.at)}`
  return row.reason ? `${ended}: ${row.reason}` : ended
}

/** A compiled page as a person reads its name: its own title ("About you", "Sita"), from the
 * heading it starts with, else its path. */
export function pageTitle(page: Pick<Schemas['PageOut'], 'path' | 'markdown'>): string {
  const first = page.markdown.split('\n', 1)[0] ?? ''
  return first.startsWith('# ') ? first.slice(2).trim() || page.path : page.path
}

/** Under a quoted source: where and when the words were said. */
export function sourceLine(source: Schemas['Why']['sources'][number]): string {
  return `You said this on ${dayLabel(source.occurred_at)} (${source.source})`
}

/** A health, money or other highly sensitive fact is never confirmed with one tap: the client
 * shows it in full first and sends `deliberate` from that second step (A-39, A-61). */
/** How a remembered fact is named on screen, never as the stored triple "you, name": for the
 * person themselves (the API's subject "you") the predicate alone, "Name" or "Lives in"; for
 * anyone else "Sita is" or "Gita lives in" when the predicate is a verb, and "Dai's health"
 * when it is a noun. The value follows after a colon. */
export function factLabel(subject: string, predicate: string): string {
  if (subject === 'you') return predicate.charAt(0).toUpperCase() + predicate.slice(1)
  const first = predicate.split(' ', 1)[0] ?? ''
  const verb = VERBS.has(first) || (first.endsWith('s') && !first.endsWith('ss'))
  return verb ? `${subject} ${predicate}` : `${subject}'s ${predicate}`
}

const VERBS = new Set(['may', 'can', 'will', 'was', 'were', 'had', 'did', 'used'])

export const needsSecondStep = (fact: Pick<Schemas['FactView'], 'sensitivity' | 'domain'>) =>
  fact.sensitivity === 'high' || fact.domain === 'health' || fact.domain === 'money'

export const SUMMARY_EMPTY =
  'Sakha has nothing about you yet. Tell it about your day, or add a document.'

export type CoreLine = {
  key: string
  text: string
  heading?: string
  factId?: string
}

/** Parses `core.md` from `GET /v1/memory/pages` into sections and plain fact lines with their row IDs. */
export function parseCorePage(
  page?: Pick<Schemas['PageOut'], 'markdown' | 'line_ids'>,
): CoreLine[] {
  if (!page?.markdown) return []
  const rawLines = page.markdown.split('\n')
  const lineIds = page.line_ids ?? []
  const result: CoreLine[] = []

  for (let i = 0; i < rawLines.length; i++) {
    const raw = rawLines[i]?.trim() ?? ''
    const factId = lineIds[i] ?? undefined
    if (!raw || raw.startsWith('# ')) {
      continue
    }
    if (raw.startsWith('## ')) {
      const heading = raw.replace(/^##\s*/, '')
      result.push({
        key: `h-${i}-${heading}`,
        text: heading,
        heading,
      })
      continue
    }
    if (factId) {
      result.push({
        key: `f-${factId}`,
        text: raw.replace(/^-\s*/, ''),
        factId,
      })
    }
  }
  return result
}
