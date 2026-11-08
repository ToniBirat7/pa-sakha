import { describe, expect, it, vi } from 'vitest'
import {
  ANSWER_WITHIN_MS,
  answerWithin,
  CSRF_HEADER,
  createApi,
  READ_AGAIN_AFTER_MS,
  readAgain,
  SLOW_ANSWER_WITHIN_MS,
  withinLimit,
} from './api'

function recorder(body: unknown, status = 200) {
  const seen: Request[] = []
  const fetchImpl = async (input: Request) => {
    seen.push(input)
    return new Response(JSON.stringify(body), {
      status,
      headers: { 'content-type': 'application/json' },
    })
  }
  return { seen, fetchImpl: fetchImpl as unknown as typeof fetch }
}

describe('createApi', () => {
  it('sends the CSRF header and cookies, and types the response', async () => {
    const { seen, fetchImpl } = recorder([
      {
        id: 'i1',
        kind: 'task',
        status: 'open',
        title: 'Pay rent',
        person: null,
        due_at: null,
        all_day: false,
        remind_at: null,
        direction: null,
      },
    ])
    const api = createApi({ baseUrl: 'http://api.test', fetch: fetchImpl })
    const { data } = await api.GET('/v1/items')
    expect(data?.[0]?.title).toBe('Pay rent')
    expect(seen[0]?.headers.get(CSRF_HEADER)).toBe('1')
    expect(seen[0]?.credentials).toBe('include')
    expect(seen[0]?.headers.get('Authorization')).toBeNull()
  })

  it('adds a bearer token for the apps', async () => {
    const { seen, fetchImpl } = recorder({ adult_confirmed: true })
    const api = createApi({ baseUrl: 'http://api.test', fetch: fetchImpl, token: () => 'tok' })
    await api.GET('/v1/me')
    expect(seen[0]?.headers.get('Authorization')).toBe('Bearer tok')
  })

  it('returns the error body on a refused request', async () => {
    const { fetchImpl } = recorder({ detail: 'adult_confirmation_required' }, 403)
    const api = createApi({ baseUrl: 'http://api.test', fetch: fetchImpl })
    const { error, response } = await api.GET('/v1/items')
    expect(response.status).toBe(403)
    expect(error).toEqual({ detail: 'adult_confirmation_required' })
  })
})

describe('withinLimit', () => {
  it('gives a turn and a file longer than a plain read, and a stream no limit', () => {
    expect(answerWithin('http://api.test/v1/items')).toBe(ANSWER_WITHIN_MS)
    expect(answerWithin('/v1/chat', 'POST')).toBe(SLOW_ANSWER_WITHIN_MS)
    expect(answerWithin('/v1/documents?x=1', 'POST')).toBe(SLOW_ANSWER_WITHIN_MS)
    // Reading back is a plain read: only sending takes a turn or reads a file.
    expect(answerWithin('/v1/chat', 'GET')).toBe(ANSWER_WITHIN_MS)
    expect(answerWithin('/v1/documents/abc/file')).toBe(ANSWER_WITHIN_MS)
    expect(answerWithin('http://api.test/v1/chat/stream')).toBeNull()
  })

  it('gives up on a request that gets no answer, with an error that has no status', async () => {
    vi.useFakeTimers()
    try {
      const never: typeof fetch = (_, init) =>
        new Promise((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () => reject(init.signal?.reason))
        })
      const asked = withinLimit(never)('http://api.test/v1/items')
      const failed = expect(asked).rejects.toMatchObject({ name: 'TimeoutError' })
      await vi.advanceTimersByTimeAsync(ANSWER_WITHIN_MS)
      await failed
    } finally {
      vi.useRealTimers()
    }
  })
})

describe('withinLimit and the caller', () => {
  it("stops the request when the caller's own signal does, in the Request or beside it", async () => {
    const never: typeof fetch = (_, init) =>
      new Promise((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () => reject(init.signal?.reason))
      })
    for (const inRequest of [true, false]) {
      const mine = new AbortController()
      const asked = inRequest
        ? withinLimit(never)(
            new Request('http://api.test/v1/voice/speech', { method: 'POST', signal: mine.signal }),
          )
        : withinLimit(never)('http://api.test/v1/voice/speech', {
            method: 'POST',
            signal: mine.signal,
          })
      const stopped = expect(asked).rejects.toMatchObject({ name: 'AbortError' })
      mine.abort(new DOMException('stopped', 'AbortError'))
      await stopped
    }
  })
})

describe('readAgain', () => {
  function cutOffOnce() {
    let calls = 0
    const base: typeof fetch = async () => {
      calls += 1
      if (calls === 1) throw new TypeError('Failed to fetch')
      return new Response('{}')
    }
    return { base, calls: () => calls }
  }

  it('asks for a read cut off by the network once more', async () => {
    vi.useFakeTimers()
    try {
      const { base, calls } = cutOffOnce()
      const asked = readAgain(base)('http://api.test/v1/items')
      await vi.advanceTimersByTimeAsync(READ_AGAIN_AFTER_MS)
      expect((await asked).ok).toBe(true)
      expect(calls()).toBe(2)
    } finally {
      vi.useRealTimers()
    }
  })

  it('never sends a change twice, and asks a read only once more', async () => {
    const { base, calls } = cutOffOnce()
    await expect(readAgain(base)('http://api.test/v1/items', { method: 'POST' })).rejects.toThrow(
      TypeError,
    )
    expect(calls()).toBe(1)
    vi.useFakeTimers()
    try {
      let tries = 0
      const down: typeof fetch = async () => {
        tries += 1
        throw new TypeError('Failed to fetch')
      }
      const asked = expect(readAgain(down)('http://api.test/v1/items')).rejects.toThrow(TypeError)
      await vi.advanceTimersByTimeAsync(READ_AGAIN_AFTER_MS)
      await asked
      expect(tries).toBe(2)
    } finally {
      vi.useRealTimers()
    }
  })

  it('does not ask again after a timeout', async () => {
    let tries = 0
    const late: typeof fetch = async () => {
      tries += 1
      const error = new Error('Sakha did not answer in time.')
      error.name = 'TimeoutError'
      throw error
    }
    await expect(readAgain(late)('http://api.test/v1/items')).rejects.toMatchObject({
      name: 'TimeoutError',
    })
    expect(tries).toBe(1)
  })
})
