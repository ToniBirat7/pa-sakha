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
const SLOW = ['/v1/chat', '/v1/questions/answers', '/v1/documents', '/v1/links', '/v1/onboarding']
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
    try {
      return await base(input, { ...init, signal: stop.signal })
    } finally {
      clearTimeout(timer)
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
    fetch: withinLimit(fetchImpl ?? ((input, init) => globalThis.fetch(input, init))),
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
