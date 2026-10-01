import { createApi, type Schemas, sendOnce } from '@pa-sakha/ts-core'

export type { Schemas }
export { sendOnce }

// Same origin as the page (Vite proxies /v1), so the session cookie does the signing in.
export const api = createApi({ baseUrl: '' })

export const SIGNED_OUT = 'pa-sakha:signed-out'

api.use({
  onResponse({ response }) {
    if (response.status === 401) window.dispatchEvent(new Event(SIGNED_OUT))
    return response
  },
})

export const zone = Intl.DateTimeFormat().resolvedOptions().timeZone

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

function detail(error: unknown): string | undefined {
  if (error && typeof error === 'object' && 'detail' in error) {
    const value = error.detail
    if (typeof value === 'string') return value
    if (Array.isArray(value)) return 'Please check what you entered.'
  }
  return undefined
}

/** The response body, or an ApiError with the API's own reason. */
export async function must<T>(
  call: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await call
  if (!response.ok) {
    throw new ApiError(response.status, detail(error) ?? 'Something went wrong. Try again.')
  }
  return data as T
}

export function errorText(error: unknown): string {
  return error instanceof Error ? error.message : 'Something went wrong. Try again.'
}
