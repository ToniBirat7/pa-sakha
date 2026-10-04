import { describe, expect, it } from 'vitest'
import { clientId, sendOnce } from './once'

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/

describe('clientId', () => {
  it('is a UUID, new each time', () => {
    expect(clientId()).toMatch(UUID)
    expect(clientId()).not.toBe(clientId())
  })

  it('still makes one where the platform has no randomUUID', () => {
    const real = globalThis.crypto.randomUUID
    Object.defineProperty(globalThis.crypto, 'randomUUID', { value: undefined, configurable: true })
    try {
      expect(clientId()).toMatch(UUID)
    } finally {
      Object.defineProperty(globalThis.crypto, 'randomUUID', { value: real, configurable: true })
    }
  })
})

describe('sendOnce', () => {
  it('sends once when it is answered', async () => {
    const ids: string[] = []
    const out = await sendOnce(async (id) => {
      ids.push(id)
      return 'ok'
    }, 0)
    expect(out).toBe('ok')
    expect(ids).toHaveLength(1)
  })

  it('sends the same id again when nothing came back, and then gives up', async () => {
    const ids: string[] = []
    const out = await sendOnce(async (id) => {
      ids.push(id)
      if (ids.length === 1) throw new TypeError('Failed to fetch')
      return 'ok'
    }, 0)
    expect(out).toBe('ok')
    expect(ids).toHaveLength(2)
    expect(ids[0]).toBe(ids[1])

    let tries = 0
    await expect(
      sendOnce(async () => {
        tries += 1
        throw new TypeError('Failed to fetch')
      }, 0),
    ).rejects.toThrow('Failed to fetch')
    expect(tries).toBe(2)
  })

  it('does not send again when the API answered with an error', async () => {
    // A refusal is an answer. Sending it again doubled every 422, 429 and 503.
    let tries = 0
    const refused = Object.assign(new Error('Please check what you entered.'), { status: 422 })
    await expect(
      sendOnce(async () => {
        tries += 1
        throw refused
      }, 0),
    ).rejects.toBe(refused)
    expect(tries).toBe(1)
  })

  it('uses the id it is given, for words that are being sent again', async () => {
    const ids: string[] = []
    await sendOnce(
      async (id) => {
        ids.push(id)
      },
      0,
      'the-first-id',
    )
    expect(ids).toEqual(['the-first-id'])
  })
})
