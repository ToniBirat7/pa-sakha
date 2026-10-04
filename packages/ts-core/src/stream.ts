import type { Schemas } from './api'

type Turn = Schemas['TurnOut']

/** Reads a streamed turn (`POST /v1/chat/stream`) to its end. `show` gets the reply as far as
 * it has been written, each time that changes ('' when it is withdrawn). Returns the turn,
 * whose reply replaces what was shown, or null for a turn that broke: its message is kept and
 * answered later. A stream that stops before either throws, as a dropped connection does; the
 * turn runs on, and the same id sent again gets its answer (ADR 0030). */
// The server sends a line every 15 seconds while a turn has nothing to say. A stream that is
// silent for three of those has lost its connection without being told.
export const SILENT_FOR_MS = 45_000
const DROPPED = 'The connection dropped. Try again.'

export async function watchTurn(
  body: ReadableStream<Uint8Array>,
  show: (written: string) => void,
  silentForMs = SILENT_FOR_MS,
): Promise<Turn | null> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let unread = ''
  let written = ''
  for (;;) {
    let timer: ReturnType<typeof setTimeout> | undefined
    const silent = new Promise<never>((_, reject) => {
      timer = setTimeout(() => reject(new Error(DROPPED)), silentForMs)
    })
    let piece: Awaited<ReturnType<typeof reader.read>>
    try {
      piece = await Promise.race([reader.read(), silent])
    } catch (error) {
      void reader.cancel().catch(() => {})
      throw error
    } finally {
      clearTimeout(timer)
    }
    const { done, value } = piece
    if (done) throw new Error(DROPPED)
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
