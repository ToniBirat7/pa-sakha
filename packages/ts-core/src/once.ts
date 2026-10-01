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

/** Sends with a fresh id. When the request gets no answer at all (the connection dropped,
 * so nobody knows whether it arrived), sends once more with the same id. An answer of any
 * kind, an error status included, is final. */
export async function sendOnce<T>(send: (id: string) => Promise<T>, pauseMs = 800): Promise<T> {
  const id = clientId()
  try {
    return await send(id)
  } catch {
    await wait(pauseMs)
    return send(id)
  }
}
