import type { Schemas } from './api'
import { factLabel } from './memory'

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
  /** What a yes, a no and nothing each do, written by code, never by a model (C1). */
  outcome: string
  /** Where the card is answered. */
  where: 'chat' | 'memory'
}

// Each as the API holds it: a question closes after three days (questions.QUESTION_TTL), an
// action after a day (guard.APPROVAL_TTL), and a fact not confirmed is used only as one Sakha
// is not sure of (memory.retrieve).
const ASKED =
  'Answered, Sakha goes on with it. Skipped, or left for three days, it works with what it has.'
const TAPPED = 'The ones you choose are kept as true. The rest stay as things Sakha is not sure of.'
const ACTION = 'Approved, Sakha does it. Rejected, or left for a day, nothing is done.'
const UNSURE =
  'Confirmed, Sakha holds it as true. Forgotten, it is gone. Left alone, Sakha treats it as something it is not sure of.'
const instead = (old: string) => `Kept, it replaces ${old}. Forgotten, ${old} stays.`

/** An action as a person reads it in a list of what Sakha did: "forget_fact" is "Forget fact". */
export function actionName(tool: string): string {
  const words = tool.replaceAll('_', ' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}

/** An action's argument as a person reads it on its card: "fact_id" is "Fact", "due_at"
 * "Due at"; the names are the tools' own, written for the model. */
export function argLabel(key: string): string {
  const words =
    key
      .replace(/_ids?$/, '')
      .replaceAll('_', ' ')
      .trim() || key
  return words.charAt(0).toUpperCase() + words.slice(1)
}

/** A reason the server words as a phrase ("sends, shares, deletes and payments need your
 * approval"), shown as a sentence. */
export function asSentence(text: string): string {
  const said = text.trim()
  if (!said) return said
  const opened = said.charAt(0).toUpperCase() + said.slice(1)
  return /[.!?]$/.test(opened) ? opened : `${opened}.`
}

/** One line per waiting card, each of which can be put off with "Not now" (A-60). */
export function inboxEntries(inbox: Schemas['InboxOut']): InboxEntry[] {
  return [
    ...inbox.questions.map((q) => ({
      kind: 'question' as const,
      id: q.id,
      text: q.question,
      outcome: q.confirms ? TAPPED : ASKED,
      where: 'chat' as const,
    })),
    ...inbox.approvals.map((a) => {
      const named = Object.values(a.names ?? {})
      return {
        kind: 'approval' as const,
        id: a.id,
        text: `Approve: ${a.tool.replaceAll('_', ' ')}${named.length ? ` (${named.join(', ')})` : ''}`,
        outcome: ACTION,
        where: 'chat' as const,
      }
    }),
    ...inbox.to_confirm.map((f) => ({
      kind: 'fact' as const,
      id: f.id,
      text: `${factLabel(f.subject, f.predicate)}: ${f.value}`,
      outcome: f.replaces ? instead(f.replaces) : UNSURE,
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
