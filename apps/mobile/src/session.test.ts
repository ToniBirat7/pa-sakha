import { createHash } from 'node:crypto'
import { NOTICE_VERSION, type Schemas } from '@pa-sakha/ts-core'
import {
  BARGE_KEY,
  base64url,
  codeFrom,
  LIVE_KEY,
  NEWER_NOTICE,
  type Platform,
  REDIRECT_URI,
  Session,
  SignInError,
} from './session'

type Call = {
  method: string
  path: string
  query: string
  body: Record<string, unknown> | null
  auth: string | null
}

const TURN = { reply: 'Pay rent first.', disclosure: null, held: false }

/** A fake API: WorkOS sign-in through our broker, refresh rotation, 18+, dumps. */
function fakeApi() {
  const calls: Call[] = []
  const state = {
    access: 'access-1',
    refresh: 'refresh-1',
    adult: false,
    notice: NOTICE_VERSION, // the server's notice of who reads what
    expired: false,
    refreshes: 0,
    refreshDown: false, // the API behind Funnel answers 502 to a refresh
    loggedOut: 0,
    sortedAfter: 2,
    refusesFiles: false, // the API answers 415 to a type it does not read
    refusesExport: false,
    refusesDocumentDelete: false,
    documents: [
      {
        id: 'a1',
        name: 'plan.pdf',
        mime: 'application/pdf',
        pages: 2,
        mine: false,
        status: 'extracted',
        hidden_chars: 0,
        created_at: '2026-09-29T00:00:00Z',
      },
    ] as Schemas['DocumentOut'][],
    offline: false, // no answer at all
    refusesDumps: false, // the API answers 422
    streamCut: false, // a streamed turn's connection drops before the turn ends
    settings: null as Schemas['SettingsIn'] | null,
    refusesSettings: false,
    calendar: {
      provider: 'google_calendar',
      status: 'not_connected',
      synced_at: null,
    } as Schemas['ConnectorOut'],
    refusesCalendar: false,
    refusesCalendarFinish: false,
    security: {
      rotations: [{ at: '2026-10-19T09:00:00Z', finished: true }],
    } as Schemas['SecurityOut'],
    sharing: {
      sharing_until: null,
      captures: 0,
      reads: [],
      reports: [],
      report_reads: [],
    } as Schemas['SharingOut'],
    refusesDebug: false,
    items: [{ id: 'i1', title: 'Pay rent' }],
  }
  let authorizeState = ''
  const json = (status: number, body: unknown) =>
    new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
  const handle = async (request: Request): Promise<Response> => {
    const path = new URL(request.url).pathname
    const text = await request.text()
    const json_ = request.headers.get('content-type')?.includes('json')
    const body = text && json_ ? (JSON.parse(text) as Record<string, unknown>) : null
    const auth = request.headers.get('Authorization')
    calls.push({
      method: request.method,
      path,
      query: new URL(request.url).searchParams.toString(),
      body,
      auth,
    })
    const bearer = auth === `Bearer ${state.access}` && !state.expired
    const item = path.match(/^\/v1\/items\/([^/]+)\/(done|snooze|drop)$/)
    if (item) {
      if (!bearer) return json(401, {})
      if (item[1] === 'missing') return json(404, { detail: 'not found' })
      state.items = state.items.filter((i) => i.id !== item[1])
      return json(200, { id: item[1], status: item[2] })
    }
    if (path === '/v1/chat/stream') {
      if (!bearer) return json(401, {})
      const text = `event: text\ndata: ${JSON.stringify({ add: 'Pay rent' })}\n\n`
      const done = `event: done\ndata: ${JSON.stringify(TURN)}\n\n`
      return new Response(state.streamCut ? text : `${text}${done}`, {
        headers: { 'content-type': 'text/event-stream' },
      })
    }
    if (path === '/v1/chat') return bearer ? json(200, TURN) : json(401, {})
    if (path === '/v1/voice/speech/stream') {
      if (!bearer) return json(401, {})
      return json(201, { url: '/v1/voice/speech/stream/t1' })
    }
    if (path === '/v1/voice/speech') {
      if (!bearer) return json(401, {})
      return new Response('ID3 said', { headers: { 'content-type': 'audio/mpeg' } })
    }
    if (path === '/v1/voice/words') {
      if (!bearer) return json(401, {})
      return json(200, { transcript: 'dosro', language: 'nepali' })
    }
    if (path === '/v1/voice') {
      if (!bearer) return json(401, {})
      return json(200, {
        transcript: 'What first?',
        language: 'english',
        turn: TURN,
      })
    }
    if (path.match(/^\/v1\/chat\/[^/]+\/report$/)) {
      if (!bearer) return json(401, {})
      const messageId = path.split('/')[3]
      if (messageId === 'missing') return json(404, { detail: 'reply not found' })
      if (request.method === 'DELETE') {
        if (!state.sharing.reports.some((report) => report.message_id === messageId))
          return json(404, { detail: 'report not found' })
        state.sharing.reports = state.sharing.reports.filter(
          (report) => report.message_id !== messageId,
        )
        return new Response(null, { status: 204 })
      }
      if (state.sharing.reports.some((report) => report.message_id === messageId))
        return json(409, { detail: 'already reported' })
      state.sharing.reports.push({
        id: 'report-1',
        message_id: messageId ?? '',
        reason: String(body?.reason),
        at: '2026-10-20T09:00:00Z',
        crisis: false,
        read: false,
      })
      return json(201, { id: 'report-1' })
    }
    if (path === '/v1/export') {
      if (!bearer) return json(401, {})
      if (state.refusesExport) return json(422, { detail: 'Export is unavailable.' })
      return new Response('exported', { status: 200 })
    }
    if (path === '/v1/documents/a1/file')
      return bearer ? new Response('file bytes', { status: 200 }) : json(401, {})
    if (path === '/v1/audit') return bearer ? json(200, []) : json(401, {})
    if (path === '/v1/me' && request.method === 'DELETE')
      return bearer ? new Response(null, { status: 204 }) : json(401, {})
    if (path === '/v1/documents') {
      if (!bearer) return json(401, {})
      if (request.method === 'GET') return json(200, state.documents)
      if (state.refusesFiles) return json(415, { detail: 'unsupported' })
      const mine = /name="mine"\r\n\r\ntrue/.test(text)
      const stored = { id: 'a1', pages: 1, status: 'extracted', hidden_chars: 0 }
      return json(200, { ...stored, queued: mine, event_id: mine ? 'd1' : null })
    }
    if (path.startsWith('/v1/documents/') && request.method === 'DELETE') {
      if (!bearer) return json(401, {})
      if (state.refusesDocumentDelete) return json(422, { detail: 'refused' })
      state.documents = state.documents.filter((doc) => doc.id !== path.split('/').at(-1))
      return new Response(null, { status: 204 })
    }
    if (path === '/v1/links') {
      if (!bearer) return json(401, {})
      if (body?.url === 'http://10.0.0.1/') return json(422, { detail: 'Only public pages.' })
      const stored = { id: 'a2', pages: 1, status: 'extracted', hidden_chars: 0 }
      return json(200, { ...stored, queued: false, event_id: null })
    }
    if (path === '/v1/me/settings') {
      if (!bearer) return json(401, {})
      if (request.method === 'PUT') {
        if (state.refusesSettings) return json(422, { detail: 'settings refused' })
        state.settings = body as Schemas['SettingsIn']
        return json(200, state.settings)
      }
      return state.settings
        ? json(200, state.settings)
        : json(404, { detail: 'settings not found' })
    }
    if (path === '/v1/me/security') {
      return bearer ? json(200, state.security) : json(401, {})
    }
    if (path === '/v1/me/debug') {
      if (!bearer) return json(401, {})
      if (request.method === 'GET') return json(200, state.sharing)
      if (state.refusesDebug) return json(422, { detail: 'refused' })
      state.sharing =
        request.method === 'POST'
          ? { ...state.sharing, sharing_until: '2026-10-27T09:00:00Z' }
          : { ...state.sharing, sharing_until: null, captures: 0 }
      return json(200, state.sharing)
    }
    if (path === '/v1/connectors') {
      return bearer ? json(200, [state.calendar]) : json(401, {})
    }
    if (path === '/v1/connectors/google/handoff' && request.method === 'POST') {
      return bearer ? json(200, { url: 'http://web.test/calendar-handoff' }) : json(401, {})
    }
    if (path === '/v1/connectors/google/handoff/finish' && request.method === 'POST') {
      if (!bearer) return json(401, {})
      if (state.refusesCalendarFinish) return json(400, { detail: 'refused' })
      if (body?.code !== 'finish-code') return json(400, { detail: 'refused' })
      state.calendar = { ...state.calendar, status: 'connected', synced_at: null }
      return new Response(null, { status: 204 })
    }
    if (path === '/v1/connectors/google' && request.method === 'DELETE') {
      if (!bearer) return json(401, {})
      if (state.refusesCalendar) return json(422, { detail: 'refused' })
      state.calendar = { ...state.calendar, status: 'not_connected', synced_at: null }
      return new Response(null, { status: 204 })
    }
    if (path.startsWith('/v1/memory')) {
      if (!bearer) return json(401, {})
      if (path === '/v1/memory') return json(200, { groups: [], to_confirm: [] })
      if (path === '/v1/memory/pages') return json(200, [])
      if (path === '/v1/memory/facts') return json(200, [])
      if (path === '/v1/memory/episodes')
        return json(200, [
          {
            id: 'e1',
            day: '2026-10-12',
            quote: 'Visited Ama.',
            people: ['Ama'],
            places: [],
            feeling: null,
            sensitivity: 'normal',
            source_event_id: 'd1',
          },
        ])
      if (path.startsWith('/v1/memory/episodes/')) {
        if (path.endsWith('/refused')) return json(422, { detail: 'that day has not happened yet' })
        return request.method === 'DELETE'
          ? new Response(null, { status: 204 })
          : json(200, {
              id: 'e1',
              day: body?.day,
              quote: 'Visited Ama.',
              people: body?.people,
              places: body?.places,
              feeling: body?.feeling,
              sensitivity: 'normal',
              source_event_id: 'd1',
            })
      }
      if (path.endsWith('/why')) return json(200, { fact: {}, sources: [], history: [] })
      return request.method === 'DELETE' ? new Response(null, { status: 204 }) : json(200, {})
    }
    if (path.startsWith('/v1/rituals/') && path.endsWith('/accept')) {
      return bearer ? json(200, {}) : json(401, {})
    }
    if (path.startsWith('/v1/dumps/')) {
      if (!bearer) return json(401, {})
      if (request.method === 'DELETE') {
        return json(200, { items: 1, facts: 2, facts_kept: 1, people: 0 })
      }
      state.sortedAfter -= 1
      const status = state.sortedAfter > 0 ? 'queued' : 'done'
      return json(200, {
        id: 'd1',
        status,
        message: status === 'done' ? 'Sorted 1 item.' : 'Got it.',
      })
    }
    switch (path) {
      case '/v1/auth/native/authorize':
        authorizeState = String(body?.state)
        return json(200, { url: `https://auth.example/authorize?state=${authorizeState}` })
      case '/v1/auth/native/token':
        return json(200, {
          access_token: state.access,
          refresh_token: state.refresh,
          expires_at: '2026-09-28T00:00:00Z',
          device_id: '0192f0c0-0000-7000-8000-000000000001',
          adult_confirmed: state.adult,
        })
      case '/v1/auth/native/refresh': {
        if (state.refreshDown) return json(502, { detail: 'bad gateway' })
        if (body?.refresh_token !== state.refresh) return json(401, { detail: 'refresh refused' })
        state.refreshes += 1
        state.access = `${state.access}+`
        state.refresh = `${state.refresh}+`
        state.expired = false
        return json(200, {
          access_token: state.access,
          refresh_token: state.refresh,
          expires_at: '2026-09-28T00:00:00Z',
        })
      }
      case '/v1/me':
        return bearer ? json(200, { adult_confirmed: state.adult }) : json(401, {})
      case '/v1/me/adult-confirmation':
        if (!bearer) return json(401, {})
        // The notice of who reads what goes with the 18+ (ADR 0039).
        if (body?.notice_version !== state.notice) return json(409, { detail: 'notice_changed' })
        state.adult = true
        return new Response(null, { status: 204 })
      case '/v1/dumps':
        if (!bearer) return json(401, {})
        if (state.refusesDumps) return json(422, { detail: 'refused' })
        return json(202, { id: 'd1', status: 'queued', message: 'Got it.' })
      case '/v1/rituals/today':
        return bearer
          ? json(200, [
              {
                id: 'r1',
                kind: 'morning',
                local_day: '2026-09-29',
                priorities: [{ item_id: 'i1', title: 'Pay rent', why: 'due today' }],
                status: 'sent',
                text: 'Good morning.',
              },
            ])
          : json(401, {})
      case '/v1/calendar/today':
        return bearer
          ? json(200, [
              {
                title: 'Standup',
                location: null,
                start: '2026-09-29T03:15:00Z',
                end: '2026-09-29T03:30:00Z',
                all_day: false,
              },
            ])
          : json(401, {})
      case '/v1/items':
        return bearer
          ? json(
              200,
              state.items.map((i) => ({
                ...i,
                kind: 'task',
                status: 'open',
                person: null,
                due_at: null,
                all_day: false,
                remind_at: null,
                direction: null,
              })),
            )
          : json(401, {})
      case '/v1/auth/logout':
        if (!bearer) return json(401, {})
        state.loggedOut += 1
        return new Response(null, { status: 204 })
      default:
        return json(404, {})
    }
  }
  const fetchImpl = ((input: Request) =>
    state.offline
      ? Promise.reject(new TypeError('Network request failed'))
      : handle(input)) as typeof fetch
  return { calls, state, fetchImpl, authorizeState: () => authorizeState }
}

