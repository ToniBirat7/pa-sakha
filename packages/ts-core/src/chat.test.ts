import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  awaitsReply,
  dayDivider,
  keepLooking,
  LOOK_FOR_MS,
  lookAgainIn,
  NOT_COMING,
  ON_IT,
  STILL_COMING,
  sentAt,
  taskFor,
  WORK_SHOWN_MS,
  waitingLine,
  withEarlier,
  workLine,
} from './chat'

const said = (role: 'user' | 'assistant', kind = 'chat') => ({ role, kind })

describe('workLine', () => {
  const at = Date.parse('2026-11-07T15:00:00Z')
  const ago = (ms: number) => new Date(at - ms).toISOString()
  it('says what Sakha is doing beside the conversation, newest first, and for a while after', () => {
    expect(workLine([], at)).toBeNull()
    expect(workLine([{ kind: 'turn', status: 'running', finished_at: null }], at)).toBeNull()
    expect(workLine([{ kind: 'sort', status: 'running', finished_at: null }], at)).toBe(
      'Sakha is reading what you said into memory.',
    )
    expect(
      workLine(
        [
          { kind: 'sort', status: 'running', finished_at: null },
          { kind: 'plan', status: 'done', finished_at: ago(10_000) },
        ],
        at,
      ),
    ).toBe('Your morning plan is ready in Today.')
    expect(
      workLine([{ kind: 'read', status: 'done', finished_at: ago(WORK_SHOWN_MS + 1) }], at),
    ).toBeNull()
    expect(workLine([{ kind: 'read', status: 'failed', finished_at: ago(1_000) }], at)).toBe(
      'Sakha could not read the picture you sent. It will try again.',
    )
    expect(workLine([{ kind: 'sort', status: 'held', finished_at: ago(1_000) }], at)).toBeNull()
  })
})

describe('waitingLine', () => {
  const tasks = [
    { status: 'done', turn_id: 'm1' },
    { status: 'queued', turn_id: 'm2' },
    { status: 'failed', turn_id: 'm3' },
  ]
  it('names the task on the message, and otherwise whether the screen still looks', () => {
    expect(taskFor(tasks, 'm2')?.status).toBe('queued')
    expect(taskFor(tasks, undefined)).toBeUndefined()
    expect(waitingLine(taskFor(tasks, 'm2'), false)).toBe(ON_IT)
    expect(waitingLine({ status: 'running', turn_id: 'm9' }, true)).toBe(ON_IT)
    expect(waitingLine(taskFor(tasks, 'm3'), false)).toBe(NOT_COMING)
    expect(waitingLine(taskFor(tasks, 'm1'), false)).toBe(STILL_COMING)
    expect(waitingLine(undefined, false)).toBe(STILL_COMING)
    expect(waitingLine(undefined, true)).toBe(NOT_COMING)
  })
})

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

  it('counts the half hour from when the message was sent, not from each return', () => {
    vi.useFakeTimers()
    const look = vi.fn()
    const gaveUp = vi.fn()
    keepLooking(look, gaveUp, Date.now() - LOOK_FOR_MS + 6_000) // looked for nearly long enough
    vi.advanceTimersByTime(5_000)
    expect(look).toHaveBeenCalledTimes(1)
    vi.advanceTimersByTime(7_500)
    expect(look).toHaveBeenCalledTimes(1)
    expect(gaveUp).toHaveBeenCalledTimes(1)
  })

  it('gives up at once on a message from days ago', () => {
    vi.useFakeTimers()
    const look = vi.fn()
    const gaveUp = vi.fn()
    keepLooking(look, gaveUp, Date.now() - 3 * 24 * 3_600_000)
    expect(gaveUp).toHaveBeenCalledTimes(1)
    vi.advanceTimersByTime(LOOK_FOR_MS)
    expect(look).toHaveBeenCalledTimes(0)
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

describe('sentAt', () => {
  it('gives the day and the time of a message', () => {
    const at = sentAt('2026-10-05T12:00:00Z') // the same day in every time zone
    expect(at).toContain('2026')
    expect(at).toMatch(/\d{1,2}[:.]\d{2}/)
  })
})

describe('withEarlier', () => {
  const m = (n: number) => ({ id: `m${n}`, at: `2026-10-05T06:0${n}:00Z` })
  const ids = (log: { id: string }[]) => log.map((x) => x.id)

  it('keeps what was read from further back above the latest page', () => {
    const held = [m(1), m(2), m(3), m(4)]
    expect(ids(withEarlier(held, [m(3), m(4), m(5)]))).toEqual(['m1', 'm2', 'm3', 'm4', 'm5'])
  })

  it('loses nothing when the latest page has moved past what was held', () => {
    expect(ids(withEarlier([m(1), m(2)], [m(4), m(5)]))).toEqual(['m1', 'm2', 'm4', 'm5'])
  })

  it('is the latest page alone when nothing was held, and empty when the conversation is', () => {
    expect(ids(withEarlier([], [m(1), m(2)]))).toEqual(['m1', 'm2'])
    expect(withEarlier([m(1)], [])).toEqual([])
  })
})

describe('dayDivider', () => {
  const now = new Date(2026, 10, 3, 9, 0)
  it('names today and yesterday, and any other day by its weekday and date', () => {
    expect(dayDivider(new Date(2026, 10, 3, 0, 5).toISOString(), now)).toBe('Today')
    expect(dayDivider(new Date(2026, 10, 2, 23, 55).toISOString(), now)).toBe('Yesterday')
    expect(dayDivider(new Date(2026, 9, 30, 12, 0).toISOString(), now)).toBe('Fri 30 Oct')
    expect(dayDivider('not a time', now)).toBe('')
  })
})
