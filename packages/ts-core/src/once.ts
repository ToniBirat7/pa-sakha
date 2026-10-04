/** An id the client makes for one capture or message before sending it (ADR 0030). Sent
 * again, the API returns what the first arrival got and stores nothing twice. It only has
 * to be unique for one person, so where the platform has no `crypto.randomUUID` (React
 * Native's engine) ordinary randomness is enough. */
export function clientId(): string {
  const web = globalThis.crypto
  if (web && typeof web.randomUUID === 'function') return web.randomUUID()
  const hex = (count: number) =>
    Array.from({ length: count }, () => Math.floor(Math.random() * 16).toString(16)).join('')
  const variant = (8 + Math.floor(Math.random() * 4)).toString(16)
  return `${hex(8)}-${hex(4)}-4${hex(3)}-${variant}${hex(3)}-${hex(12)}`
}

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

/** Whether an error says the API answered: it carries the status of that answer. */
export function answered(error: unknown): boolean {
  return (
    typeof error === 'object' &&
    error !== null &&
    'status' in error &&
    typeof error.status === 'number'
  )
}

/** Sends with a fresh id, or with `id` when the same words are being sent again. When the
 * request gets no answer at all (the connection dropped, so nobody knows whether it arrived),
 * sends once more with the same id. An answer of any kind, an error status included, is
 * final: an error thrown for one (`answered`) is passed on and nothing is sent again. */
export async function sendOnce<T>(
  send: (id: string) => Promise<T>,
  pauseMs = 800,
  id: string = clientId(),
): Promise<T> {
  try {
    return await send(id)
  } catch (error) {
    if (answered(error)) throw error
    await wait(pauseMs)
    return send(id)
  }
}