/** A live voice socket as React Native's: opened with headers, the server's side by hand. */
class FakeSocket {
  readyState = 0
  binaryType = 'blob'
  sent: unknown[] = []
  onopen: (() => void) | null = null
  onmessage: ((event: { data: unknown }) => void) | null = null
  onclose: ((event: { code: number }) => void) | null = null
  onerror: (() => void) | null = null
  constructor(
    readonly url: string,
    readonly headers: Record<string, string>,
  ) {}
  send(data: string | Uint8Array) {
    this.sent.push(typeof data === 'string' ? JSON.parse(data) : data.byteLength)
  }
  close() {
    this.drop(1000)
  }
  accept() {
    this.readyState = 1
    this.onopen?.()
    this.onmessage?.({ data: JSON.stringify({ type: 'ready' }) })
  }
  drop(code: number) {
    this.readyState = 3
    this.onclose?.({ code })
  }
}

function fakePlatform(browse?: Platform['browse'], streams?: Platform['streams']) {
  const vault = new Map<string, string>()
  const sockets: FakeSocket[] = []
  const platform: Platform = {
    vault: {
      get: async (key) => vault.get(key) ?? null,
      set: async (key, value) => {
        vault.set(key, value)
      },
      remove: async (key) => {
        vault.delete(key)
      },
    },
    browse: browse ?? (async () => null),
    randomBytes: (count) => new Uint8Array(count).map((_, i) => i),
    sha256: async (text) => new Uint8Array(createHash('sha256').update(text).digest()),
    timezone: () => 'Asia/Kathmandu',
    // Without one given, a device that cannot stream.
    streams: streams ?? (() => Promise.reject(new TypeError('Network request failed'))),
    pickFile: async () => ({ uri: 'file:///cache/plan.txt', name: 'plan.txt', type: 'text/plain' }),
    saveDownload: jest.fn(async (_response, name) => `file:///cache/${name}`),
    shareFile: jest.fn(async () => {}),
    clearDownloads: jest.fn(async () => {}),
    readFile: jest.fn(async () => new Uint8Array([1, 2, 3])),
    socket: jest.fn((url: string, headers: Record<string, string>) => {
      const socket = new FakeSocket(url, headers)
      sockets.push(socket)
      return socket as unknown as WebSocket
    }),
  }
  return { platform, vault, sockets }
}

