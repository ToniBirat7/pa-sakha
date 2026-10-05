import { afterEach, describe, expect, it, vi } from 'vitest'
import { awaitsReply, keepLooking, LOOK_FOR_MS, lookAgainIn } from './chat'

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

describe('keepLooking', () => {
  afterEach(() => vi.useRealTimers())

  it('waits longer each time, up to a minute', () => {
    expect([0, 1, 2, 3].map(lookAgainIn)).toEqual([5_000, 7_500, 11_250, 16_875])
    expect(lookAgainIn(7)).toBe(60_000)
    expect(lookAgainIn(400)).toBe(60_000)
  })

  it('looks a few dozen times in the half hour, then gives up', () => {
    vi.useFakeTimers()
    const look = vi.fn()
    const gaveUp = vi.fn()
    keepLooking(look, gaveUp)
    vi.advanceTimersByTime(4_999)
    expect(look).toHaveBeenCalledTimes(0)
    vi.advanceTimersByTime(1)
    expect(look).toHaveBeenCalledTimes(1)
    vi.advanceTimersByTime(7_500)
    expect(look).toHaveBeenCalledTimes(2)
    vi.advanceTimersByTime(LOOK_FOR_MS)
    const looks = look.mock.calls.length
    expect(looks).toBeGreaterThan(30) // every five seconds was 420
    expect(looks).toBeLessThan(45)
    vi.advanceTimersByTime(LOOK_FOR_MS)
    expect(look).toHaveBeenCalledTimes(looks)
    expect(gaveUp).toHaveBeenCalledTimes(1) // said once, so the screen stops promising
  })

  it('stops when told to', () => {
    vi.useFakeTimers()
    const look = vi.fn()
    const stop = keepLooking(look)
    vi.advanceTimersByTime(5_000)
    stop()
    vi.advanceTimersByTime(LOOK_FOR_MS)
    expect(look).toHaveBeenCalledTimes(1)
  })
})
