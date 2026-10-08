import type { Schemas } from './api'

// What waits for the person (ADR 0031), said the same way on every client.

const plural = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`

/** Two lines: what is answered in Chat, and what is checked in Memory. An empty string means
 * nothing waits there. */
export function waitingLines(inbox: Schemas['InboxOut']): { chat: string; memory: string } {
  const { questions, approvals, to_confirm } = inbox
  const chat = [
    questions.length ? plural(questions.length, 'question') : '',
    approvals.length ? `${plural(approvals.length, 'action')} waiting for your approval` : '',
  ]
    .filter(Boolean)
    .join(' and ')
  return {
    chat: chat ? `${chat}.` : '',
    memory: to_confirm.length
      ? `${plural(to_confirm.length, 'thing')} Sakha read from what you said and is not sure of.`
      : '',
  }
}

export type InboxEntry = {
  kind: Schemas['LaterIn']['kind']
  id: string
  text: string
  /** Where the card is answered. */
  where: 'chat' | 'memory'
}

/** One line per waiting card, each of which can be put off with "Not now" (A-60). */
export function inboxEntries(inbox: Schemas['InboxOut']): InboxEntry[] {
  return [
    ...inbox.questions.map((q) => ({
      kind: 'question' as const,
      id: q.id,
      text: q.question,
      where: 'chat' as const,
    })),
    ...inbox.approvals.map((a) => {
      const named = Object.values(a.names ?? {})
      return {
        kind: 'approval' as const,
        id: a.id,
        text: `Approve: ${a.tool.replaceAll('_', ' ')}${named.length ? ` (${named.join(', ')})` : ''}`,
        where: 'chat' as const,
      }
    }),
    ...inbox.to_confirm.map((f) => ({
      kind: 'fact' as const,
      id: f.id,
      text: `${f.subject}, ${f.predicate}: ${f.value}`,
      where: 'memory' as const,
    })),
  ]
}

/** When a card put off comes back, for the line shown after "Not now". */
export function backLine(until: string, timeZone?: string): string {
  const when = new Date(until).toLocaleString('en-US', {
    weekday: 'long',
    hour: 'numeric',
    minute: '2-digit',
    ...(timeZone ? { timeZone } : {}),
  })
  return `Put off. It comes back ${when}.`
}

const SEEN: Record<Schemas['CoverageLine']['state'], string> = {
  live: 'Live',
  snapshot: 'As you gave it',
  told: 'You told me',
  not_seen: 'Not seen',
}

/** How a state of the coverage map (ADR 0029) reads. */
export const seenLabel = (state: Schemas['CoverageLine']['state']) => SEEN[state]