describe('sign-in', () => {
  it('sends an S256 challenge, checks the state and keeps only the refresh token', async () => {
    const api = fakeApi()
    let opened = ''
    const { platform, vault } = fakePlatform(async (url, redirect) => {
      opened = url
      expect(redirect).toBe(REDIRECT_URI)
      return `${REDIRECT_URI}?code=c1&state=${api.authorizeState()}`
    })
    const session = new Session('http://api.test', platform, api.fetchImpl)
    expect(await session.signIn()).toEqual({ signedIn: true, adult: false })
    expect(opened).toContain('auth.example')
    const [authorize, token] = api.calls
    const verifier = String(token?.body?.code_verifier)
    expect(verifier).toMatch(/^[A-Za-z0-9_-]{86}$/)
    expect(authorize?.body?.code_challenge).toBe(
      base64url(new Uint8Array(createHash('sha256').update(verifier).digest())),
    )
    expect(authorize?.body?.platform).toBe('android')
    expect(token?.body?.code).toBe('c1')
    expect(vault.get('refresh')).toBe('refresh-1')
    expect([...vault.values()]).not.toContain('access-1')
  })

  it('refuses a redirect with someone else state, and a cancelled browser', async () => {
    const api = fakeApi()
    const forged = new Session(
      'http://api.test',
      fakePlatform(async () => `${REDIRECT_URI}?code=c1&state=evil`).platform,
      api.fetchImpl,
    )
    await expect(forged.signIn()).rejects.toThrow(SignInError)
    const cancelled = new Session('http://api.test', fakePlatform().platform, api.fetchImpl)
    await expect(cancelled.signIn()).rejects.toThrow('cancelled')
    expect(api.calls.map((c) => c.path)).not.toContain('/v1/auth/native/token')
  })

  it('parses the code only with our state', () => {
    expect(codeFrom(`${REDIRECT_URI}?code=a%2Bb&state=s1`, 's1')).toBe('a+b')
    expect(() => codeFrom(`${REDIRECT_URI}?error=access_denied&state=s1`, 's1')).toThrow(
      'cancelled or refused',
    )
    expect(() => codeFrom(`${REDIRECT_URI}?code=x`, 's1')).toThrow('did not come from Sakha')
  })
})

