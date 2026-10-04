import { describe, expect, it } from 'vitest'
import { watchTurn } from './stream'

const TURN = { reply: 'Start with the report.' }
const text = (add: string) => `event: text\ndata: ${JSON.stringify({ add })}\n\n`
const done = `event: done\ndata: ${JSON.stringify(TURN)}\n\n`

/** A response body that arrives in the given pieces. */
function body(...pieces: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder()
  return new ReadableStream({
    start(controller) {
      for (const piece of pieces) controller.enqueue(encoder.encode(piece))
      controller.close()
    },
  })
}

async function watch(...pieces: string[]) {
  const shown: string[] = []
  const turn = await watchTurn(body(...pieces), (written) => shown.push(written))
  return { shown, turn }
}

describe('watchTurn', () => {
  it('shows the reply as it grows and returns the turn', async () => {
    const { shown, turn } = await watch(text('Start '), ': \n\n', text('with'), done)
    expect(shown).toEqual(['Start ', 'Start with'])
    expect(turn).toEqual(TURN)
  })

  it('reads events cut anywhere, in the middle of a character too', async () => {
    const whole = new TextEncoder().encode(text('नमस्ते') + done)
    const pieces = new ReadableStream<Uint8Array>({
      start(controller) {
        for (let at = 0; at < whole.length; at += 5) controller.enqueue(whole.slice(at, at + 5))
        controller.close()
      },
    })
    const shown: string[] = []
    expect(await watchTurn(pieces, (written) => shown.push(written))).toEqual(TURN)
    expect(shown).toEqual(['नमस्ते'])
  })

  it('withdraws what was shown when the model starts again', async () => {
    const { shown } = await watch(text('Sta'), 'event: restart\ndata: {}\n\n', text('First'), done)
    expect(shown).toEqual(['Sta', '', 'First'])
  })

  it('returns nothing for a turn that broke', async () => {
    expect((await watch('event: failed\ndata: {}\n\n')).turn).toBeNull()
  })

  it('throws when the stream stops before the turn ends', async () => {
    await expect(watch(text('Start'))).rejects.toThrow('The connection dropped')
  })

  it('gives up on a stream that has gone silent, and lets go of it', async () => {
    let cancelled = false
    const silent = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(text('Start')))
      },
      cancel() {
        cancelled = true
      },
    })
    const shown: string[] = []
    await expect(watchTurn(silent, (written) => shown.push(written), 20)).rejects.toThrow(
      'The connection dropped',
    )
    expect(shown).toEqual(['Start'])
    expect(cancelled).toBe(true)
  })
})
