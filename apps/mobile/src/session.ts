import {
  type ApiClient,
  type CloudSaid,
  clientId,
  cloudSpeech,
  cloudStream,
  createApi,
  type DeviceFile,
  hearWords,
  keepLink,
  type LegalPage,
  LiveVoice,
  legalPath,
  NOTICE_VERSION,
  type Schemas,
  sendVoice,
  type TalkEvents,
  TalkVoice,
  tomorrowMorning,
  uploadDocument,
  type VoiceClock,
  watchTurn,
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
  /** A fetch whose response body can be read while it arrives; React Native's own cannot. */
  streams: (request: Request) => Promise<Response>
  /** Opens the system's file picker for the types Sakha reads; null if cancelled. */
  pickFile: () => Promise<DeviceFile | null>
  saveDownload: (response: Response, name: string) => Promise<string>
  shareFile: (uri: string, mime: string) => Promise<void>
  /** Deletes every download kept in the app's cache. */
  clearDownloads: () => Promise<void>
  /** The bytes of a file on the device, read when it is sent. */
  readFile: (uri: string) => Promise<Uint8Array>
  /** Opens a WebSocket with these headers on its upgrade; React Native's takes them. */
  socket: (url: string, headers: Record<string, string>) => WebSocket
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
const AGAIN_MS = 800
const OUTBOX = 'outbox'
const ADULT = 'adult' // that the person confirmed 18+, for a start with no connection
/** Said when Sakha's notice of who reads what is newer than the one this app shows. */
export const NEWER_NOTICE =
  'Sakha has a new notice of who reads what. Install the new version of the app to read it.'
/** The live voice socket for spoken turns (docs/architecture/live-voice.md), while it is tried:
 * on when this phone's store has it set to `on` (Settings, Voice), off by default, as the web's
 * local storage key of the same name. */
export const LIVE_KEY = 'pa-sakha-live'
/** Talking over Sakha stops it (A-96), while it is tried: off unless this phone turns it on. */
export const BARGE_KEY = 'pa-sakha-barge'
/** Talk through the Live front (A-99, docs/architecture/talk.md): on unless this phone sets
 * it to `off` (Settings, Voice), when Live is the pill of turns sent one by one. */
export const TALK_KEY = 'pa-sakha-talk'

/** A capture written down on the phone before the network is tried (ADR 0031): it carries
 * the id it will be sent with, so sending it twice is still one capture (ADR 0030). */
export type Kept = { id: string; text: string; timezone: string }

export class SignInError extends Error {}

export function base64url(bytes: Uint8Array): string {
  let binary = ''
  for (const byte of bytes) binary += String.fromCharCode(byte)
  return btoa(binary).replaceAll('+', '-').replaceAll('/', '_').replace(/=+$/, '')
}

function queryFrom(url: string): Map<string, string> {
  // By hand: React Native's URL has no working searchParams.
  return new Map(
    (url.split('?')[1] ?? '')
      .split('#')[0]
      ?.split('&')
      .map((pair) => pair.split('=').map((part) => decodeURIComponent(part.replaceAll('+', ' '))))
      .map(([key = '', value = '']) => [key, value] as const),
  )
}

/** The code on the redirect, only when it carries our state. */
export function codeFrom(url: string, expectedState: string): string {
  const query = queryFrom(url)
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
  /** A sign-in is stored and Sakha could not be asked whether it still holds: the app opens
   * on it, so what is typed is kept until Sakha is reached (report 29, C2). */
  private unconfirmed = false
  private sending: Promise<number> | null = null
  private refusedBack: string[] = []
  /** Called when the API refuses the stored sign-in, so the screen can go to sign-in. */
  onSignedOut: (() => void) | null = null
  private refreshing: Promise<boolean> | null = null
  private outbox: Promise<unknown> = Promise.resolve()

  constructor(
    private readonly baseUrl: string,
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

  /** The address of a page the API serves to anyone, such as the privacy policy. */
  legalUrl(name: LegalPage): string {
    return `${this.baseUrl}${legalPath(name)}`
  }

  status(): Status {
    const signedIn = this.access !== null || this.unconfirmed
    return { signedIn, adult: signedIn && this.adult }
  }

  /** On launch: trade the stored refresh token for an access token, if there is one. With
   * no connection that cannot be done, and a stored sign-in still opens the app. */
  async restore(): Promise<Status> {
    try {
      if (await this.refresh()) {
        const { data } = await this.api.GET('/v1/me')
        this.adult = data?.adult_confirmed ?? false
        if (this.adult) await this.platform.vault.set(ADULT, '1')
      }
    } catch {
      if (await this.platform.vault.get('refresh')) {
        this.unconfirmed = true
        this.adult = (await this.platform.vault.get(ADULT)) === '1'
      }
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
    if (this.adult) await this.platform.vault.set(ADULT, '1')
    return this.status()
  }

  async confirmAdult(): Promise<Status> {
    const { response } = await this.authed(() =>
      this.api.POST('/v1/me/adult-confirmation', { body: { notice_version: NOTICE_VERSION } }),
    )
    if (response.status === 409) throw new Error(NEWER_NOTICE)
    if (!response.ok) throw new Error('Sakha could not save that. Try again.')
    this.adult = true
    await this.platform.vault.set(ADULT, '1')
    return this.status()
  }

  /** Keeps what the person wrote. Null when Sakha could not be reached: the capture is then
   * kept on the phone, in the Keystore-backed store, and `flush` sends it later. */
  async capture(text: string): Promise<Schemas['DumpOut'] | null> {
    const kept = { id: clientId(), text, timezone: this.platform.timezone() }
    await this.change((all) => [...all, kept]) // written down before the network is tried
    let answer = await this.deliver(kept)
    if (!answer) {
      await this.wait(AGAIN_MS)
      answer = await this.deliver(kept)
    }
    if (!answer) return null
    await this.change((all) => all.filter((one) => one.id !== kept.id))
    // Refused for good: the words stay in the box on the screen, not in the outbox.
    if (!answer.data) throw new Error('Sakha could not save that. Try again.')
    return answer.data
  }

  /** Captures kept on the phone because Sakha could not be reached, oldest first. */
  async waiting(): Promise<Kept[]> {
    try {
      const kept: unknown = JSON.parse((await this.platform.vault.get(OUTBOX)) ?? '[]')
      return Array.isArray(kept) ? (kept as Kept[]) : []
    } catch {
      return []
    }
  }

  /** Sends what was kept, oldest first, and stops at the first that gets no answer. Says how
   * many still wait, and gives back the words of any the API refused for good, so the screen
   * can put them in front of the person instead of dropping them. */
  async flush(): Promise<{ waiting: number; refused: string[] }> {
    const waiting = await this.sendKept()
    const refused = this.refusedBack
    this.refusedBack = []
    return { waiting, refused }
  }

  /** Sends what was kept, from any screen (Home does it on launch and whenever the app
   * comes back in front), one sending at a time; says how many still wait. The words of any
   * the API refused wait here for the next `flush`, which puts them back in Today's box. */
  sendKept(): Promise<number> {
    this.sending ??= this.sendAll().finally(() => {
      this.sending = null
    })
    return this.sending
  }

  private async sendAll(): Promise<number> {
    for (const kept of await this.waiting()) {
      const answer = await this.deliver(kept)
      if (!answer) break
      await this.change((all) => all.filter((one) => one.id !== kept.id))
      if (!answer.data) this.refusedBack.push(kept.text)
    }
    return (await this.waiting()).length
  }

  /** Sends one kept capture. Null when nobody answered or the API was down or busy, which
   * is when it stays kept; anything else is the API's final word on it. */
  private async deliver(kept: Kept) {
    try {
      const answer = await this.authed(() =>
        this.api.POST('/v1/dumps', {
          body: { text: kept.text, timezone: kept.timezone, source: PLATFORM, id: kept.id },
        }),
      )
      const status = answer.response.status
      return status >= 500 || status === 429 ? null : answer
    } catch {
      return null
    }
  }

  /** One change to the kept captures at a time: a read and a write that overlap lose one. */
  private change(edit: (kept: Kept[]) => Kept[]): Promise<void> {
    const done = this.outbox.then(async () => {
      const next = edit(await this.waiting())
      if (next.length) await this.platform.vault.set(OUTBOX, JSON.stringify(next))
      else await this.platform.vault.remove(OUTBOX)
    })
    this.outbox = done.catch(() => {})
    return done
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
      uploadDocument(this.api, this.sendable(file), file.name, mine, this.platform.timezone()),
    )
    if (result.response.status === 415)
      throw new Error('PDF, Word, text or Markdown files for now.')
    if (result.response.status === 413) throw new Error('Files up to 10 MB for now.')
    return need(result)
  }

  /** Files and saved pages the person kept, newest first. */
  async documents(): Promise<Schemas['DocumentOut'][]> {
    return need(await this.authed(() => this.api.GET('/v1/documents')))
  }

  /** Sends a private download through the system share sheet. */
  async shareDownload(path: string, name: string, mime: string): Promise<void> {
    const url = `${this.baseUrl}${path}`
    const { response } = await this.authed(async () => ({
      response: await this.platform.streams(
        new Request(url, {
          headers: this.access ? { Authorization: `Bearer ${this.access}` } : {},
        }),
      ),
    }))
    if (!response.ok) {
      let detail: unknown
      try {
        detail = ((await response.json()) as { detail?: unknown }).detail
      } catch {}
      throw new Error(typeof detail === 'string' ? detail : failure(response))
    }
    // Android ends the share sheet before the receiving app has read the file, so the file stays
    // in the app's cache until the next download, or until sharing fails.
    await this.platform.clearDownloads()
    const uri = await this.platform.saveDownload(response, name)
    try {
      await this.platform.shareFile(uri, mime)
    } catch (error) {
      await this.platform.clearDownloads()
      throw error
    }
  }

  async deleteDocument(id: string): Promise<void> {
    const params = { path: { document_id: id } }
    const result = await this.authed(() =>
      this.api.DELETE('/v1/documents/{document_id}', { params }),
    )
    if (!result.response.ok) throw new Error(failure(result.response))
  }

  /** Keeps a snapshot of the page at `url` as a visitor reads it; someone else's words, so
   * never sorted (ADR 0025). The API's reason comes back when it cannot be kept. */
  async keepLink(url: string): Promise<Schemas['StoredOut']> {
    const result = await this.authed(() => keepLink(this.api, url))
    const detail = (result.error as { detail?: unknown } | undefined)?.detail
    if (!result.response.ok && typeof detail === 'string') throw new Error(detail)
    return need(result)
  }

  /** The conversation, oldest first: what the person said, Sakha's replies, and rituals. */
  async conversation(before?: string): Promise<Schemas['MessageOut'][]> {
    const params = { query: before ? { before } : {} }
    return need(await this.authed(() => this.api.GET('/v1/chat', { params })))
  }

  /** A 409 means this reply already has a report. */
  async reportReply(messageId: string, body: Schemas['ReportIn']): Promise<string | null> {
    const params = { path: { message_id: messageId } }
    const result = await this.authed(() =>
      this.api.POST('/v1/chat/{message_id}/report', { params, body }),
    )
    if (result.response.status === 409) return null
    if (result.response.status === 404) throw new Error('Reply not found.')
    return need(result).id
  }

  async withdrawReplyReport(messageId: string): Promise<void> {
    const params = { path: { message_id: messageId } }
    const result = await this.authed(() =>
      this.api.DELETE('/v1/chat/{message_id}/report', { params }),
    )
    if (result.response.status === 404) throw new Error('Report not found.')
    if (!result.response.ok) throw new Error(failure(result.response))
  }

  /** A note for the people who make Sakha (ADR 0039): the HTTP status, 204 when sent. */
  async tellTheTeam(text: string): Promise<number> {
    const result = await this.authed(() => this.api.POST('/v1/me/feedback', { body: { text } }))
    return result.response.status
  }

  /** How much of the spoken reply to the person's message `saidId` they heard before they
   * talked over it or stopped it: the reply's words as read aloud, up to there. Kept with the
   * reply; a reply not found, or words the server does not take for its own, are let go. */
  async heard(saidId: string, said: string): Promise<void> {
    const params = { path: { said_id: saidId } }
    await this.authed(() => this.api.POST('/v1/chat/{said_id}/heard', { params, body: { said } }))
  }

  /** One chat turn, streamed: `show` gets the reply as far as it has been written, and the
   * turn returned replaces it. A reply held while every model is busy comes later as a
   * `chat:late` message in the conversation, and so does the answer to a turn that broke
   * (null). When the stream cannot be opened or read to its end, the message goes to the
   * plain route under the same id, which starts no second turn (ADR 0030). Words sent again
   * after a failure pass the `id` they had, for the same reason. `spoken`: the reply is read
   * aloud, so Sakha answers in a few short sentences with no list or markdown. */
  async say(
    text: string,
    show: (written: string) => void = () => {},
    id: string = clientId(),
    spoken = false,
  ): Promise<Schemas['TurnOut'] | null> {
    const body = { text, timezone: this.platform.timezone(), id, spoken }
    const opened = await this.authed(() =>
      this.api.POST('/v1/chat/stream', { body, parseAs: 'stream', fetch: this.platform.streams }),
    ).catch(() => null)
    if (opened && !opened.response.ok) throw new Error(failure(opened.response))
    if (opened?.data) {
      try {
        return await watchTurn(opened.data, show)
      } catch {
        show('')
      }
    }
    await this.wait(AGAIN_MS)
    return need(await this.authed(() => this.api.POST('/v1/chat', { body })))
  }

  /** A file Expo's fetch can send: it takes a part's `bytes()` and refuses one with only a `uri`
   * ("Unsupported FormDataPart implementation"). */
  private sendable(file: DeviceFile): DeviceFile {
    return { ...file, bytes: file.bytes ?? (() => this.platform.readFile(file.uri)) }
  }

  /** Sends one recorded audio clip to `POST /v1/voice` and returns the recognized transcript
   * and chat turn. The audio is never stored by the server (ADR 0035). */
  async voice(file: DeviceFile, id: string = clientId()): Promise<Schemas['VoiceOut']> {
    const result = await this.authed(() =>
      sendVoice(this.api, this.sendable(file), this.platform.timezone(), id),
    )
    refuseClip(result.response.status)
    return need(result)
  }

  /** Only the words of one clip (`POST /v1/voice/words`), no turn: for answering an open card,
   * whose id has the server match the words to one of its options (`choice`). */
  async words(file: DeviceFile, questionId?: string): Promise<Schemas['WordsOut']> {
    const result = await this.authed(() => hearWords(this.api, this.sendable(file), questionId))
    refuseClip(result.response.status)
    return need(result)
  }

  /** The live voice socket (docs/architecture/live-voice.md) unless this phone turned it off
   * (`LIVE_KEY`; on by default since 2026-11-04, report 48 D15: the founder's first test ran
   * the clip path), else null; nothing is opened until an utterance begins. The upgrade carries
   * the access token as the API calls do, and one closed for an expired token (4401) is opened
   * again after a refresh. */
  async live(): Promise<LiveVoice | null> {
    if ((await this.platform.vault.get(LIVE_KEY)) === 'off') return null
    return new LiveVoice({
      url: `${this.baseUrl.replace(/^http/, 'ws')}/v1/voice/live`,
      timezone: this.platform.timezone(),
      // Read at each opening, so one opened after a refresh carries the new token; with none
      // the server answers 4401 and the refresh below runs.
      open: (url) => this.platform.socket(url, { Authorization: `Bearer ${this.access ?? ''}` }),
      refresh: async () => {
        if (!(await this.refresh())) throw new Error('Signed out. Sign in again.')
      },
    })
  }

  /** Talk through the Live front (A-99), unless this phone turned it off (`TALK_KEY`); the
   * socket opens when `start` is called. Its upgrade carries the access token, read at each
   * opening, and one closed for an expired token is opened again after a refresh. */
  async talk(events: TalkEvents): Promise<TalkVoice | null> {
    if ((await this.platform.vault.get(TALK_KEY)) === 'off') return null
    return new TalkVoice(
      {
        url: `${this.baseUrl.replace(/^http/, 'ws')}/v1/voice/talk`,
        timezone: this.platform.timezone(),
        open: (url) => this.platform.socket(url, { Authorization: `Bearer ${this.access ?? ''}` }),
        refresh: async () => {
          if (!(await this.refresh())) throw new Error('Signed out. Sign in again.')
        },
      },
      events,
    )
  }

  /** Where the player opens one Talk turn's voice, with the sign-in. */
  talkAudio(path: string): { uri: string; headers: Record<string, string> } {
    return {
      uri: `${this.baseUrl}${path}`,
      headers: { Authorization: `Bearer ${this.access ?? ''}` },
    }
  }

  /** Whether talking over Sakha stops it on this phone (`BARGE_KEY`). */
  async bargeIn(): Promise<boolean> {
    return (await this.platform.vault.get(BARGE_KEY)) === 'on'
  }

  /** How long a spoken turn's stages took, sent with no words in it (report 43, step 1). */
  timings(clock: VoiceClock): void {
    clock.send(this.api)
  }

  /** One sentence said by `POST /v1/voice/speech`, the server's voice (report 36, step 3); a
   * sentence the person waits on is streamed as it is made (report 43, step 4): the player opens
   * the address with the access token. */
  async cloudSpeech(text: string, signal?: AbortSignal, waiting = false): Promise<CloudSaid> {
    if (!waiting) return cloudSpeech(this.api, text, signal)
    const got = await cloudStream(this.api, text, signal)
    if (!got.url) return got.off ? got : cloudSpeech(this.api, text, signal)
    return {
      ...got,
      url: `${this.baseUrl}${got.url}`,
      headers: { Authorization: `Bearer ${this.access ?? ''}` },
    }
  }

  /** Actions waiting for the person's approval (ADR 0010). */
  async approvals(): Promise<Schemas['ActionCard'][]> {
    return need(await this.authed(() => this.api.GET('/v1/approvals')))
  }

  /** Approves or rejects one waiting action, and says how it ended: `executed`, `failed`
   * or `denied` (rejected, or expired since it was asked). */
  async decide(approvalId: string, approve: boolean): Promise<string> {
    const params = { path: { approval_id: approvalId } }
    const body = { approve, timezone: this.platform.timezone() }
    const result = await this.authed(() =>
      this.api.POST('/v1/approvals/{approval_id}', { params, body }),
    )
    if (!result.response.ok || !result.data) throw new Error(failure(result.response))
    return result.data.status
  }

  /** What Sakha asked instead of guessing (ADR 0028). */
  async questions(): Promise<Schemas['QuestionCard'][]> {
    return need(await this.authed(() => this.api.GET('/v1/questions')))
  }

  /** The work Sakha does beside the conversation (report 52 section 4): a turn queued behind
   * the person's others or run on past Talk's cap, and what it said once done. */
  async tasks(): Promise<Schemas['TaskOut'][]> {
    return need(await this.authed(() => this.api.GET('/v1/tasks')))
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

  /** "Not now" on a waiting card (A-60); returns when it comes back. */
  async later(kind: Schemas['LaterIn']['kind'], id: string): Promise<string> {
    const body = { kind, id }
    return need(await this.authed(() => this.api.POST('/v1/inbox/later', { body }))).until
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

  /** What Sakha knows: the first facts of each domain with its total, and guesses waiting
   * for the person. */
  async knowledge(): Promise<Schemas['KnowledgeOut']> {
    return need(await this.authed(() => this.api.GET('/v1/memory')))
  }

  /** The person's facts that match `q`, best first, as a chat turn finds them. */
  async searchKnowledge(q: string): Promise<Schemas['FactView'][]> {
    return need(
      await this.authed(() => this.api.GET('/v1/memory/search', { params: { query: { q } } })),
    )
  }

  /** A domain's facts from `offset` on, in the largest page the API gives. */
  async factsIn(domain: string, offset: number): Promise<Schemas['FactView'][]> {
    const query = { domain, offset, limit: 500 }
    return need(await this.authed(() => this.api.GET('/v1/memory/facts', { params: { query } })))
  }

  /** Days Sakha kept, newest first. Both cursor fields name the last day on the prior page. */
  async episodes(
    limit = 100,
    before?: Pick<Schemas['EpisodeView'], 'day' | 'id'>,
  ): Promise<Schemas['EpisodeView'][]> {
    const query = { limit, ...(before ? { before_day: before.day, before_id: before.id } : {}) }
    return need(await this.authed(() => this.api.GET('/v1/memory/episodes', { params: { query } })))
  }

  async correctEpisode(id: string, change: Schemas['EpisodeChange']): Promise<void> {
    const params = { path: { episode_id: id } }
    need(
      await this.authed(() =>
        this.api.PATCH('/v1/memory/episodes/{episode_id}', { params, body: change }),
      ),
    )
  }

  async deleteEpisode(id: string): Promise<void> {
    const params = { path: { episode_id: id } }
    const result = await this.authed(() =>
      this.api.DELETE('/v1/memory/episodes/{episode_id}', { params }),
    )
    if (!result.response.ok) throw new Error(failure(result.response))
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

  /** Give Google consent in the browser, then finish on this signed-in phone. */
  async connectCalendar(): Promise<void> {
    const { url } = need(await this.authed(() => this.api.POST('/v1/connectors/google/handoff')))
    const back = await this.platform.browse(url, REDIRECT_URI)
    if (!back) return
    const query = queryFrom(back)
    if (query.get('calendar') === 'declined')
      throw new Error('Google Calendar access was declined. Nothing was connected.')
    const code = query.get('calendar_finish')
    if (query.get('calendar') !== 'pending' || !code)
      throw new Error('Google Calendar could not be connected. Start again.')
    const result = await this.authed(() =>
      this.api.POST('/v1/connectors/google/handoff/finish', { body: { code } }),
    )
    if (!result.response.ok)
      throw new Error(
        'This calendar request could not be finished for this account. It may belong to another account or have expired. Start again from this phone.',
      )
  }

  async calendarStatus(): Promise<Schemas['ConnectorOut'] | null> {
    const list = need(await this.authed(() => this.api.GET('/v1/connectors')))
    return list.find((connector) => connector.provider === 'google_calendar') ?? null
  }

  async disconnectCalendar(): Promise<void> {
    const result = await this.authed(() => this.api.DELETE('/v1/connectors/google'))
    if (!result.response.ok) throw new Error(failure(result.response))
  }

  async saveSettings(settings: Schemas['SettingsIn']): Promise<Schemas['SettingsIn']> {
    return need(await this.authed(() => this.api.PUT('/v1/me/settings', { body: settings })))
  }

  async securityLog(): Promise<Schemas['SecurityOut']> {
    return need(await this.authed(() => this.api.GET('/v1/me/security')))
  }

  async debugSharing(): Promise<Schemas['SharingOut']> {
    return need(await this.authed(() => this.api.GET('/v1/me/debug')))
  }

  async shareForDebugging(): Promise<Schemas['SharingOut']> {
    return need(await this.authed(() => this.api.POST('/v1/me/debug', { body: { days: 7 } })))
  }

  async stopDebugSharing(): Promise<Schemas['SharingOut']> {
    return need(await this.authed(() => this.api.DELETE('/v1/me/debug')))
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

  /** `deliberate` is sent from the step that showed a sensitive fact in full (A-61). */
  async confirm(factId: string, deliberate = false): Promise<void> {
    const params = { path: { fact_id: factId } }
    const result = await this.authed(() =>
      this.api.POST('/v1/memory/facts/{fact_id}/confirm', { params, body: { deliberate } }),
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
    try {
      // Through `authed`: an access token that expired while the app was idle is renewed,
      // or the API never ends this device's sign-in.
      await this.authed(() => this.api.POST('/v1/auth/logout'))
    } catch {
      // No connection: this phone still lets go of the sign-in and of what it kept.
    }
    await this.letGo()
    return this.status()
  }

  /** Deletes the account and everything Sakha holds for the person, then lets go of the
   * sign-in and of what this phone kept. Throws when the API did not delete it, and then
   * nothing here is changed. */
  async deleteAccount(): Promise<Status> {
    const result = await this.authed(() => this.api.DELETE('/v1/me'))
    if (!result.response.ok) throw new Error(failure(result.response))
    await this.letGo()
    return this.status()
  }

  /** Lets go of the sign-in and of everything this phone kept under it. */
  private async letGo(): Promise<void> {
    this.access = null
    this.refusedBack = []
    this.adult = false
    this.unconfirmed = false
    await this.platform.vault.remove('refresh')
    await this.platform.vault.remove(ADULT)
    await this.platform.vault.remove(OUTBOX)
    await this.platform.clearDownloads() // the last export or document shared from here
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
      if (response.status === 401) {
        // The session is over, and the next person to sign in may be someone else: what
        // was kept unsent goes with it rather than into their account.
        await this.letGo()
        this.onSignedOut?.()
        return false
      }
      // The API is down or busy (a 502 behind Funnel, a 429): the sign-in still stands, so
      // the app opens on what it kept and is not sent back to signing in.
      throw new Error(failure(response))
    }
    await this.platform.vault.set('refresh', data.refresh_token)
    this.access = data.access_token
    this.unconfirmed = false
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

/** What the person is told when a clip is refused. */
function refuseClip(status: number): void {
  if (status === 413) throw new Error('The recording is over 2 MB.')
  if (status === 415) throw new Error('That recording could not be read.')
  if (status === 422) throw new Error('Nothing was heard. Try speaking again.')
  if (status === 429) throw new Error("Today's limit is reached.")
  if (status === 503) throw new Error('Voice is not available right now. Type below instead.')
}
