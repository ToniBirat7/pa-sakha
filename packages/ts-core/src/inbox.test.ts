import { describe, expect, it } from 'vitest'
import type { Schemas } from './api'
import { backLine, inboxEntries, seenLabel, waitingLines } from './inbox'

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
      to_confirm: [{ id: 'f1', subject: 'you', predicate: 'may prefer', value: 'mornings' }],
    } as unknown as Schemas['InboxOut']
    expect(inboxEntries(waiting)).toEqual([
      { kind: 'question', id: 'q1', text: 'Which meeting should I move?', where: 'chat' },
      { kind: 'approval', id: 'a1', text: 'Approve: forget fact (Aama, health)', where: 'chat' },
      { kind: 'approval', id: 'a2', text: 'Approve: send message', where: 'chat' },
      { kind: 'fact', id: 'f1', text: 'you, may prefer: mornings', where: 'memory' },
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
