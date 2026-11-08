import createClient, { type Client, type Middleware } from 'openapi-fetch'
import type { components, paths } from './schema'

// Generated from the API's OpenAPI document; regenerate with `pnpm generate:api`.
export type Schemas = components['schemas']
export type ApiClient = Client<paths>

export const CSRF_HEADER = 'X-Pa-Sakha-Csrf'

export type ApiOptions = {
  baseUrl: string
  // Apps send a bearer token; the web app leaves it out and uses its session cookie.
  token?: () => string | undefined
  fetch?: typeof fetch
}

// How long a request may go without an answer. Without a limit, a connection that goes
// silent left "Saving" or "Thinking" on screen until the page was loaded again.
export const ANSWER_WITHIN_MS = 30_000
// A turn has three minutes on the server, and a file or a link is read before the answer.
export const SLOW_ANSWER_WITHIN_MS = 200_000
const SLOW = [
  '/v1/chat',
  '/v1/voice',
  '/v1/questions/answers',
  '/v1/documents',
  '/v1/links',
  '/v1/onboarding',
]
// A streamed turn sends a line every 15 seconds: `watchTurn` holds it to that instead.
const STREAMED = '/v1/chat/stream'

/** The limit for a request to this address, or null for one that streams. Reading back is a
 * plain read: only a request that sends takes a turn or reads a file. */
export function answerWithin(url: string, method = 'GET'): number | null {
  const path = url.replace(/^[a-z]+:\/\/[^/]+/i, '').split('?')[0] ?? ''
  if (path === STREAMED) return null
  return method.toUpperCase() !== 'GET' &&
    SLOW.some((slow) => path === slow || path.startsWith(`${slow}/`))
    ? SLOW_ANSWER_WITHIN_MS
    : ANSWER_WITHIN_MS
}

/** `fetch` that gives up when no answer has started within the request's limit. It throws an
 * error named TimeoutError, which has no status: nobody knows whether the request arrived. */
export function withinLimit(base: typeof fetch): typeof fetch {
  return async (input, init) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
    const method = init?.method ?? (input instanceof Request ? input.method : 'GET')
    const limit = answerWithin(url, method)
    if (limit === null) return base(input, init)
    const stop = new AbortController()
    const late = new Error('Sakha did not answer in time.')
    late.name = 'TimeoutError'
    const timer = setTimeout(() => stop.abort(late), limit)
    // The caller's own signal still stops the request (a voice cut short, a barge-in):
    // openapi-fetch puts it in the Request, and the timer's signal alone replaced it.
    const theirs = init?.signal ?? (input instanceof Request ? input.signal : undefined)
    const passOn = () => stop.abort(theirs?.reason)
    if (theirs?.aborted) passOn()
    else theirs?.addEventListener('abort', passOn, { once: true })
    try {
      return await base(input, { ...init, signal: stop.signal })
    } finally {
      clearTimeout(timer)
      theirs?.removeEventListener('abort', passOn)
    }
  }
}

// A read cut off by the network (a phone moving from Wi-Fi to mobile data, a laptop whose
// network changes under the browser) is asked once more after this pause.
export const READ_AGAIN_AFTER_MS = 1_000

/** `fetch` that asks for a read once more when the network failed it. Only a GET, which
 * changes nothing: a request that sends is never sent twice. A timeout or an abort is not a
 * network failure and is not asked again. */
export function readAgain(base: typeof fetch): typeof fetch {
  return async (input, init) => {
    const method = init?.method ?? (input instanceof Request ? input.method : 'GET')
    try {
      return await base(input, init)
    } catch (error) {
      if (method.toUpperCase() !== 'GET' || !(error instanceof TypeError)) throw error
      if (init?.signal?.aborted) throw error
      await new Promise((resolve) => setTimeout(resolve, READ_AGAIN_AFTER_MS))
      return base(input, init)
    }
  }
}

export function createApi({ baseUrl, token, fetch: fetchImpl }: ApiOptions): ApiClient {
  const client = createClient<paths>({
    baseUrl,
    credentials: 'include',
    // The API refuses cookie-authenticated changes without this header (CSRF).
    headers: { [CSRF_HEADER]: '1' },
    // Looked up at each call, so a test that replaces the global fetch is still reached.
    // The limit covers the second asking too.
    fetch: withinLimit(readAgain(fetchImpl ?? ((input, init) => globalThis.fetch(input, init)))),
  })
  if (token) {
    const bearer: Middleware = {
      onRequest({ request }) {
        const value = token()
        if (value) request.headers.set('Authorization', `Bearer ${value}`)
        return request
      },
    }
    client.use(bearer)
  }
  return client
}
