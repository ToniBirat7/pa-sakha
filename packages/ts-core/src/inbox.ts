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

const SEEN: Record<Schemas['CoverageLine']['state'], string> = {
  live: 'Live',
  snapshot: 'As you gave it',
  told: 'You told me',
  not_seen: 'Not seen',
}

/** How a state of the coverage map (ADR 0029) reads. */
export const seenLabel = (state: Schemas['CoverageLine']['state']) => SEEN[state]
