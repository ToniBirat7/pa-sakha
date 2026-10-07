import { describe, expect, it, vi } from 'vitest'
import {
  ANSWER_WITHIN_MS,
  answerWithin,
  CSRF_HEADER,
  createApi,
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
