import { describe, expect, it } from 'vitest'
import type { Schemas } from './api'
import { argLabel, asSentence, backLine, inboxEntries, seenLabel, waitingLines } from './inbox'

const inbox = (questions: number, approvals: number, facts: number) =>
  ({
    questions: Array(questions).fill({}),
    approvals: Array(approvals).fill({}),
    to_confirm: Array(facts).fill({}),
  }) as Schemas['InboxOut']

describe('waitingLines', () => {
  it('says nothing when nothing waits', () => {
    expect(waitingLines(inbox(0, 0, 0))).toEqual({ chat: '', memory: '' })
  })

  it('counts questions and approvals together, and facts apart', () => {
    expect(waitingLines(inbox(1, 2, 1))).toEqual({
      chat: '1 question and 2 actions waiting for your approval.',
      memory: '1 thing Sakha read from what you said and is not sure of.',
    })
    expect(waitingLines(inbox(3, 0, 2))).toEqual({
      chat: '3 questions.',
      memory: '2 things Sakha read from what you said and is not sure of.',
    })
    expect(waitingLines(inbox(0, 1, 0)).chat).toBe('1 action waiting for your approval.')
  })
})

describe('seenLabel', () => {
  it('names each state of the coverage map', () => {
    expect(seenLabel('snapshot')).toBe('As you gave it')
    expect(seenLabel('not_seen')).toBe('Not seen')
  })
})

describe('inboxEntries', () => {
  it('lists questions and actions for Chat, then facts for Memory', () => {
    const waiting = {
      questions: [{ id: 'q1', question: 'Which meeting should I move?' }],
      approvals: [
        { id: 'a1', tool: 'forget_fact', names: { fact_id: 'Aama, health' } },
        { id: 'a2', tool: 'send_message', names: {} },
      ],
      to_confirm: [
        { id: 'f1', subject: 'you', predicate: 'may prefer', value: 'mornings', replaces: null },
        { id: 'f2', subject: 'you', predicate: 'lives in', value: 'Butwal', replaces: 'Pokhara' },
      ],
    } as unknown as Schemas['InboxOut']
    const entries = inboxEntries(waiting)
    expect(entries.map(({ outcome: _, ...entry }) => entry)).toEqual([
      { kind: 'question', id: 'q1', text: 'Which meeting should I move?', where: 'chat' },
      { kind: 'approval', id: 'a1', text: 'Approve: forget fact (Aama, health)', where: 'chat' },
      { kind: 'approval', id: 'a2', text: 'Approve: send message', where: 'chat' },
      { kind: 'fact', id: 'f1', text: 'May prefer: mornings', where: 'memory' },
      { kind: 'fact', id: 'f2', text: 'Lives in: Butwal', where: 'memory' },
    ])
  })

  it('says what a yes, a no and nothing each do', () => {
    const waiting = {
      questions: [
        { id: 'q1', question: 'Which one?' },
        { id: 'q2', question: 'Which of these are right?', ritual: true },
      ],
      approvals: [{ id: 'a1', tool: 'send_message', names: {} }],
      to_confirm: [
        { id: 'f1', subject: 'you', predicate: 'p', value: 'v', replaces: null },
        { id: 'f2', subject: 'you', predicate: 'lives in', value: 'Butwal', replaces: 'Pokhara' },
      ],
    } as unknown as Schemas['InboxOut']
    expect(inboxEntries(waiting).map((e) => e.outcome)).toEqual([
      'Answered, Sakha goes on with it. Skipped, or left for three days, it works with what it has.',
      'The ones you choose are kept as true. The rest stay as things Sakha is not sure of.',
      'Approved, Sakha does it. Rejected, or left for a day, nothing is done.',
      'Confirmed, Sakha holds it as true. Forgotten, it is gone. Left alone, Sakha treats it as something it is not sure of.',
      'Kept, it replaces Pokhara. Forgotten, Pokhara stays.',
    ])
  })
})

describe('backLine', () => {
  it("names the day and the time in the person's zone", () => {
    expect(backLine('2026-10-11T15:15:00Z', 'Asia/Kathmandu')).toBe(
      'Put off. It comes back Sunday 9:00 PM.',
    )
  })
})

describe('an action card in words a person reads', () => {
  it('names an argument without its code name', () => {
    expect(argLabel('fact_id')).toBe('Fact')
    expect(argLabel('item_ids')).toBe('Item')
    expect(argLabel('due_at')).toBe('Due at')
    expect(argLabel('to')).toBe('To')
  })

  it('shows a reason as a sentence', () => {
    expect(asSentence('sends, shares, deletes and payments need your approval')).toBe(
      'Sends, shares, deletes and payments need your approval.',
    )
    expect(asSentence('Already a sentence.')).toBe('Already a sentence.')
    expect(asSentence('')).toBe('')
  })
})