describe('a signed-in session', () => {
  async function signedIn() {
    const api = fakeApi()
    const { platform, vault } = fakePlatform(
      async () => `${REDIRECT_URI}?code=c1&state=${api.authorizeState()}`,
    )
    const session = new Session('http://api.test', platform, api.fetchImpl, async () => {})
    await session.signIn()
    return { api, platform, vault, session }
  }

  it('finishes calendar consent on the signed-in phone', async () => {
    const { api, platform, session } = await signedIn()
    api.state.calendar = {
      provider: 'google_calendar',
      status: 'connected',
      synced_at: '2026-10-20T09:00:00Z',
    }
    expect(await session.calendarStatus()).toEqual(api.state.calendar)
    expect(api.calls.at(-1)).toMatchObject({ path: '/v1/connectors', auth: 'Bearer access-1' })
    platform.browse = jest.fn(
      async () => 'app.pasakha:/oauth/callback?calendar=pending&calendar_finish=finish-code',
    )
    await session.connectCalendar()
    expect(api.calls.at(-2)).toMatchObject({
      method: 'POST',
      path: '/v1/connectors/google/handoff',
      auth: 'Bearer access-1',
    })
    expect(platform.browse).toHaveBeenCalledWith('http://web.test/calendar-handoff', REDIRECT_URI)
    expect(api.calls.at(-1)).toMatchObject({
      method: 'POST',
      path: '/v1/connectors/google/handoff/finish',
      auth: 'Bearer access-1',
    })
  })

  it('explains when the calendar handoff belongs to another account', async () => {
    const { api, platform, session } = await signedIn()
    platform.browse = async () =>
      'app.pasakha:/oauth/callback?calendar=pending&calendar_finish=someone-elses-code'
    api.state.refusesCalendarFinish = true
    await expect(session.connectCalendar()).rejects.toThrow('another account or have expired')
  })

  it('disconnects the calendar and reports a refusal', async () => {
    const { api, session } = await signedIn()
    await session.disconnectCalendar()
    expect(api.calls.at(-1)).toMatchObject({
      method: 'DELETE',
      path: '/v1/connectors/google',
      auth: 'Bearer access-1',
    })
    expect((await session.calendarStatus())?.status).toBe('not_connected')
    api.state.refusesCalendar = true
    await expect(session.disconnectCalendar()).rejects.toThrow('Sakha refused that (422).')
  })

  it('reads the security log and debug sharing, then starts and stops sharing', async () => {
    const { api, session } = await signedIn()
    expect(await session.securityLog()).toEqual(api.state.security)
    expect(await session.debugSharing()).toEqual(api.state.sharing)
    expect(await session.shareForDebugging()).toMatchObject({
      sharing_until: '2026-10-27T09:00:00Z',
    })
    expect(await session.stopDebugSharing()).toMatchObject({ sharing_until: null })
    expect(api.calls.slice(-4)).toMatchObject([
      { method: 'GET', path: '/v1/me/security', auth: 'Bearer access-1' },
      { method: 'GET', path: '/v1/me/debug', auth: 'Bearer access-1' },
      { method: 'POST', path: '/v1/me/debug', body: { days: 7 }, auth: 'Bearer access-1' },
      { method: 'DELETE', path: '/v1/me/debug', auth: 'Bearer access-1' },
    ])
    api.state.refusesDebug = true
    await expect(session.shareForDebugging()).rejects.toThrow('Sakha refused that (422).')
    await expect(session.stopDebugSharing()).rejects.toThrow('Sakha refused that (422).')
  })

  it('reports and withdraws one reply with authenticated calls', async () => {
    const { api, session } = await signedIn()
    expect(await session.reportReply('reply-1', { reason: 'wrong', note: 'Wrong date' })).toBe(
      'report-1',
    )
    expect(await session.reportReply('reply-1', { reason: 'wrong' })).toBeNull()
    expect(api.calls.slice(-2)).toMatchObject([
      {
        method: 'POST',
        path: '/v1/chat/reply-1/report',
        body: { reason: 'wrong', note: 'Wrong date' },
        auth: 'Bearer access-1',
      },
      {
        method: 'POST',
        path: '/v1/chat/reply-1/report',
        body: { reason: 'wrong' },
        auth: 'Bearer access-1',
      },
    ])
    await session.withdrawReplyReport('reply-1')
    expect((await session.debugSharing()).reports).toEqual([])
    await expect(session.reportReply('missing', { reason: 'unsafe' })).rejects.toThrow(
      'Reply not found.',
    )
    await expect(session.withdrawReplyReport('reply-1')).rejects.toThrow('Report not found.')
  })

  it('confirms 18+ and captures with the device time zone', async () => {
    const { api, session } = await signedIn()
    expect(await session.confirmAdult()).toEqual({ signedIn: true, adult: true })
    expect((await session.capture('call Sita about rent'))?.message).toBe('Got it.')
    const dump = api.calls.at(-1)
    expect(dump?.body).toEqual({
      text: 'call Sita about rent',
      timezone: 'Asia/Kathmandu',
      source: 'android',
      // Made on the phone, so a retry after a dropped connection is the same capture.
      id: expect.stringMatching(/^[0-9a-f-]{36}$/),
    })
    expect(dump?.auth).toBe('Bearer access-1')
  })

  it('says so when the notice is newer than the one this app shows', async () => {
    const { api, session } = await signedIn()
    api.state.notice = NOTICE_VERSION + 1
    await expect(session.confirmAdult()).rejects.toThrow(NEWER_NOTICE)
    expect(api.state.adult).toBe(false)
    expect(session.status()).toEqual({ signedIn: true, adult: false })
  })

  it('keeps a capture on the phone when Sakha cannot be reached, and sends it later', async () => {
    const { api, session, vault } = await signedIn()
    api.state.offline = true
    expect(await session.capture('buy milk')).toBeNull()
    expect(await session.capture('call Sita')).toBeNull()
    const kept = await session.waiting()
    expect(kept.map((one) => one.text)).toEqual(['buy milk', 'call Sita'])
    expect(vault.has('outbox')).toBe(true)
    expect(await session.flush()).toEqual({ waiting: 2, refused: [] }) // still out of reach
    api.state.offline = false
    const before = api.calls.length
    expect(await session.flush()).toEqual({ waiting: 0, refused: [] })
    const sent = api.calls.slice(before).filter((call) => call.path === '/v1/dumps')
    // In the order they were written, each with the id it was written down with.
    expect(sent.map((call) => call.body?.id)).toEqual(kept.map((one) => one.id))
    expect(sent.map((call) => call.body?.timezone)).toEqual(['Asia/Kathmandu', 'Asia/Kathmandu'])
    expect(vault.has('outbox')).toBe(false)
  })

  it('finds what was kept after the app was killed', async () => {
    const { api, platform, session } = await signedIn()
    api.state.offline = true
    await session.capture('pay rent friday')
    api.state.offline = false
    const reopened = new Session('http://api.test', platform, api.fetchImpl, async () => {})
    await reopened.restore()
    expect(await reopened.flush()).toEqual({ waiting: 0, refused: [] })
    expect(api.calls.at(-1)?.body?.text).toBe('pay rent friday')
  })

  it('hands back the words of a kept capture the API refuses, and of none it took', async () => {
    const { api, session } = await signedIn()
    api.state.offline = true
    await session.capture('too much')
    api.state.offline = false
    api.state.refusesDumps = true
    expect(await session.flush()).toEqual({ waiting: 0, refused: ['too much'] })
    // Refused at once, it is not kept: the screen still has the words.
    await expect(session.capture('again')).rejects.toThrow('Sakha could not save that')
    expect(await session.waiting()).toEqual([])
  })

  it('lets go of what was kept when the person signs out', async () => {
    const { api, session, vault } = await signedIn()
    api.state.offline = true
    await session.capture('private thought')
    api.state.offline = false
    await session.signOut()
    expect(vault.has('outbox')).toBe(false)
  })

  it('deletes the account and lets go of the sign-in and of what was kept', async () => {
    const { api, session, vault } = await signedIn()
    api.state.offline = true
    await session.capture('private thought')
    api.state.offline = false
    expect(await session.deleteAccount()).toEqual({ signedIn: false, adult: false })
    expect(api.calls.at(-1)).toMatchObject({ method: 'DELETE', path: '/v1/me' })
    expect(vault.has('outbox') || vault.has('refresh')).toBe(false)
  })

  it('refreshes once when the access token expired while the app slept', async () => {
    const { api, session, vault } = await signedIn()
    api.state.expired = true
    await session.capture('buy milk')
    expect(api.calls.slice(-3).map((c) => c.path)).toEqual([
      '/v1/dumps',
      '/v1/auth/native/refresh',
      '/v1/dumps',
    ])
    expect(api.calls.at(-1)?.auth).toBe('Bearer access-1+')
    expect(vault.get('refresh')).toBe('refresh-1+')
  })

  it('restores from the stored refresh token on the next launch', async () => {
    const { api, platform } = await signedIn()
    api.state.adult = true
    const next = new Session('http://api.test', platform, api.fetchImpl)
    expect(await next.restore()).toEqual({ signedIn: true, adult: true })
  })

  it('opens on the stored sign-in when there is no connection, and keeps what is typed', async () => {
    const { api, platform } = await signedIn()
    api.state.adult = true
    await new Session('http://api.test', platform, api.fetchImpl).restore() // remembers 18+
    api.state.offline = true
    const next = new Session('http://api.test', platform, api.fetchImpl, async () => {})
    expect(await next.restore()).toEqual({ signedIn: true, adult: true })
    expect(await next.capture('buy milk')).toBeNull()
    expect((await next.waiting()).map((kept) => kept.text)).toEqual(['buy milk'])
    api.state.offline = false
    expect(await next.flush()).toEqual({ waiting: 0, refused: [] })
  })

  it('sends what was kept from any screen, one sending at a time, and keeps a refusal for Today', async () => {
    const { api, session } = await signedIn()
    api.state.offline = true
    await session.capture('buy milk')
    await session.capture('too much')
    api.state.offline = false
    const both = await Promise.all([session.sendKept(), session.sendKept()])
    expect(both).toEqual([0, 0])
    // Each kept capture was sent once, not once for each caller.
    expect(api.calls.filter((c) => c.path === '/v1/dumps' && c.method === 'POST')).toHaveLength(2)
    expect(await session.flush()).toEqual({ waiting: 0, refused: [] })
    api.state.offline = true
    await session.capture('far too much')
    api.state.offline = false
    api.state.refusesDumps = true
    expect(await session.sendKept()).toBe(0)
    expect(await session.flush()).toEqual({ waiting: 0, refused: ['far too much'] })
  })

  it('opens on the stored sign-in when the API answers a refresh with 502', async () => {
    const { api, platform, vault } = await signedIn()
    api.state.adult = true
    await new Session('http://api.test', platform, api.fetchImpl).restore() // remembers 18+
    api.state.refreshDown = true
    const next = new Session('http://api.test', platform, api.fetchImpl, async () => {})
    expect(await next.restore()).toEqual({ signedIn: true, adult: true })
    expect(vault.has('refresh')).toBe(true)
  })

  it('tells the API of a sign-out after the access token expired while the app was idle', async () => {
    const { api, session } = await signedIn()
    api.state.expired = true
    expect(await session.signOut()).toEqual({ signedIn: false, adult: false })
    expect(api.state.loggedOut).toBe(1)
  })

  it('with no sign-in stored, no connection is still signed out', async () => {
    const api = fakeApi()
    api.state.offline = true
    const { platform } = fakePlatform()
    const session = new Session('http://api.test', platform, api.fetchImpl)
    expect(await session.restore()).toEqual({ signedIn: false, adult: false })
  })

  it('signs out on the phone even when Sakha cannot be told', async () => {
    const { api, session, vault } = await signedIn()
    api.state.offline = true
    expect(await session.signOut()).toEqual({ signedIn: false, adult: false })
    expect(vault.has('refresh')).toBe(false)
  })

  it('says so when the API refuses the stored sign-in while the app is open', async () => {
    const { api, session, vault } = await signedIn()
    const told = jest.fn()
    session.onSignedOut = told
    api.state.expired = true
    vault.set('refresh', 'revoked')
    await expect(session.conversation()).rejects.toThrow('Signed out')
    expect(told).toHaveBeenCalledTimes(1)
    expect(session.status()).toEqual({ signedIn: false, adult: false })
  })

  it('forgets a refresh token the API refuses, and signs out', async () => {
    const { api, platform, vault, session } = await signedIn()
    vault.set('refresh', 'revoked')
    expect(await new Session('http://api.test', platform, api.fetchImpl).restore()).toEqual({
      signedIn: false,
      adult: false,
    })
    expect(vault.has('refresh')).toBe(false)
    vault.set('refresh', 'refresh-1')
    expect(await session.signOut()).toEqual({ signedIn: false, adult: false })
    expect(vault.has('refresh')).toBe(false)
    expect(api.calls.at(-1)?.path).toBe('/v1/auth/logout')
  })
})

