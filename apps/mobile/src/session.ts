import {
  type ApiClient,
  createApi,
  type DeviceFile,
  type Schemas,
  sendOnce,
  tomorrowMorning,
  uploadDocument,
} from '@pa-sakha/ts-core'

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
  /** Opens the system's file picker for the types Sakha reads; null if cancelled. */
  pickFile: () => Promise<DeviceFile | null>
}

export type Status = { signedIn: boolean; adult: boolean }
export type Today = {
  rituals: Schemas['RitualOut'][]
  items: Schemas['ItemOut'][]
  events: Schemas['CalendarEventOut'][]
}
export type ItemAction = 'done' | 'snooze' | 'drop'

const SORTING_FOR_MS = 60_000
const POLL_MS = 600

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
  private refreshing: Promise<boolean> | null = null

  constructor(
    baseUrl: string,
    private readonly platform: Platform,
    fetchImpl?: typeof fetch,
    private readonly wait = (ms: number) => new Promise<void>((done) => setTimeout(done, ms)),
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
    // A dropped connection sends the same id again, so it is still one capture (ADR 0030).
    const { data } = await sendOnce((id) =>
      this.authed(() =>
        this.api.POST('/v1/dumps', {
          body: { text, timezone: this.platform.timezone(), source: PLATFORM, id },
        }),
      ),
    )
    if (!data) throw new Error('Sakha could not save that. Try again.')
    return data
  }

  /** Waits while the dump is being sorted into items, up to a minute. */
  async settle(dump: Schemas['DumpOut']): Promise<Schemas['DumpOut']> {
    let current = dump
    const deadline = Date.now() + SORTING_FOR_MS
    while (current.status === 'queued' && Date.now() < deadline) {
      await this.wait(POLL_MS)
      const path = { event_id: current.id }
      current = need(
        await this.authed(() => this.api.GET('/v1/dumps/{event_id}', { params: { path } })),
      )
    }
    return current
  }

  /** A file the person chooses to keep (ADR 0025), or null if they backed out. */
  pick(): Promise<DeviceFile | null> {
    return this.platform.pickFile()
  }

  /** Keeps a file. `mine`: the person wrote it, so it is sorted like a dump; anyone else's
   * is only read in chat, as someone else's words. */
  async keep(file: DeviceFile, mine: boolean): Promise<Schemas['StoredOut']> {
    const result = await this.authed(() =>
      uploadDocument(this.api, file, file.name, mine, this.platform.timezone()),
    )
    if (result.response.status === 415)
      throw new Error('PDF, Word, text or Markdown files for now.')
    if (result.response.status === 413) throw new Error('Files up to 10 MB for now.')
    return need(result)
  }

  /** The conversation, oldest first: what the person said, Sakha's replies, and rituals. */
  async conversation(): Promise<Schemas['MessageOut'][]> {
    return need(await this.authed(() => this.api.GET('/v1/chat')))
  }

  /** One chat turn. A reply held while every model is busy comes later as a `chat:late`
   * message in the conversation. */
  async say(text: string): Promise<Schemas['TurnOut']> {
    return need(
      await sendOnce((id) => {
        const body = { text, timezone: this.platform.timezone(), id }
        return this.authed(() => this.api.POST('/v1/chat', { body }))
      }),
    )
  }

  /** Actions waiting for the person's approval (ADR 0010). */
  async approvals(): Promise<Schemas['ActionCard'][]> {
    return need(await this.authed(() => this.api.GET('/v1/approvals')))
  }

  async decide(approvalId: string, approve: boolean): Promise<void> {
    const params = { path: { approval_id: approvalId } }
    const body = { approve, timezone: this.platform.timezone() }
    const result = await this.authed(() =>
      this.api.POST('/v1/approvals/{approval_id}', { params, body }),
    )
    if (!result.response.ok) throw new Error(failure(result.response))
  }

  /** What Sakha asked instead of guessing (ADR 0028). */
  async questions(): Promise<Schemas['QuestionCard'][]> {
    return need(await this.authed(() => this.api.GET('/v1/questions')))
  }

  /** Answers or skips one question. What the person picked is their next message, so
   * Sakha's reply comes back with it; null when the card was skipped or already closed. */
  async answer(
    questionId: string,
    chosen: string[],
    other: string | null,
    skip = false,
  ): Promise<Schemas['TurnOut'] | null> {
    const body = {
      answers: [{ id: questionId, chosen, other, skip }],
      timezone: this.platform.timezone(),
    }
    const out = need(await this.authed(() => this.api.POST('/v1/questions/answers', { body })))
    return out.turn ?? null
  }

  /** Everything that waits for the person: questions, approvals, facts to confirm. */
  async inbox(): Promise<Schemas['InboxOut']> {
    return need(await this.authed(() => this.api.GET('/v1/inbox')))
  }

  /** What Sakha sees, was told, and does not look at (ADR 0029). */
  async coverage(): Promise<Schemas['CoverageLine'][]> {
    return need(await this.authed(() => this.api.GET('/v1/memory/coverage')))
  }

  /** Today's rituals, every open item, and the day's calendar (empty until connected). */
  async today(): Promise<Today> {
    const [rituals, items, events] = await Promise.all([
      this.authed(() => this.api.GET('/v1/rituals/today')),
      this.authed(() => this.api.GET('/v1/items')),
      this.authed(() => this.api.GET('/v1/calendar/today')),
    ])
    return { rituals: need(rituals), items: need(items), events: need(events) }
  }

  /** "Delete what I said": the capture, its items, and memories only it supported. */
  async forget(dumpId: string): Promise<Schemas['DeletedOut']> {
    const params = { path: { event_id: dumpId } }
    return need(await this.authed(() => this.api.DELETE('/v1/dumps/{event_id}', { params })))
  }

  async act(itemId: string, action: ItemAction, now: Date = new Date()): Promise<void> {
    const params = { path: { item_id: itemId } }
    const result = await this.authed(() => {
      if (action === 'snooze') {
        const body = { until: tomorrowMorning(now) }
        return this.api.POST('/v1/items/{item_id}/snooze', { params, body })
      }
      if (action === 'done') return this.api.POST('/v1/items/{item_id}/done', { params })
      return this.api.POST('/v1/items/{item_id}/drop', { params })
    })
    if (!result.response.ok) throw new Error(failure(result.response))
  }

  async accept(ritualId: string): Promise<void> {
    const params = { path: { ritual_id: ritualId } }
    const result = await this.authed(() =>
      this.api.POST('/v1/rituals/{ritual_id}/accept', { params }),
    )
    if (!result.response.ok) throw new Error(failure(result.response))
  }

  /** What Sakha knows: active facts by domain, and guesses waiting for the person. */
  async knowledge(): Promise<Schemas['KnowledgeOut']> {
    return need(await this.authed(() => this.api.GET('/v1/memory')))
  }

  /** The onboarding interview: its questions, and whether it is done. */
  async interview(): Promise<Schemas['InterviewOut']> {
    return need(await this.authed(() => this.api.GET('/v1/onboarding')))
  }

  /** Saves the answers (and so the ritual times) and makes the first plan. */
  async onboard(answers: Schemas['Answers']): Promise<Schemas['WelcomeOut']> {
    const body = { timezone: this.platform.timezone(), answers }
    return need(await this.authed(() => this.api.POST('/v1/onboarding', { body })))
  }

  /** Ritual times, quiet hours and the rest of the person's settings; null until onboarding
   * has saved them (the API answers 404). */
  async settings(): Promise<Schemas['SettingsIn'] | null> {
    const result = await this.authed(() => this.api.GET('/v1/me/settings'))
    if (result.response.status === 404) return null
    return need(result)
  }

  /** What Sakha did on the person's behalf: every tool call, with its outcome (ADR 0010). */
  async audit(): Promise<Schemas['AuditOut'][]> {
    return need(await this.authed(() => this.api.GET('/v1/audit')))
  }

  /** The compiled pages Sakha reads before it answers, rebuilt from the facts. */
  async pages(): Promise<Schemas['PageOut'][]> {
    return need(await this.authed(() => this.api.GET('/v1/memory/pages')))
  }

  /** The words a fact came from, and its history. */
  async why(factId: string): Promise<Schemas['Why']> {
    const params = { path: { fact_id: factId } }
    return need(await this.authed(() => this.api.GET('/v1/memory/facts/{fact_id}/why', { params })))
  }

  async correct(factId: string, value: string): Promise<void> {
    const params = { path: { fact_id: factId } }
    const result = await this.authed(() =>
      this.api.PATCH('/v1/memory/facts/{fact_id}', { params, body: { value } }),
    )
    if (!result.response.ok) throw new Error(failure(result.response))
  }

  async confirm(factId: string): Promise<void> {
    const params = { path: { fact_id: factId } }
    const result = await this.authed(() =>
      this.api.POST('/v1/memory/facts/{fact_id}/confirm', { params }),
    )
    if (!result.response.ok) throw new Error(failure(result.response))
  }

  /** Deletes the fact for good (ADR 0021): Sakha no longer knows it. */
  async deleteFact(factId: string): Promise<void> {
    const params = { path: { fact_id: factId } }
    const result = await this.authed(() =>
      this.api.DELETE('/v1/memory/facts/{fact_id}', { params }),
    )
    if (!result.response.ok) throw new Error(failure(result.response))
  }

  async signOut(): Promise<Status> {
    if (this.access) await this.api.POST('/v1/auth/logout')
    this.access = null
    this.adult = false
    await this.platform.vault.remove('refresh')
    return this.status()
  }

  /** Runs a call; if the access token expired while the app slept, refreshes once and retries.
   * Calls that fail together share one refresh: refresh tokens rotate, so a second refresh
   * with the old token would be refused and sign the person out. */
  private async authed<T extends { response: Response }>(call: () => Promise<T>): Promise<T> {
    const sent = this.access
    const first = await call()
    if (first.response.status !== 401) return first
    const renewed = (this.access !== null && this.access !== sent) || (await this.refresh())
    return renewed ? call() : first
  }

  private refresh(): Promise<boolean> {
    this.refreshing ??= this.rotate().finally(() => {
      this.refreshing = null
    })
    return this.refreshing
  }

  private async rotate(): Promise<boolean> {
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

function failure(response: Response): string {
  if (response.status === 401) return 'Signed out. Sign in again.'
  return response.status >= 500 || response.status === 0
    ? 'Sakha is unreachable. Try again.'
    : `Sakha refused that (${response.status}).`
}

function need<T>(result: { data?: T; response: Response }): T {
  if (result.data === undefined) throw new Error(failure(result.response))
  return result.data
}
