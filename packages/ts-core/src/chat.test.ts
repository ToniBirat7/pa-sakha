import { describe, expect, it } from 'vitest'
import { awaitsReply } from './chat'

const said = (role: 'user' | 'assistant', kind = 'chat') => ({ role, kind })

describe('awaitsReply', () => {
  it('is false for an empty or an answered conversation', () => {
    expect(awaitsReply([])).toBe(false)
    expect(awaitsReply([said('user'), said('assistant')])).toBe(false)
    expect(
      awaitsReply([said('user'), said('assistant', 'held'), said('assistant', 'chat:late')]),
    ).toBe(false)
  })

  it('is true while a message is held for a busy model', () => {
    expect(awaitsReply([said('user'), said('assistant', 'held')])).toBe(true)
  })

  it("is true when the last word is the person's own, as after a crash", () => {
    expect(awaitsReply([said('user'), said('assistant'), said('user')])).toBe(true)
  })
})