describe('today', () => {
  async function signedIn() {
    const api = fakeApi()
    const { platform } = fakePlatform(
      async () => `${REDIRECT_URI}?code=c1&state=${api.authorizeState()}`,
    )
    const session = new Session('http://api.test', platform, api.fetchImpl, async () => {})
    await session.signIn()
    return { api, session }
  }

  it('loads the rituals and open items', async () => {
    const { session } = await signedIn()
    const today = await session.today()
    expect(today.rituals.map((r) => r.kind)).toEqual(['morning'])
    expect(today.items.map((i) => i.title)).toEqual(['Pay rent'])
    expect(today.events.map((e) => e.title)).toEqual(['Standup'])
  })

  it('deletes a capture and says what went with it', async () => {
    const { api, session } = await signedIn()
    expect(await session.forget('d1')).toEqual({ items: 1, facts: 2, facts_kept: 1, people: 0 })
    expect(api.calls.at(-1)?.path).toBe('/v1/dumps/d1')
  })

  it('shares one refresh between calls that expire together', async () => {
    const { api, session } = await signedIn()
    api.state.expired = true
    await session.today()
    expect(api.state.refreshes).toBe(1)
  })

  it('downloads with the bearer token, refreshes once on 401, and clears the shared file', async () => {
    const api = fakeApi()
    const { platform } = fakePlatform(
      async () => `${REDIRECT_URI}?code=c1&state=${api.authorizeState()}`,
      api.fetchImpl,
    )
    const session = new Session('http://api.test', platform, api.fetchImpl)
    await session.signIn()
    api.state.expired = true
    await session.shareDownload('/v1/export', 'sakha-export.json', 'application/json')
    expect(api.state.refreshes).toBe(1)
    expect(api.calls.filter((call) => call.path === '/v1/export')).toMatchObject([
      { auth: 'Bearer access-1' },
      { auth: `Bearer ${api.state.access}` },
    ])
    expect(platform.saveDownload).toHaveBeenCalledWith(expect.any(Response), 'sakha-export.json')
    expect(platform.shareFile).toHaveBeenCalledWith(
      'file:///cache/sakha-export.json',
      'application/json',
    )
    // Kept for the receiving app, which reads it after the share sheet closes.
    expect(platform.clearDownloads).toHaveBeenCalledTimes(1)
    expect(jest.mocked(platform.clearDownloads).mock.invocationCallOrder[0]).toBeLessThan(
      jest.mocked(platform.saveDownload).mock.invocationCallOrder[0] ?? 0,
    )
  })

  it('shows the API detail for a refused export without saving a file', async () => {
    const api = fakeApi()
    const { platform } = fakePlatform(
      async () => `${REDIRECT_URI}?code=c1&state=${api.authorizeState()}`,
      api.fetchImpl,
    )
    const session = new Session('http://api.test', platform, api.fetchImpl)
    await session.signIn()
    api.state.refusesExport = true
    await expect(
      session.shareDownload('/v1/export', 'sakha-export.json', 'application/json'),
    ).rejects.toThrow('Export is unavailable.')
    expect(platform.saveDownload).not.toHaveBeenCalled()
  })

  it('removes the downloaded file when sharing fails', async () => {
    const api = fakeApi()
    const { platform } = fakePlatform(
      async () => `${REDIRECT_URI}?code=c1&state=${api.authorizeState()}`,
      api.fetchImpl,
    )
    const session = new Session('http://api.test', platform, api.fetchImpl)
    await session.signIn()
    jest.mocked(platform.shareFile).mockRejectedValueOnce(new Error('Sharing failed.'))
    await expect(
      session.shareDownload('/v1/export', 'sakha-export.json', 'application/json'),
    ).rejects.toThrow('Sharing failed.')
    expect(platform.clearDownloads).toHaveBeenCalledTimes(2)
  })

  it('removes the last shared file on sign-out', async () => {
    const api = fakeApi()
    const { platform } = fakePlatform(
      async () => `${REDIRECT_URI}?code=c1&state=${api.authorizeState()}`,
      api.fetchImpl,
    )
    const session = new Session('http://api.test', platform, api.fetchImpl)
    await session.signIn()
    await session.shareDownload('/v1/export', 'sakha-export.json', 'application/json')
    await session.signOut()
    expect(platform.clearDownloads).toHaveBeenCalledTimes(2)
  })

  it('snoozes to nine tomorrow and reports a refused action', async () => {
    const { api, session } = await signedIn()
    await session.act('i1', 'snooze', new Date(2026, 8, 29, 21, 0))
    const until = new Date(String(api.calls.at(-1)?.body?.until))
    expect([until.getDate(), until.getHours()]).toEqual([30, 9])
    await expect(session.act('missing', 'done')).rejects.toThrow('Sakha refused that (404).')
  })

  it("keeps a chosen file, as the person's own or as someone else's", async () => {
    const { api, session } = await signedIn()
    const file = await session.pick()
    if (!file) throw new Error('the fake picker always picks')
    expect(await session.keep(file, true)).toMatchObject({ queued: true, event_id: 'd1' })
    expect(await session.keep(file, false)).toMatchObject({ queued: false, event_id: null })
    expect(api.calls.at(-1)).toMatchObject({ path: '/v1/documents', auth: 'Bearer access-1' })
    api.state.refusesFiles = true
    const photo = { uri: 'file:///cache/photo.heic', name: 'photo.heic', type: 'image/heic' }
    await expect(session.keep(photo, true)).rejects.toThrow(
      'PDF, Word, text or Markdown files for now.',
    )
  })

  it("keeps a linked page, and says the API's reason when it cannot", async () => {
    const { api, session } = await signedIn()
    expect(await session.keepLink('https://example.com/a')).toMatchObject({ queued: false })
    expect(api.calls.at(-1)).toMatchObject({
      path: '/v1/links',
      body: { url: 'https://example.com/a' },
      auth: 'Bearer access-1',
    })
    await expect(session.keepLink('http://10.0.0.1/')).rejects.toThrow('Only public pages.')
  })

  it('lists kept files and deletes one with the bearer token', async () => {
    const { api, session } = await signedIn()
    expect((await session.documents()).map((doc) => doc.name)).toEqual(['plan.pdf'])
    expect(api.calls.at(-1)).toMatchObject({
      method: 'GET',
      path: '/v1/documents',
      auth: 'Bearer access-1',
    })
    await session.deleteDocument('a1')
    expect(api.calls.at(-1)).toMatchObject({
      method: 'DELETE',
      path: '/v1/documents/a1',
      auth: 'Bearer access-1',
    })
    expect(await session.documents()).toEqual([])
  })

  it('reports a refused file deletion and keeps the file', async () => {
    const { api, session } = await signedIn()
    api.state.refusesDocumentDelete = true
    await expect(session.deleteDocument('a1')).rejects.toThrow('Sakha refused that (422).')
    expect((await session.documents()).map((doc) => doc.name)).toEqual(['plan.pdf'])
  })

  it('waits while a capture is being sorted', async () => {
    const { session } = await signedIn()
    const dump = await session.capture('pay rent friday')
    if (!dump) throw new Error('the capture was kept instead of sent')
    expect((await session.settle(dump)).message).toBe('Sorted 1 item.')
  })
})

