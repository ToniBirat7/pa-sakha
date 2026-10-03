import type { Schemas } from './api'

type Turn = Schemas['TurnOut']

/** Reads a streamed turn (`POST /v1/chat/stream`) to its end. `show` gets the reply as far as
 * it has been written, each time that changes ('' when it is withdrawn). Returns the turn,
 * whose reply replaces what was shown, or null for a turn that broke: its message is kept and
 * answered later. A stream that stops before either throws, as a dropped connection does; the
 * turn runs on, and the same id sent again gets its answer (ADR 0030). */
export async function watchTurn(
  body: ReadableStream<Uint8Array>,
  show: (written: string) => void,
): Promise<Turn | null> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let unread = ''
  let written = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) throw new Error('The connection dropped. Try again.')
    unread += decoder.decode(value, { stream: true })
    const events = unread.split('\n\n')
    unread = events.pop() ?? ''
    for (const event of events) {
      const lines = event.split('\n')
      const name = lines.find((line) => line.startsWith('event: '))?.slice(7)
      const data = lines.find((line) => line.startsWith('data: '))?.slice(6)
      if (!name || !data) continue // a line that only keeps the connection open
      if (name === 'done') return JSON.parse(data)
      if (name === 'failed') return null
      written = name === 'text' ? written + JSON.parse(data).add : ''
      show(written)
    }
  }
}
