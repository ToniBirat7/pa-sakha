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

export function createApi({ baseUrl, token, fetch: fetchImpl }: ApiOptions): ApiClient {
  const client = createClient<paths>({
    baseUrl,
    credentials: 'include',
    // The API refuses cookie-authenticated changes without this header (CSRF).
    headers: { [CSRF_HEADER]: '1' },
    ...(fetchImpl ? { fetch: fetchImpl } : {}),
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