describe('chat', () => {
  async function signedIn(streams: boolean) {
    const api = fakeApi()
    const { platform } = fakePlatform(
      async () => `${REDIRECT_URI}?code=c1&state=${api.authorizeState()}`,
      streams ? (request) => api.fetchImpl(request) : undefined,
    )
    const session = new Session('http://api.test', platform, api.fetchImpl, async () => {})
    await session.signIn()
    const shown: string[] = []
    return { api, session, shown, show: (written: string) => shown.push(written) }
  }
  const paths = (api: ReturnType<typeof fakeApi>) =>
    api.calls.filter((c) => c.path.startsWith('/v1/chat')).map((c) => c.path)

  it('shows a reply while it is written and returns the turn', async () => {
    const { api, session, shown, show } = await signedIn(true)
    expect(await session.say('What first?', show)).toEqual(TURN)
    expect(shown).toEqual(['Pay rent'])
    expect(paths(api)).toEqual(['/v1/chat/stream'])
  })

  it('refreshes an expired token and streams again', async () => {
    const { api, session, show } = await signedIn(true)
    api.state.expired = true
    expect(await session.say('What first?', show)).toEqual(TURN)
    expect(paths(api)).toEqual(['/v1/chat/stream', '/v1/chat/stream'])
  })

  it('sends the same id on the plain route when the stream drops', async () => {
    const { api, session, shown, show } = await signedIn(true)
    api.state.streamCut = true
    expect(await session.say('What first?', show)).toEqual(TURN)
    expect(shown).toEqual(['Pay rent', '']) // what was shown is withdrawn
    const [first, second] = api.calls.filter((c) => c.path.startsWith('/v1/chat'))
    expect([first?.path, second?.path]).toEqual(['/v1/chat/stream', '/v1/chat'])
    expect(second?.body?.id).toBe(first?.body?.id)
  })

  it('sends words tried again under the id they had', async () => {
    const { api, session, show } = await signedIn(true)
    await session.say('What first?', show, 'kept-id')
    expect(api.calls.find((c) => c.path === '/v1/chat/stream')?.body?.id).toBe('kept-id')
  })

  it('marks a turn whose reply is read aloud as spoken, and a typed one not', async () => {
    const { api, session, show } = await signedIn(true)
    await session.say('What first?', show, 'typed-id')
    await session.say('What first?', show, 'said-id', true)
    const bodies = api.calls.filter((c) => c.path === '/v1/chat/stream').map((c) => c.body)
    expect(bodies.map((b) => [b?.id, b?.spoken])).toEqual([
      ['typed-id', false],
      ['said-id', true],
    ])
  })

  it('uses the plain route on a device that cannot stream', async () => {
    const { api, session, shown, show } = await signedIn(false)
    expect(await session.say('What first?', show)).toEqual(TURN)
    expect(shown).toEqual([])
    expect(paths(api)).toEqual(['/v1/chat'])
  })

  it('hears only the words of a clip for an open card, with no turn', async () => {
    const { api, session } = await signedIn(false)
    const out = await session.words({
      uri: 'file:///cache/voice.m4a',
      name: 'voice.m4a',
      type: 'audio/mp4',
    })
    expect(out).toEqual({ transcript: 'dosro', language: 'nepali' })
    expect(api.calls.at(-1)).toMatchObject({
      method: 'POST',
      path: '/v1/voice/words',
      auth: 'Bearer access-1',
    })
  })

  it('sends a voice recording to /v1/voice with the bearer token and timezone', async () => {
    const { api, session } = await signedIn(false)
    const out = await session.voice(
      { uri: 'file:///cache/voice.m4a', name: 'voice.m4a', type: 'audio/mp4' },
      '0192f0c0-0000-7000-8000-000000000099',
    )
    expect(out).toEqual({
      transcript: 'What first?',
      language: 'english',
      turn: TURN,
    })
    expect(api.calls.at(-1)).toMatchObject({
      method: 'POST',
      path: '/v1/voice',
      auth: 'Bearer access-1',
    })
  })
})

