import { describe, expect, it } from 'vitest'
import { CSRF_HEADER, createApi } from './api'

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
