import { describe, expect, it } from 'vitest'
import { fetchHealth } from './health'

const respond =
  (status: number, body: unknown): typeof fetch =>
  async () =>
    new Response(JSON.stringify(body), { status })

describe('fetchHealth', () => {
  it('returns the parsed health body', async () => {
    const health = await fetchHealth(
      'http://api.test',
      respond(200, { status: 'ok', environment: 'test' }),
    )
    expect(health).toEqual({ status: 'ok', environment: 'test' })
  })

  it('throws on a non-2xx response', async () => {
    await expect(fetchHealth('http://api.test', respond(503, {}))).rejects.toThrow('HTTP 503')
  })
})