describe('memory', () => {
  it('lists, corrects and deletes days with a paired cursor', async () => {
    const api = fakeApi()
    const { platform } = fakePlatform(
      async () => `${REDIRECT_URI}?code=c1&state=${api.authorizeState()}`,
    )
    const session = new Session('http://api.test', platform, api.fetchImpl, async () => {})
    await session.signIn()
    expect(await session.episodes(100, { day: '2026-10-12', id: 'e1' })).toEqual([
      expect.objectContaining({ id: 'e1', quote: 'Visited Ama.' }),
    ])
    expect(api.calls.at(-1)).toMatchObject({
      method: 'GET',
      path: '/v1/memory/episodes',
      query: 'limit=100&before_day=2026-10-12&before_id=e1',
      auth: 'Bearer access-1',
    })
    const change = { day: '2026-10-11', people: ['Ama'], places: ['Pokhara'], feeling: 'happy' }
    await session.correctEpisode('e1', change)
    expect(api.calls.at(-1)).toMatchObject({
      method: 'PATCH',
      path: '/v1/memory/episodes/e1',
      body: change,
    })
    await session.deleteEpisode('e1')
    expect(api.calls.at(-1)).toMatchObject({ method: 'DELETE', path: '/v1/memory/episodes/e1' })
    await expect(session.correctEpisode('refused', change)).rejects.toThrow(
      'Sakha refused that (422).',
    )
  })

  it('reads, pages, explains, corrects, confirms and deletes facts', async () => {
    const api = fakeApi()
    const { platform } = fakePlatform(
      async () => `${REDIRECT_URI}?code=c1&state=${api.authorizeState()}`,
    )
    const session = new Session('http://api.test', platform, api.fetchImpl, async () => {})
    await session.signIn()
    expect(await session.knowledge()).toEqual({ groups: [], to_confirm: [] })
    expect(await session.factsIn('work', 50)).toEqual([])
    await session.why('f1')
    await session.correct('f1', 'Nepa Retail')
    await session.confirm('f2')
    await session.deleteFact('f1')
    expect(await session.audit()).toEqual([])
    expect(await session.pages()).toEqual([])
    expect(await session.settings()).toBeNull()
    expect(api.calls.slice(-9, -3).map((c) => `${c.method} ${c.path}`)).toEqual([
      'GET /v1/memory',
      'GET /v1/memory/facts',
      'GET /v1/memory/facts/f1/why',
      'PATCH /v1/memory/facts/f1',
      'POST /v1/memory/facts/f2/confirm',
      'DELETE /v1/memory/facts/f1',
    ])
    expect(api.calls.at(-6)?.body).toEqual({ value: 'Nepa Retail' })
  })

  it('saves settings through the signed-in API and reports a refused save', async () => {
    const api = fakeApi()
    const { platform } = fakePlatform(
      async () => `${REDIRECT_URI}?code=c1&state=${api.authorizeState()}`,
    )
    const session = new Session('http://api.test', platform, api.fetchImpl, async () => {})
    await session.signIn()
    const settings: Schemas['SettingsIn'] = {
      timezone: 'Asia/Kathmandu',
      morning_at: '06:45',
      weekly_day: 2,
      nudge_budget: 4,
    }
    expect(await session.saveSettings(settings)).toEqual(settings)
    expect(api.calls.at(-1)).toMatchObject({
      method: 'PUT',
      path: '/v1/me/settings',
      body: settings,
      auth: 'Bearer access-1',
    })
    expect(await session.settings()).toEqual(settings)
    api.state.refusesSettings = true
    await expect(session.saveSettings(settings)).rejects.toThrow('Sakha refused that (422).')
  })
})

