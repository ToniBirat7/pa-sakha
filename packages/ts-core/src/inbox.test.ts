import { describe, expect, it } from 'vitest'
import type { Schemas } from './api'
import { seenLabel, waitingLines } from './inbox'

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
