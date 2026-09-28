import { type ApiClient, createApi, type Schemas } from '@pa-sakha/ts-core'

// Native sign-in (ADR 0019, RFC 8252): the system browser, PKCE, and our private-use scheme
// redirect; the API brokers the exchange. The refresh token lives in the platform's secure
// store and the access token only in memory.

export const REDIRECT_URI = 'app.pasakha:/oauth/callback'
const PLATFORM = 'android'

/** The platform pieces a session needs, passed in so tests run without a device. */
export type Platform = {
  vault: {
    get: (key: string) => Promise<string | null>
    set: (key: string, value: string) => Promise<void>
    remove: (key: string) => Promise<void>
  }
  /** Opens the sign-in page and resolves with the URL it came back on, or null if cancelled. */
  browse: (url: string, redirect: string) => Promise<string | null>
  randomBytes: (count: number) => Uint8Array
  sha256: (text: string) => Promise<Uint8Array>
  timezone: () => string
}

export type Status = { signedIn: boolean; adult: boolean }

export class SignInError extends Error {}

export function base64url(bytes: Uint8Array): string {
  let binary = ''
  for (const byte of bytes) binary += String.fromCharCode(byte)
  return btoa(binary).replaceAll('+', '-').replaceAll('/', '_').replace(/=+$/, '')
}

/** The code on the redirect, only when it carries our state. */
export function codeFrom(url: string, expectedState: string): string {
  // By hand: React Native's URL has no working searchParams.
  const query = new Map(
    (url.split('?')[1] ?? '')
      .split('#')[0]
      ?.split('&')
      .map((pair) => pair.split('=').map((part) => decodeURIComponent(part.replaceAll('+', ' '))))
      .map(([key = '', value = '']) => [key, value] as const),
  )
  if (query.get('state') !== expectedState)
    throw new SignInError('Sign-in did not come from Sakha.')
  const code = query.get('code')
  if (!code) throw new SignInError('Sign-in was cancelled or refused.')
  return code
}

export class Session {
  readonly api: ApiClient
  private access: string | null = null
  private adult = false

  constructor(
    baseUrl: string,
    private readonly platform: Platform,
    fetchImpl?: typeof fetch,
  ) {
    this.api = createApi({
      baseUrl,
      token: () => this.access ?? undefined,
      ...(fetchImpl ? { fetch: fetchImpl } : {}),
    })
  }

  status(): Status {
    return { signedIn: this.access !== null, adult: this.access !== null && this.adult }
  }

  /** On launch: trade the stored refresh token for an access token, if there is one. */
  async restore(): Promise<Status> {
    if (await this.refresh()) {
      const { data } = await this.api.GET('/v1/me')
      this.adult = data?.adult_confirmed ?? false
    }
    return this.status()
  }

  async signIn(): Promise<Status> {
    const verifier = base64url(this.platform.randomBytes(64))
    const challenge = base64url(await this.platform.sha256(verifier))
    const state = base64url(this.platform.randomBytes(32))
    const authorized = await this.api.POST('/v1/auth/native/authorize', {
      body: {
        platform: PLATFORM,
        redirect_uri: REDIRECT_URI,
        code_challenge: challenge,
        state,
      },
    })
    if (!authorized.data) throw new SignInError('Sakha is unreachable. Try again.')
    const back = await this.platform.browse(authorized.data.url, REDIRECT_URI)
    if (!back) throw new SignInError('Sign-in was cancelled.')
    const code = codeFrom(back, state)
    const device = await this.platform.vault.get('device')
    const { data } = await this.api.POST('/v1/auth/native/token', {
      body: { platform: PLATFORM, code, code_verifier: verifier, device_id: device },
    })
    if (!data) throw new SignInError('Sakha could not sign you in. Try again.')
    await this.platform.vault.set('refresh', data.refresh_token)
    await this.platform.vault.set('device', data.device_id)
    this.access = data.access_token
    this.adult = data.adult_confirmed
    return this.status()
  }

  async confirmAdult(): Promise<Status> {
    const { response } = await this.authed(() => this.api.POST('/v1/me/adult-confirmation'))
    if (response.ok) this.adult = true
    return this.status()
  }

  async capture(text: string): Promise<Schemas['DumpOut']> {
    const { data } = await this.authed(() =>
      this.api.POST('/v1/dumps', {
        body: { text, timezone: this.platform.timezone(), source: PLATFORM },
      }),
    )
    if (!data) throw new Error('Sakha could not save that. Try again.')
    return data
  }

  async signOut(): Promise<Status> {
    if (this.access) await this.api.POST('/v1/auth/logout')
    this.access = null
    this.adult = false
    await this.platform.vault.remove('refresh')
    return this.status()
  }

  /** Runs a call; if the access token expired while the app slept, refreshes once and retries. */
  private async authed<T extends { response: Response }>(call: () => Promise<T>): Promise<T> {
    const first = await call()
    if (first.response.status !== 401 || !(await this.refresh())) return first
    return call()
  }

  private async refresh(): Promise<boolean> {
    const stored = await this.platform.vault.get('refresh')
    this.access = null
    if (!stored) return false
    const { data, response } = await this.api.POST('/v1/auth/native/refresh', {
      body: { refresh_token: stored },
    })
    if (!data) {
      if (response.status === 401) await this.platform.vault.remove('refresh')
      return false
    }
    await this.platform.vault.set('refresh', data.refresh_token)
    this.access = data.access_token
    return true
  }
}