describe('the live voice socket', () => {
  async function signedIn() {
    const api = fakeApi()
    const { platform, vault, sockets } = fakePlatform(
      async () => `${REDIRECT_URI}?code=c1&state=${api.authorizeState()}`,
    )
    const session = new Session('http://api.test', platform, api.fetchImpl, async () => {})
    await session.signIn()
    return { api, vault, sockets, session }
  }

  it('is on unless this phone turns it off, and opens nothing before an utterance', async () => {
    const { vault, sockets, session } = await signedIn()
    const live = await session.live()
    expect(live).not.toBeNull()
    expect(sockets).toHaveLength(0)
    live?.close()
    vault.set(LIVE_KEY, 'off')
    expect(await session.live()).toBeNull()
  })

  it('talking over Sakha is off until this phone turns it on (A-96)', async () => {
    const { vault, session } = await signedIn()
    expect(await session.bargeIn()).toBe(false)
    vault.set(BARGE_KEY, 'on')
    expect(await session.bargeIn()).toBe(true)
  })

  it('sends the bearer token on the upgrade, and the timezone in hello', async () => {
    const { vault, sockets, session } = await signedIn()
    vault.set(LIVE_KEY, 'on')
    const live = await session.live()
    live?.begin('0192f0c0-0000-7000-8000-000000000042').speaking()
    const socket = sockets[0]
    expect(socket?.url).toBe('ws://api.test/v1/voice/live')
    expect(socket?.headers).toEqual({ Authorization: 'Bearer access-1' })
    socket?.accept()
    expect(socket?.sent).toEqual([
      { type: 'hello', timezone: 'Asia/Kathmandu' },
      { type: 'start', id: '0192f0c0-0000-7000-8000-000000000042' },
    ])
    live?.close()
  })

  it('streams the sentence a person waits on, with or without the socket, and asks for others whole', async () => {
    const { api, session } = await signedIn()
    const streamed = await session.cloudSpeech('Hi.', undefined, true)
    expect(api.calls.at(-1)?.path).toBe('/v1/voice/speech/stream')
    expect(streamed).toMatchObject({
      url: 'http://api.test/v1/voice/speech/stream/t1',
      headers: { Authorization: 'Bearer access-1' },
    })
    expect((await session.cloudSpeech('Then this.', undefined, false)).url).toBeUndefined()
    expect(api.calls.at(-1)?.path).toBe('/v1/voice/speech')
  })

  it('refreshes the sign-in when the socket is closed for an expired token, and opens it again with the new one', async () => {
    jest.useFakeTimers()
    try {
      const { api, vault, sockets, session } = await signedIn()
      vault.set(LIVE_KEY, 'on')
      const live = await session.live()
      live?.begin('0192f0c0-0000-7000-8000-000000000043').speaking()
      sockets[0]?.drop(4401)
      await jest.advanceTimersByTimeAsync(300)
      expect(api.calls.at(-1)?.path).toBe('/v1/auth/native/refresh')
      expect(vault.get('refresh')).toBe('refresh-1+')
      expect(sockets).toHaveLength(2)
      expect(sockets[1]?.headers).toEqual({ Authorization: 'Bearer access-1+' })
      sockets[1]?.accept()
      expect(sockets[1]?.sent).toContainEqual({
        type: 'start',
        id: '0192f0c0-0000-7000-8000-000000000043',
      })
      live?.close()
    } finally {
      jest.useRealTimers()
    }
  })
})
